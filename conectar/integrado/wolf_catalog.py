"""Verified loose multilingual WOLF catalogs; only visible text spans change."""
import collections,csv,io,re,codecs,unicodedata
from wolf_text import ESCAPE,compatible,require,display_encoding,visible_payload

TAG=re.compile(r'<<#([A-Za-z0-9][A-Za-z0-9_-]{0,80})>>|<</#>>')
LINES=re.compile(r'[^\r\n]*(?:\r\n|\r|\n|$)')
# Verified filename grammars for loose WOLF event scripts. The legacy
# numbered family is retained; new families still require the existing
# command grammar and exact codec/structure validation in ExternalCatalog.
EVTEXT_NAME=re.compile(
    r'(?:\d{3}_(?:\d{2}|end\d+)(?:_\d+|_h)?'
    r'|end_\d{2}h|hev_(?:\d{2}|etc\d{1,2})_\d{2}h'
    r'|hev[nt]_\d{3}h|npcy_\d{3})\.txt',re.I)

RESTAURANT=['商品名 言語'+str(i) for i in range(1,6)]+['']*5+['説明文 言語'+str(i) for i in range(1,6)]+['']*6

def lines(text,start=0,end=None):
    for m in LINES.finditer(text,start,len(text) if end is None else end):
        if m.start()==m.end():continue
        value=m[0].rstrip('\r\n')
        yield m.start(),m.start()+len(value),value

def tagged(text):
    """Translate only complete, nonnested blocks; never repair original tags."""
    opened=None
    for m in TAG.finditer(text):
        if m[1] is not None:
            opened=m
            continue
        if opened is None:continue
        ident=opened[1]
        a,b=opened.end(),m.start();opened=None
        if re.search(r'(?i)(?:name|client)$',ident):continue
        role='choice' if re.search(r'(?i)(?:title|command\d*|reward|goal)$',ident) else 'dialogue'
        # The whole block can contain multiple lines and WOLF controls; keep
        # physical line boundaries, IDs, names and non-dialogue markers.
        for p,q,v in lines(text,a,b):
            if v.strip() and not v.lstrip().startswith(('<<','//','@','---')):
                yield p,q,role,v

EVTEXT_KINDS=('evtext','legacy_evtext','verified_evtext')
EVTEXT_STRICT=('legacy_evtext','verified_evtext')
EVTEXT_ACTOR=re.compile(r"[A-Za-zÀ-ÿぁ-ヿ一-鿿0-9 ・.'’!?()（）-]{1,35}[:：]")

def marked_prose(s):
    # Paired emphasis/onomatopoeia only. A bare *label may be a directive.
    s=s.strip()
    if not re.match(r"^\*[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .,'!?-]{0,45}\*",s):return False
    plain=ESCAPE.sub('',s)
    return not any(c in plain for c in '/\\<>{}[]#=$%_@|') and plain.count('*')%2==0

def event_lines(text,narration_starts=None,legacy=False,mixed=False):
    """Slash commands/comments and the initial actor line of each page are immutable."""
    actor=True
    for p,q,v in lines(text):
        s=v.strip()
        # An invalid byte is never passed to MT or changed. A broken
        # physical line separates translation groups.
        if any(0xDC80<=ord(c)<=0xDCFF for c in v):
            actor=True;continue
        if not s:
            actor=True;continue
        if mixed and marked_prose(s):
            actor=False
            yield p,q,'dialogue',v
            continue
        if s.startswith('/') or legacy and s.startswith(('*','@','#','$','<','[','【','※','◆','■','●','＞','>','＝','=')):continue
        if legacy and EVTEXT_ACTOR.fullmatch(s):
            actor=False;continue
        if actor:
            actor=False
            # The first line is only an actor when explicitly labelled.
            # Narration-only pages have no actor and must not lose line 1.
            if EVTEXT_ACTOR.fullmatch(s):continue
            if narration_starts is not None:narration_starts.add(p)
        yield p,q,'dialogue',v

SCENE_ACTOR=re.compile(r'[＠@](?:[0-9０-９]{1,3}[+＋]?|[?？]{1,3})(?:[ \t　].*)?\Z')
SCENE_CONTROL=re.compile(r'^(?:[＠@◆【]|[/／]{2,})')
def scene_script(text):
    # WOLF custom interpreter: numbered actor codes, numbered scene headers,
    # command lines. No translation outside an explicitly marked page.
    require(sum(bool(SCENE_ACTOR.fullmatch(v.strip())) for _,_,v in lines(text))>=2 and re.search(r'(?m)^【[^\r\n]+】',text),'CATALOGO_ESCENA')
    active=False
    for p,q,v in lines(text):
        s=v.strip()
        if not s:
            active=False;continue
        if SCENE_CONTROL.match(s):
            active=bool(SCENE_ACTOR.fullmatch(s));continue
        if active:yield p,q,'dialogue',v


def csv_row_spans(text):
    # Parse the exact physical fields including original quoting. Newlines
    # inside quotes are supported, delimiters/nonselected fields stay intact.
    pos=0;row=[];rows=[]
    while pos<len(text):
        a=pos
        if text[pos]=='"':
            pos+=1
            while pos<len(text):
                if text[pos]=='"':
                    pos+=1
                    if pos<len(text) and text[pos]=='"':pos+=1;continue
                    break
                pos+=1
            else:raise ValueError('CATALOGO_CSV_COMILLAS')
        else:
            while pos<len(text) and text[pos] not in ',\r\n':
                require(text[pos]!='"','CATALOGO_CSV_COMILLAS');pos+=1
        raw=text[a:pos]
        value=next(csv.reader([raw],strict=True))[0] if raw else ''
        row.append((a,pos,value))
        if pos==len(text):
            rows.append(row);break
        c=text[pos];require(c in ',\r\n','CATALOGO_CSV_DELIMITADOR');pos+=1
        if c==',':
            if pos==len(text):row.append((pos,pos,''));rows.append(row)
            continue
        if c=='\r' and pos<len(text) and text[pos]=='\n':pos+=1
        rows.append(row);row=[]
    try:parsed=list(csv.reader(io.StringIO(text,newline=''),strict=True))
    except csv.Error:raise ValueError('CATALOGO_CSV_LECTURA') from None
    require([[x[2] for x in r] for r in rows]==parsed,'CATALOGO_CSV_LECTURA')
    return rows

def csv_fields(text):
    rows=csv_row_spans(text)
    require(rows and [x[2] for x in rows[0]]==RESTAURANT and all(len(r)==21 for r in rows),'CATALOGO_CSV_ESQUEMA')
    for row in rows[1:]:
        # Header and explanatory row are immutable; only actual English columns.
        if row is rows[1]:continue
        for j,role in ((1,'choice'),(11,'dialogue')):
            a,b,v=row[j]
            if v:yield a,b,role,v

# A verified message-table CSV, not an arbitrary spreadsheet. Only field 0
# of command-ID 0 is displayed; command text (field 5), numbers, IDs, headers,
# and every other cell remain byte-identical.
EVENT_CSV_HEADER=('ﾃｷｽﾄ','ﾋﾟｸﾁｬＩＤ','BGMID','MAPID','ｺﾏﾝﾄﾞID','ｺﾏﾝﾄﾞﾃｷｽﾄ','ｺﾏﾝﾄﾞ値1','ｺﾏﾝﾄﾞ値2','ｺﾏﾝﾄﾞ値3','ｺﾏﾝﾄﾞ値4')
EVENT_CSV_SOURCE='5e35656a0573a80f11a2c7739b12845973e9a64de223a5d2cda77d02887f5806'

def event_csv_contract(root,basic_folder):
    from pathlib import Path
    from wolf_text import read_project, Resource
    from wolf_inventory import ordinary
    import hashlib
    root=Path(root);data=root/'Data';directory=data/'EventCSV';basic=data/basic_folder
    if not(isinstance(basic_folder,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',basic_folder)):return False
    if not all(ordinary(p) and p.is_dir() for p in (root,data,directory,basic)):return False
    event=basic/'CommonEvent.dat';schema=basic/'CDataBase.project'
    try:
        if not all(ordinary(p) and p.is_file() and 0<p.stat().st_size<=16<<20 for p in (event,schema)):return False
        raw=event.read_bytes()
        # The inspected event 250 reads Data/EventCSV/\cself[1].csv
        # into temporary table 20, then displays \cdb[20:\cself[10]:0].
        # Do not activate for an unknown reader or merely similar header.
        if hashlib.sha256(raw).hexdigest()!=EVENT_CSV_SOURCE:return False
        tables=read_project(schema.read_bytes(),'cp932')
        return len(tables)>20 and tables[20]==('メッセージ表示用一時テーブル',list(EVENT_CSV_HEADER))
    except (OSError,ValueError,IndexError,UnicodeError):return False

def event_csv_fields(text):
    rows=csv_row_spans(text)
    def header(row):
        return tuple(v for _,_,v in row) in (EVENT_CSV_HEADER,EVENT_CSV_HEADER+('',))
    require(rows and header(rows[0]),'EVENTCSV_HEADER')
    for row in rows[1:]:
        if header(row) or tuple(v for _,_,v in row[1:]) in (EVENT_CSV_HEADER[1:],EVENT_CSV_HEADER[1:]+('',)):continue  # Repeated/import headers stay intact.
        require(len(row) in (10,11) and (len(row)==10 or not row[10][2]),'EVENTCSV_COLUMNS')
        require(all(re.fullmatch(r'[+-]?\d{1,10}',row[i][2]) for i in (1,2,3,4,6,7,8,9)),'EVENTCSV_NUMERIC')
        a,b,v=row[0]
        if row[4][2]=='0' and v.strip():
            # Potential in-band script markers stay untouched.
            if v.lstrip().startswith(('@','#','$','<','=','/')):continue
            yield a,b,'dialogue',v

class ExternalCatalog:
    mixed=False
    variable_dialogue=False;compressed=False;layout_applied=0;fit_skipped=0
    def __init__(self,raw,kind,*,mixed=False):
        self.mixed=mixed and kind=='verified_evtext'
        self.source=raw;self.kind=kind;self.misses=collections.Counter();self.layout={}
        # Respect explicit encoding signatures before checking the known
        # catalog grammar. Never guess an ambiguous encoding or a new
        # catalog schema. The byte-order marker stays exactly as supplied.
        require(not raw.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)),'CATALOGO_CODEC')
        self.bom=b''
        self.codec='cp932' if kind in (*EVTEXT_KINDS,'event_csv') else 'utf8'
        for marker,codec in ((codecs.BOM_UTF8,'utf8'),(codecs.BOM_UTF16_LE,'utf-16-le'),(codecs.BOM_UTF16_BE,'utf-16-be')):
            if raw.startswith(marker):self.bom=marker;self.codec=codec;break
        self.codec_errors='strict';self.bad_lines=[]
        try:self.body=raw[len(self.bom):].decode(self.codec)
        except UnicodeDecodeError:
            # Only for a verified script reader and an isolated, reversible
            # CP932 defect. Never guess a new codec or salvage binary files.
            require(kind=='verified_evtext' and self.codec=='cp932' and not self.bom,'CATALOGO_CODEC')
            self.codec_errors='surrogateescape'
            self.body=raw.decode(self.codec,errors=self.codec_errors)
            self.bad_lines=[i for i,(_,_,v) in enumerate(lines(self.body),1) if any(0xDC80<=ord(c)<=0xDCFF for c in v)]
            require(0<len(self.bad_lines)<=min(8,max(1,len(self.body.splitlines())//20)),'CATALOGO_CODEC')
        require('\0' not in self.body and self.bom+self.body.encode(self.codec,errors=self.codec_errors)==raw,'CATALOGO_CODEC')
        if kind in EVTEXT_KINDS:
            # This additional grammar is enabled only by the original reader
            # fingerprint. No arbitrary TXT files, dump JSONs or syntax guesses.
            grammar=r'(?m)^/(?:evcg|bgvv|fin|fout|sese|f|wait|/|stand|bgm|bgimg|ste|v|action)' if kind in EVTEXT_STRICT else r'(?m)^/(?:evcg|bgvv|fin|fout|sese|f|wait|/)'
            if kind=='verified_evtext':
                grammar=r'(?m)^/(?:/|(?:evcg|bgvv|fin|fout|sese|f|wait|stand|bgm|bgimg|ste|v|action)(?=[,\s/\[=:]|$))'
            require(re.search(grammar,self.body),'CATALOGO_EVENTO')
            self.evtext_narration_starts=set()
            self.actor_names={v.strip()[:-1] for _,_,v in lines(self.body) if EVTEXT_ACTOR.fullmatch(v.strip())} if kind in EVTEXT_STRICT else set()
            self.slots=list(event_lines(self.body,self.evtext_narration_starts,kind in EVTEXT_STRICT,self.mixed))
        elif kind=='tags':
            require(TAG.search(self.body),'CATALOGO_TAGS')
            self.slots=list(tagged(self.body))
        elif kind=='restaurant':self.slots=list(csv_fields(self.body))
        elif kind=='event_csv':self.slots=list(event_csv_fields(self.body))
        elif kind=='scene_script':self.slots=list(scene_script(self.body))
        else:raise ValueError('CATALOGO_TIPO')
        self.counts=collections.Counter(r for _,_,r,_ in self.slots)
    def reopen(self,raw):return ExternalCatalog(raw,self.kind,mixed=self.mixed)
    def same_structure(self,other):
        if self.bom!=other.bom or self.codec!=other.codec or self.kind!=other.kind or self.bad_lines!=other.bad_lines or len(self.slots)!=len(other.slots):return False
        a=b=0
        for (p,q,r,_),(i,j,k,_) in zip(self.slots,other.slots):
            if r!=k or self.body[a:p]!=other.body[b:i]:return False
            if self.mixed and self.body[p:q].lstrip().startswith('*') and (
                not marked_prose(other.body[i:j]) or self.body[p:q].count('*')!=other.body[i:j].count('*')):return False
            a,b=q,j
        return self.body[a:]==other.body[b:]
    def groups(self):
        groups=[]
        for slot in self.slots:
            a,b,role,src=slot
            if (self.kind in (*EVTEXT_KINDS,'tags','scene_script') and role=='dialogue' and groups and
                    not (self.mixed and (src.lstrip().startswith('*') or groups[-1][-1][3].lstrip().startswith('*'))) and
                    groups[-1][-1][2]=='dialogue' and self.body[groups[-1][-1][1]:a] in ('\r\n','\n','\r')):
                groups[-1].append(slot)
            else:groups.append([slot])
        return groups
    def build(self,lookup):
        groups=[];self.misses.clear();self.applied_offsets=set();self.encoding_normalized=0;self.actor_collision_adjusted=0;self.probe_pairs=[]
        needs=getattr(lookup,'needs_translation',None)
        for group in self.groups():
            replacements=[];blocked=False
            for a,b,role,src in group:
                dst=lookup(role,src)
                if not dst or dst==src:
                    if src.strip():self.misses[role]+=1
                    if needs and needs(role,src):blocked=True
                    continue
                try:dst,normal=display_encoding(dst,self.codec)
                except UnicodeEncodeError:self.misses['encoding']+=1;blocked=True;continue
                self.encoding_normalized+=normal
                if visible_payload(src) and not visible_payload(dst):
                    self.misses['invisible_result']+=1;blocked=True;continue
                if any(unicodedata.category(c)=='Cc' and not (self.kind=='event_csv' and c in '\r\n\t') for c in ESCAPE.sub('',dst)):
                    self.misses['invalid_display_control']+=1;blocked=True;continue
                marked=self.mixed and marked_prose(src)
                if marked and (not marked_prose(dst) or src.count('*')!=dst.count('*')):
                    self.misses['control']+=1;blocked=True;continue
                if (self.kind in EVTEXT_STRICT and ((dst.lstrip().startswith('*') and not marked) or dst.lstrip().startswith(('@','#','$','<','[','【','※','◆','■','●','＞','>','＝','=')) or EVTEXT_ACTOR.fullmatch(dst.strip()))) or (self.kind=='scene_script' and SCENE_CONTROL.match(dst.strip())) or ESCAPE.findall(src)!=ESCAPE.findall(dst) or '\0' in dst or re.search(r'<<#|<</#>>',dst) or dst.lstrip().startswith(('/', '@','---')) or not dst.strip() or (self.kind!='event_csv' and ('\r' in dst or '\n' in dst)):
                    self.misses['control']+=1;blocked=True;continue
                # The translated first narration line must never become a
                # speaker declaration. Retain an introductory punctuation
                # mark, using a dash instead of a colon in this exact case.
                if self.kind in EVTEXT_KINDS and a in self.evtext_narration_starts and EVTEXT_ACTOR.fullmatch(dst.strip()):
                    tail=dst[len(dst.rstrip()):]
                    dst=dst.rstrip()[:-1].rstrip()+' -'+tail
                    self.actor_collision_adjusted+=1
                if self.kind=='event_csv':
                    # Preserve the line structure of existing quoted text
                    # and never create new logical records or control cells.
                    if re.findall(r'\r\n|\r|\n',src)!=re.findall(r'\r\n|\r|\n',dst) or dst.lstrip().startswith(('@','#','$','<','=')):
                        self.misses['event_csv_layout']+=1;blocked=True;continue
                if self.kind in ('restaurant','native_db_csv','event_csv') and (self.body[a:b].startswith('"') or any(c in dst for c in ',"\r\n')):dst='"'+dst.replace('"','""')+'"'
                try:dst.encode(self.codec)
                except UnicodeError:self.misses['encoding']+=1;blocked=True;continue
                replacements.append((a,b,role,dst))
            if needs and blocked and len(group)>1:
                if replacements:self.misses['incomplete_page']+=1
                continue
            if replacements:groups.append(replacements)
        def render(selected):
            chunks=[];pos=changed=choices=0
            for group in selected:
                for a,b,role,dst in group:
                    chunks.extend((self.body[pos:a],dst));pos=b;changed+=1;choices+=int(role=='choice')
            chunks.append(self.body[pos:])
            return self.bom+''.join(chunks).encode(self.codec,errors=self.codec_errors),changed,choices
        def checked(selected):
            raw,n,c=render(selected)
            try:return (raw,n,c) if not n or self.same_structure(self.reopen(raw)) else None
            except (ValueError,UnicodeError):return None
        result=checked(groups)
        if result is None and self.kind in EVTEXT_KINDS:
            # Rare safety fallback: isolate only the structurally unsafe
            # page. Never discard already validated unrelated pages.
            good=[]
            for group in groups:
                if checked([group]) is not None:good.append(group)
                else:self.misses['structure_page']+=1
            result=checked(good)
        require(result is not None,'CATALOGO_RELECTURA')
        if result[1]:
            reopened=self.reopen(result[0])
            self.applied_offsets={old[0] for old,new in zip(self.slots,reopened.slots) if old[3]!=new[3]}
            if self.kind in EVTEXT_KINDS:
                # CP932 fallback can serialize to the unchanged source.
                # Count only actual differences after re-parsing the file.
                result=(result[0],len(self.applied_offsets),
                        sum(1 for a,_,role,_ in self.slots if a in self.applied_offsets and role=='choice'))
            if self.kind=='verified_evtext':
                self.probe_pairs=[(old[3],new[3]) for old,new in zip(self.slots,reopened.slots)
                                  if old[3]!=new[3] and 18<=len(old[3])<=240 and 18<=len(new[3])<=240][:24]
        return result

def native_csv_table_proof(table, *, preview_multiline=False):
    from wolf_text import database_role
    require(isinstance(table,dict) and isinstance(table.get('name'),str) and isinstance(table.get('fields'),list) and isinstance(table.get('data'),list),'CSV_NATIVO_ESQUEMA')
    fields=tuple(f.get('name') if isinstance(f,dict) else None for f in table['fields'])
    require(0<len(fields)<=100 and all(isinstance(f,str) and f for f in fields) and len(set(fields))==len(fields),'CSV_NATIVO_ESQUEMA')
    require(1<=len(table['data'])<=20000,'CSV_NATIVO_FILAS')
    expected=[];eligible={};types=None;multiline=0
    for ri,record in enumerate(table['data']):
        cells=record.get('data') if isinstance(record,dict) else None
        require(isinstance(cells,list) and len(cells)==len(fields),'CSV_NATIVO_CELDAS')
        values=[]
        for ci,cell in enumerate(cells):
            require(isinstance(cell,dict) and cell.get('name')==fields[ci] and 'value' in cell and type(cell['value']) in (int,str),'CSV_NATIVO_CELDA')
            value=cell['value'];values.append(str(value))
            if type(value)is int:
                require(-(1<<31)<=value<1<<32,'CSV_NATIVO_NUMERO')
        signature=tuple(type(cell['value']) for cell in cells)
        if types is None:types=signature
        require(signature==types,'CSV_NATIVO_TIPOS')
        first_text=next((ci for ci,cell in enumerate(cells) if isinstance(cell['value'],str)),None)
        for ci,cell in enumerate(cells):
            value=cell['value'];role=database_role(table['name'],fields[ci],ri)
            # Protect identity/name columns and generic descriptions.
            if ci!=first_text and isinstance(value,str) and value.strip() and role in ('dialogue','choice') and unicodedata.normalize('NFKC',fields[ci]).strip() not in ('説明','アイテム説明','スキル説明','解説','Description','Help Text'):
                if any(c in value for c in '\r\n'):
                    multiline+=1
                    if preview_multiline:eligible[(ri,ci)]=role
                else:eligible[(ri,ci)]=role
        expected.append(tuple(values))
    return fields,tuple(expected),eligible,multiline

class NativeDatabaseCSV(ExternalCatalog):
    """Existing WOLF native CSV, scoped to a matching complete typed table.

    This class does not create CSV from a protected resource or add a loader.
    Existing headers, rows, indices, non-display cells, and encoding stay
    unchanged. Input execution is a separate game-owned contract.
    """
    native_static=True
    def __init__(self,raw,table,proof=None):
        self.source=raw;self.kind='native_db_csv';self.misses=collections.Counter();self.layout={};self.codec_errors='strict';self.bad_lines=[]
        require(0<len(raw)<=8<<20 and not raw.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)),'CSV_NATIVO_TAMANO')
        self.bom=b'';self.codec='utf8'
        for marker,codec in ((codecs.BOM_UTF8,'utf8'),(codecs.BOM_UTF16_LE,'utf-16-le'),(codecs.BOM_UTF16_BE,'utf-16-be')):
            if raw.startswith(marker):self.bom=marker;self.codec=codec;break
        self.body=raw[len(self.bom):].decode(self.codec)
        require('\0' not in self.body and self.bom+self.body.encode(self.codec)==raw,'CSV_NATIVO_CODEC')
        rows=csv_row_spans(self.body)
        require(2<=len(rows)<=20001,'CSV_NATIVO_FILAS')
        if proof is None:proof=native_csv_table_proof(table)
        fields,expected,eligible,self.unsupported_multiline=proof
        header=tuple(x[2] for x in rows[0])
        trailing=header==fields+('',)
        require(header==fields or trailing,'CSV_NATIVO_CABECERA')
        require(len(rows)==len(expected)+1 and all(len(r)==len(header) and (not trailing or r[-1][2]=='') for r in rows),'CSV_NATIVO_DIMENSION')
        self.slots=[]
        for ri,row in enumerate(rows[1:]):
            for ci,original in enumerate(expected[ri]):
                a,b,value=row[ci]
                role=eligible.get((ri,ci))
                # Original source must match EVERY cell. On validated reopen,
                # only the already proven visible positions may differ.
                require(value==original or (table is None and role is not None),'CSV_NATIVO_VALOR')
                if role:self.slots.append((a,b,role,value))
        self.proof=proof;self.counts=collections.Counter(role for _,_,role,_ in self.slots)
    def reopen(self,raw):
        return NativeDatabaseCSV(raw,None,self.proof)


def preview_native_csv(table):
    """Render an *open typed table* as a bounded in-memory CSV preview.

    The byte format follows the documented WOLF CSV convention (header,
    quoted strings, trailing comma, CRLF rows). Python round-trip validation
    is not native-engine validation. No loader, protected file, or on-disk
    catalog is created. A caller may only use the returned preview for
    structural validation, not as evidence of an executed import.
    """
    fields,expected,eligible,multiline=native_csv_table_proof(table)
    require(all(not any(c in f for c in '\0\r\n') for f in fields),'CSV_NATIVO_CABECERA')
    def quoted(value):
        require('\0' not in value,'CSV_NATIVO_CODEC')
        return '"'+value.replace('"','""')+'"'
    result=io.BytesIO()
    def emit(parts):
        line=(','.join(parts)+',\r\n').encode('utf8')
        require(result.tell()+len(line)<=8<<20,'CSV_NATIVO_TAMANO')
        result.write(line)
    emit(quoted(f) for f in fields)
    multiline_rows=0
    for ri,record in enumerate(table['data']):
        cells=record['data']
        values=[cell['value'] for cell in cells]
        multiline_rows+=any(isinstance(v,str) and any(c in v for c in '\r\n') for v in values)
        emit(quoted(v) if isinstance(v,str) else str(v) for v in values)
    raw=result.getvalue()
    doc=NativeDatabaseCSV(raw,table)
    require(doc.proof==(fields,expected,eligible,multiline),'CSV_NATIVO_RELECTURA')
    return doc,dict(rows=len(expected),columns=len(fields),cells=len(expected)*len(fields),
                    visible_cells=len(eligible)+multiline,eligible_single_line=len(eligible),
                    visible_multiline=multiline,multiline_rows=multiline_rows,
                    csv_bytes=len(raw),structural_verified=True,runtime_verified=False)



def preview_native_csv_replacements(table, replacements):
    """Validate exact cell substitutions in memory, including physical newlines.

    Never used by the live translator. Only an already open typed source is
    accepted. Input to a real WOLF import remains blocked until verified.
    """
    baseline, report = preview_native_csv(table)
    proof = native_csv_table_proof(table, preview_multiline=True)
    fields, expected, eligible, _ = proof
    require(isinstance(replacements,dict) and all(
        isinstance(key,tuple) and len(key)==2 and all(type(i) is int for i in key)
        and key in eligible and isinstance(dst,str) for key,dst in replacements.items()
    ), 'CSV_PREVIEW_CAMPO')
    rows = csv_row_spans(baseline.body)
    edits = []
    new_values = [list(row) for row in expected]
    for (ri,ci),dst in sorted(replacements.items()):
        a,b,src = rows[ri+1][ci]
        if src == dst:continue
        require('\x00' not in dst and dst.strip() and visible_payload(dst), 'CSV_PREVIEW_INVISIBLE')
        # The same physical separators must occur in exactly the same order.
        # Preserve per-line command sequences and empty/control-only lines.
        old_parts = re.split(r'(\r\n|\r|\n)',src)
        new_parts = re.split(r'(\r\n|\r|\n)',dst)
        require(old_parts[1::2]==new_parts[1::2], 'CSV_PREVIEW_SALTOS')
        for before,after in zip(old_parts[::2],new_parts[::2]):
            require(ESCAPE.findall(before)==ESCAPE.findall(after), 'CSV_PREVIEW_CONTROL')
            require(not re.search(r'<<#|<</#>>',after) and not after.lstrip().startswith(('/','@','---')), 'CSV_PREVIEW_CONTROL')
            require(not any(unicodedata.category(c) in ('Cc','Cs') for c in ESCAPE.sub('',after)), 'CSV_PREVIEW_CONTROL')
            if visible_payload(before):
                require(visible_payload(after), 'CSV_PREVIEW_INVISIBLE')
            else:
                require(before==after, 'CSV_PREVIEW_INVISIBLE')
        raw_value = '"'+dst.replace('"','""')+'"'
        edits.append((a,b,raw_value))
        new_values[ri][ci] = dst
    chunks=[];pos=0
    for a,b,dst in edits:
        chunks.extend((baseline.body[pos:a],dst));pos=b
    chunks.append(baseline.body[pos:])
    raw=''.join(chunks).encode('utf8')
    require(len(raw)<=8<<20, 'CSV_NATIVO_TAMANO')
    checked=NativeDatabaseCSV(raw,None,proof)
    complete_baseline=NativeDatabaseCSV(baseline.source,table,proof)
    require(complete_baseline.same_structure(checked), 'CSV_PREVIEW_ESTRUCTURA')
    result_rows=csv_row_spans(checked.body)
    require([[v for _,_,v in row] for row in result_rows]==
            [list(fields)+['']]+[row+[''] for row in new_values], 'CSV_PREVIEW_RELECTURA')
    return raw,dict(report, replaced_cells=len(edits),
                    replaced_multiline=sum(any(c in expected[r][i] for c in '\r\n')
                        for r,i in replacements if expected[r][i]!=replacements[(r,i)]),
                    csv_bytes=len(raw),runtime_verified=False)


LEGACY_EVTEXT_CORE='37d79c7a9a2efc4a8c1e4d8a8b387f76868e77f771928055c71367acb066db49'

def legacy_evtext_contract(root,basic_folder):
    # Inspected original common event 187: builds Data/<string>, reads
    # script lines, dispatches slash controls, then displays cself[7] via 101.
    # Exact resource identity, not shared Game.exe fingerprint.
    from pathlib import Path
    from wolf_inventory import ordinary
    import hashlib
    core=Path(root)/'Data'/basic_folder/'CommonEvent.dat'
    try:return ordinary(core) and core.is_file() and core.stat().st_size<=32<<20 and hashlib.sha256(core.read_bytes()).hexdigest()==LEGACY_EVTEXT_CORE
    except (OSError,ValueError):return False

def legacy_evtext_directories(data):
    from wolf_inventory import ordinary
    try:
        return sorted(p for p in data.iterdir() if p.name.casefold() in ('evtext','evtext2') and ordinary(p) and p.is_dir())
    except OSError:return []

def verified_evtext_contract(root,basic_folder):
    from pathlib import Path
    from wolf_inventory import ordinary
    from wolf_text import common_events,EvtextLoaderProbe
    core=Path(root)/'Data'/basic_folder/'CommonEvent.dat'
    try:
        if not ordinary(core) or not core.is_file() or not 0<core.stat().st_size<=32<<20:return False
        if not core.resolve().is_relative_to(Path(root).resolve()):return False
        probe=EvtextLoaderProbe()
        common_events(core.read_bytes(),probe)
        return bool(probe.events)
    except (OSError,ValueError,IndexError,RuntimeError):return False

def catalog_kind(relative,legacy_reader=False,verified_reader=False):
    p=relative.parts
    if legacy_reader and len(p)==2 and p[0].casefold() in ('evtext','evtext2') and relative.suffix.lower()=='.txt':return 'legacy_evtext'
    if len(p)==2 and p[0].casefold()=='evtext' and EVTEXT_NAME.fullmatch(p[1]):return 'evtext'
    if verified_reader and len(p)==2 and p[0].casefold()=='evtext' and relative.suffix.lower()=='.txt':return 'verified_evtext'
    if len(p)==3 and p[:2]==('AddLanguage','ENG') and p[2] in ('EventErotic.txt','EventMasturbation.txt','EventScene.txt','EventSexualContact.txt','GameGuide.txt','MiniEvent.txt','TaskList.txt'):return 'tags'
    if p==('AddLanguage','Restaurant.csv'):return 'restaurant'
    if len(p)==2 and p[0].casefold()=='text' and relative.suffix.lower()=='.txt':return 'scene_script'
    return None

def opening_slots(relative,doc):
    p=relative.parts
    if doc.kind=='scene_script' and __import__('unicodedata').normalize('NFKC',relative.stem).casefold() in ('op','opening','intro','prologue'):return {a for a,_,_,_ in doc.slots[:100]}
    if p[:2]==('AddLanguage','ENG') and p[-1] in ('EventScene.txt','GameGuide.txt','TaskList.txt'):
        return {a for a,_,_,_ in doc.slots[:100 if p[-1]=='EventScene.txt' else 24]}
    if doc.kind=='legacy_evtext' and p[-1].startswith(('00_','01_')):return {a for a,_,_,_ in doc.slots[:32]}
    if len(p)==2 and p[0].casefold()=='evtext' and p[-1].casefold().startswith(('000_','hev_00_')):
        return {a for a,_,_,_ in doc.slots[:24]}
    return set()

