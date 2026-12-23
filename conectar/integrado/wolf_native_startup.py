"""Experimental WOLF map-local CSV startup, constrained to one audited revision.
Only the translator's private copy is changed. Native database files remain
untouched. An actual native export is required before any UDB input.
"""
import collections, copy, hashlib, json, re, struct, tempfile, time, uuid
from pathlib import Path
from wolf_text import Reader, Resource, commands, require, ESCAPE, translation_role, visible_payload
from wolf_inventory import ordinary
from wolf_catalog import native_csv_table_proof, preview_native_csv_replacements, NativeDatabaseCSV, csv_row_spans
from wolf_translation_list import safe_value

PROFILE_EXE='49aab8c306f8a66aa33df3e10251c77a045e0d63b6b0682e4de5ffd9184ae149'
PROFILE_UDB='ac60de1d34d14130f157603f4713afc9821bd5f6c3660943adf3b9b260260530'
PROFILE_EXPORT='7359e907486f905cc909ef6185459246f719842fb50d3e7ed326088de4a0486b'
TABLES={22:1867,32:25}
# Official WOLF 3.396 lab: export/import/readback once in mode 102 and
# compressed mode 103. Run 51218581491, GamePro presentation still unverified.
VERIFIED_TRIGGER=2
META=bytes.fromhex('0201ff00002020202040420f0040420f0040420f0040420f0000000000000000000000000000000000030303002302')
DISABLED=bytes.fromhex('0201ff000021202020e0c8100040420f0040420f0040420f0001000000000000000000000000000000030303002402')
U=lambda n:struct.pack('<I',n)
S=lambda b:U(len(b)+1)+b+b'\0'

def cmd(op,args=(),fields=()):
    return bytes([len(args)+1])+U(op)+b''.join(U(v) for v in args)+bytes([0,len(fields)])+b''.join(S(v) for v in fields)+b'\0'

def csv_cmd(table,start,count,path,writing=False):
    require(type(table) is int and 0<=table<10000 and type(start) is int and start>=0 and type(count) is int and 1<=count<=20000,
            'CSV_ARRANQUE_OPERANDO')
    require(re.fullmatch(r'Data/IaWolfNativeV2/[0-9a-f]{32}/[A-Za-z0-9_-]+\.csv',path),'CSV_ARRANQUE_RUTA')
    return cmd(251,[table,start,0,4608 if writing else 512,count],[path.encode('ascii'),b'',b'',b''])

def map_layout(raw):
    doc=Resource(raw)
    require(raw[:16]==b'\0'*10+b'WOLFM\0' and raw[16:20]==U(85) and raw[24] in (102,103),'CSV_ARRANQUE_MAPA_VERSION')
    r=Reader(doc.body)
    if not doc.compressed:r.take(25)
    r.string();r.u();w,h=r.count(8192),r.count(8192)
    count_at=r.p;n=r.count(10000)
    require(w>1 and h>1 and r.b[r.p:]!=b'\xa0','CSV_ARRANQUE_MAPA_VACIO')
    if r.u()!=0xffffffff:r.take(w*h*12-4)
    positions=set();ids=set()
    for _ in range(n):
        r.expect(b'o9\x30\0\0');i=r.u();r.string();x,y=r.u(),r.u()
        require(i not in ids and 0<=x<w and 0<=y<h,'CSV_ARRANQUE_EVENTO')
        ids.add(i);positions.add((x,y));pages=r.count(500);r.expect(bytes(4))
        for _ in range(pages):
            r.expect(b'y');r.u();r.string();r.take(47)
            for _ in range(r.count(65536)):
                r.one();r.take(r.one()*4);r.expect(b'\x01\0')
            commands(r,collections.Counter(),'utf8')
            width=r.u();require(width in (3,4),'CSV_ARRANQUE_PAGINA')
            r.take(width);r.expect(b'z')
        r.expect(b'p')
    require(r.b[r.p:]==b'f','CSV_ARRANQUE_COLA')
    return doc,count_at,n,max(ids,default=-1)+1,positions,w,h

def append_event(raw,script,trigger=None):
    # No text pictures, UI, input emulation or calls to game events.
    trigger=VERIFIED_TRIGGER if trigger is None else trigger
    require(trigger is not None and 0<=trigger<=7,'CSV_ARRANQUE_LAB_PENDIENTE')
    require(1<=len(script)<=260,'CSV_ARRANQUE_COMANDOS')
    doc,at,n,event_id,used,w,h=map_layout(raw)
    require(event_id<=9999 and n<10000,'CSV_ARRANQUE_EVENTO_ID')
    # A never occupied corner, invisible event with no movement route.
    x,y=next(((x,y) for y in range(h) for x in range(w) if (x,y) not in used and (x,y)!=(0,0)),(-1,-1))
    require(x>=0,'CSV_ARRANQUE_POSICION')
    def page(meta,cs):
        return b'y'+U(0xffffffff)+S(b'')+meta+U(0)+U(len(cs))+b''.join(cs)+U(3)+b'\0'*3+b'z'
    meta=bytearray(META);meta[4]=trigger
    a=page(bytes(meta),list(script)+[cmd(121,[1100000,1,0,0]),cmd(0)])
    b=page(DISABLED,[cmd(0)])
    event=b'o9\x30\0\0'+U(event_id)+S(b'IA WOLF Native CSV V2')+U(x)+U(y)+U(2)+U(0)+a+b+b'p'
    body=doc.body
    payload=body[:at]+U(n+1)+body[at+4:-1]+event+b'f'
    if doc.compressed:
        from lz4.block import compress
        z=compress(payload,store_size=False);result=doc.prefix+U(len(payload))+U(len(z))+z
    else:result=payload
    changed=Resource(result)
    require(changed.counts['map_events']==doc.counts['map_events']+1 and list(changed.slots)==list(doc.slots),'CSV_ARRANQUE_RELECTURA')
    # Undo the one count and appended event and demand exact original payload.
    require(changed.body[:at]+U(n)+changed.body[at+4:-(len(event)+1)]+b'f'==body,'CSV_ARRANQUE_ORIGINAL')
    return result

def digest(raw):return hashlib.sha256(raw).hexdigest()
def filehash(path):
    require(ordinary(path) and path.is_file(),'CSV_ARRANQUE_RUTA')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def atom(path,data):
    require(ordinary(path.parent) and path.parent.is_dir(),'CSV_ARRANQUE_RUTA')
    if path.exists() or path.is_symlink():require(ordinary(path) and path.is_file(),'CSV_ARRANQUE_RUTA')
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        t=Path(f.name);f.write(data)
    try:t.replace(path)
    finally:t.unlink(missing_ok=True)
def bounded(path,max_size=8<<20):
    require(ordinary(path) and path.is_file() and 0<path.stat().st_size<=max_size,'CSV_ARRANQUE_ARCHIVO')
    return path.read_bytes()

def exact_table_rows(table,snapshot):
    # Full native export must agree cell by cell, before using it as a locator.
    # WOLF CSV serializes int32 as signed decimal. Some open typed catalogs
    # serialize the identical 32-bit bits as unsigned. Never coerce strings,
    # arbitrary different numbers, or a value outside the int32/uint32 range.
    proof=native_csv_table_proof(table,preview_multiline=True)
    try:
        NativeDatabaseCSV(snapshot,table,proof)
        return table,proof,0
    except ValueError as error:
        if str(error)!='CSV_NATIVO_VALOR':raise
        # Build a typed, private in-memory projection; the exported source
        # and native snapshot remain immutable. Recheck EVERY cell, the
        # ordered headers, dimensions, trailing delimiters and field types.
        normalized=copy.deepcopy(table);count=0
        for row in normalized['data']:
            for cell in row['data']:
                value=cell['value']
                if type(value) is int and (1<<31)<=value<(1<<32):
                    cell['value']=value-(1<<32);count+=1
        if not count:raise
        proof=native_csv_table_proof(normalized,preview_multiline=True)
        NativeDatabaseCSV(snapshot,normalized,proof)
        return normalized,proof,count

def eligible_translation(src,dst):
    if not isinstance(dst,str) or src==dst or not safe_value(dst) or not visible_payload(dst):return False
    old=re.split(r'(\r\n|\r|\n)',src);new=re.split(r'(\r\n|\r|\n)',dst)
    if old[1::2]!=new[1::2]:return False
    for a,b in zip(old[::2],new[::2]):
        if ESCAPE.findall(a)!=ESCAPE.findall(b) or re.search(r'<<#|<</#>>',b) or b.lstrip().startswith(('/','@','---')):return False
        if visible_payload(a)!=visible_payload(b) or not visible_payload(a) and a!=b:return False
        if not safe_value(b):return False
    return True

def table_plan(table,snapshot,bank,report=None):
    table,proof,signed=exact_table_rows(table,snapshot)
    fields,expected,eligible,_=proof
    if report is not None:
        report.update(signed32_equivalences=signed,aligned_cells=len(fields)*len(expected),eligible_cells=len(eligible))
    replacements={}
    for (r,c),role in sorted(eligible.items()):
        src=expected[r][c]
        if not safe_value(src):continue
        dst=bank.lookup(translation_role(role,src),src)
        if eligible_translation(src,dst):replacements[r,c]=dst
    if not replacements:return None
    # Keep every verified replacement within the command budget. When more
    # than 120 disjoint ranges exist, join the closest neighboring ranges.
    # Intervening rows are exact native-snapshot values, NOT changed cells.
    ranges=[]
    for r in sorted({r for r,c in replacements}):
        if ranges and r==ranges[-1][1]+1:ranges[-1]=(ranges[-1][0],r)
        else:ranges.append((r,r))
    while len(ranges)>120:
        i=min(range(len(ranges)-1),key=lambda j:ranges[j+1][0]-ranges[j][1])
        ranges[i:i+2]=[(ranges[i][0],ranges[i+1][1])]
    raw,preview_report=preview_native_csv_replacements(table,replacements)
    text=raw.decode('utf8');spans=csv_row_spans(text)
    header=text[:spans[1][0][0]]
    parts=[]
    for a,b in ranges:
        start=spans[a+1][0][0];end=spans[b+2][0][0] if b+2<len(spans) else len(text)
        piece=(header+text[start:end]).encode('utf8')
        require(len(csv_row_spans(piece.decode('utf8')))==b-a+2,'CSV_ARRANQUE_RANGO')
        parts.append((a,b-a+1,piece))
    # Compare normalized rows so native optional trailing delimiters/BOM may vary.
    expected_hash=row_digest(raw)
    return parts,preview_report['replaced_cells'],expected_hash

def row_digest(raw):
    rows=csv_row_spans(raw.decode('utf-8-sig'))
    values=[[v for _,_,v in r] for r in rows]
    if all(r and r[-1]=='' for r in values):values=[r[:-1] for r in values]
    return digest(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode('utf8'))

def load_tables(source):
    # Bounded JSON, one type at a time. Do not retain the huge full export.
    raw=bounded(source,192<<20)
    require(digest(raw)==PROFILE_EXPORT,'CSV_ARRANQUE_EXPORTACION_CAMBIO')
    text=raw.decode('utf-8-sig');del raw
    m=re.match(r'\s*\{\s*"types"\s*:\s*\[',text)
    require(m is not None,'CSV_ARRANQUE_EXPORTACION')
    decoder=json.JSONDecoder();i=m.end();out={}
    for k in range(max(TABLES)+1):
        while i<len(text) and text[i].isspace():i+=1
        value,i=decoder.raw_decode(text,i)
        if k in TABLES:
            require(len(value.get('data',[]))==TABLES[k],'CSV_ARRANQUE_FILAS')
            out[k]=value
        del value
        while i<len(text) and text[i].isspace():i+=1
        if k<max(TABLES):
            require(text[i]==',','CSV_ARRANQUE_EXPORTACION');i+=1
    return out

class NativeStartup:
    def __init__(self,adapter,folder):
        self.ad=adapter;self.worker=adapter.worker;self.side=adapter.side;self.copy=adapter.copy;self.source=adapter.wolf_source
        self.folder=folder;self.active=set();self.plan={};self.previous=None;self.record=None
        self.state=self.side/'native-csv-v2';self.receipt=self.state/'receipt.json'
        self.profile=False
        if adapter.sha!=PROFILE_EXE or adapter.game.name.casefold()!='gamepro.exe':
            return
        try:
            self.state.mkdir(exist_ok=True);require(ordinary(self.state),'CSV_ARRANQUE_RUTA')
            if self.receipt.exists():self.recover()
            if VERIFIED_TRIGGER is None or folder is None:return
            p=self.source/'Data'/'BasicData'/'DataBase.dat'
            src=folder/'db'/'DataBase.json'
            require(filehash(p)==PROFILE_UDB and filehash(src)==PROFILE_EXPORT,'CSV_ARRANQUE_PERFIL')
            require(filehash(self.copy/'Data'/'BasicData'/'DataBase.dat')==PROFILE_UDB,'CSV_ARRANQUE_BASE_COPIA')
            require(not (self.source/'Data'/'IaWolfNativeV2').exists(),'CSV_ARRANQUE_RUTA_RESERVADA')
            self.profile=True
            self.worker['native_startup_revision']='map-csv-v3'
            self.worker.setdefault('native_startup_state','eligible')
            self.worker.setdefault('native_startup_runtime_verified',False)
        except (OSError,ValueError,TypeError,UnicodeError,KeyError) as e:
            self.profile=False;self.worker.update(native_startup_state='blocked',native_startup_error=str(e) if re.fullmatch(r'CSV_[A-Z_]+',str(e)) else type(e).__name__)
    def csv_root(self,nonce):
        require(re.fullmatch(r'[0-9a-f]{32}',nonce) is not None,'CSV_ARRANQUE_RUTA')
        root=self.copy/'Data'/'IaWolfNativeV2'/nonce
        require(all(ordinary(p) and p.is_dir() for p in (self.copy,self.copy/'Data',root.parent,root)),'CSV_ARRANQUE_RUTA')
        return root
    def target(self,name):
        require(re.fullmatch(r'Map[0-9]{3}\.mps',name) is not None,'CSV_ARRANQUE_RUTA')
        p=self.copy/'Data'/'MapData'/name
        require(all(ordinary(v) for v in (self.copy,self.copy/'Data',p.parent,p)) and p.is_file(),'CSV_ARRANQUE_RUTA')
        return p
    def restore(self,record):
        for m in record['maps']:
            path=self.target(m['name']);backup=self.state/(record['nonce']+'-'+m['name'])
            raw=bounded(backup,32<<20)
            require(digest(raw)==m['original'],'CSV_ARRANQUE_RESPALDO')
            now=bounded(path,32<<20);h=digest(now)
            require(h in (m['original'],m['patched']) or Resource(raw).same_structure(Resource(now)),'CSV_ARRANQUE_MAPA_CAMBIO')
            if h==m['patched']:atom(path,raw)
        self.active.clear()
    def collect(self,record):
        nonce=record['nonce'];root=self.csv_root(nonce);candidates=[]
        for m in record['maps']:
            name=Path(m['name']).stem
            paths=[root/f'{name}-{t}-before.csv' for t in TABLES]
            if all(ordinary(p) and p.is_file() and 0<p.stat().st_size<=8<<20 for p in paths):
                candidates.append((min(p.stat().st_mtime_ns for p in paths),m['name']))
        if not candidates:
            self.worker['native_startup_state']='probe_no_native_output';return
        _,name=min(candidates)
        self.previous=(root,name)
        self.worker.update(native_startup_state='native_snapshot_observed',native_startup_maps_observed=len(candidates))
        if record.get('expected'):
            ok=True
            for t,expected in record['expected'].items():
                path=root/f'{Path(name).stem}-{t}-after.csv'
                try:ok=ok and row_digest(bounded(path))==expected
                except (ValueError,OSError,UnicodeError):ok=False
            self.worker.update(native_startup_state='native_udb_readback_verified' if ok else 'native_udb_readback_mismatch',
                               native_startup_runtime_verified=ok,native_startup_verified_cells=record.get('cells',0) if ok else 0)
    def recover(self):
        record=json.loads(bounded(self.receipt,64<<10))
        require(record.get('schema')==2 and record.get('profile')==PROFILE_EXE and re.fullmatch(r'[0-9a-f]{32}',record.get('nonce','')) and 1<=len(record['maps'])<=8,'CSV_ARRANQUE_RECIBO')
        self.restore(record)
        self.collect(record)
    def prioritize(self,bank,pending,cancelled=lambda:False):
        # Native-bound display cells take priority over the remaining export
        # catalog. This runs only once in the background, never delays opening.
        if not self.profile or cancelled():return
        try:
            tables=load_tables(self.folder/'db'/'DataBase.json')
            keys={}
            for table in tables.values():
                _,expected,eligible,_=native_csv_table_proof(table,preview_multiline=True)
                for (r,c),role in sorted(eligible.items()):
                    if cancelled():return
                    src=expected[r][c]
                    if not safe_value(src):continue
                    for key in bank.segments(translation_role(role,src),src):
                        if not bank.prior(*key) and key not in bank.rejected:keys[key]=None
            # Preserve the normal native queue, but move the actual compatible
            # UDB candidates ahead of unbound exported contexts.
            if keys:
                remaining=[key for key in pending if key not in keys]
                pending.clear();pending.extend(keys);pending.extend(remaining)
            self.worker['native_startup_priority_keys']=len(keys)
        except (OSError,ValueError,UnicodeError,TypeError,IndexError,KeyError) as exc:
            self.worker['native_startup_priority_error']=type(exc).__name__
    def prepare_plan(self,bank):
        if not self.profile or self.previous is None or self.worker.get('native_startup_state')=='native_udb_readback_mismatch':return
        try:
            root,name=self.previous;tables=load_tables(self.folder/'db'/'DataBase.json')
            reports={}
            for t,table in tables.items():
                path=root/f'{Path(name).stem}-{t}-before.csv';report={}
                value=table_plan(table,bounded(path),bank,report)
                reports[str(t)]=report
                if value:self.plan[t]=value
            state='native_plan_ready' if self.plan else 'native_plan_empty'
            self.worker.update(native_startup_alignment='exact_int32' if any(r['signed32_equivalences'] for r in reports.values()) else 'exact',
                               native_startup_state=state,native_startup_plan_state=state,
                               native_startup_signed32_equivalences=sum(r['signed32_equivalences'] for r in reports.values()),
                               native_startup_aligned_cells=sum(r['aligned_cells'] for r in reports.values()),
                               native_startup_eligible_cells=sum(r['eligible_cells'] for r in reports.values()),
                               native_startup_planned_cells=sum(v[1] for v in self.plan.values()))
        except (OSError,ValueError,UnicodeError,TypeError,IndexError,KeyError) as e:
            self.plan.clear();self.worker.update(native_startup_alignment='unverified',native_startup_state='native_snapshot_unaligned',native_startup_plan_state='native_snapshot_unaligned',native_startup_planned_cells=0,native_startup_error=str(e) if re.fullmatch(r'[A-Z_Ñ]+',str(e)) else type(e).__name__)
    def install(self):
        if not self.profile:return
        # A captured snapshot with no safe plan is not an instruction to
        # probe forever. Preserve the snapshot and explain the actual blocker.
        # A later opening can use a larger local cache without re-probing.
        if self.previous is not None and not self.plan:return
        nonce=uuid.uuid4().hex;folder=self.copy/'Data'/'IaWolfNativeV2'
        folder.mkdir(exist_ok=True);require(ordinary(folder),'CSV_ARRANQUE_RUTA')
        root=folder/nonce;root.mkdir();self.csv_root(nonce)
        prefix=f'Data/IaWolfNativeV2/{nonce}'
        maps=[self.target(f'Map{i:03d}.mps') for i in range(8)] if not self.previous else [self.target(self.previous[1])]
        record=dict(schema=2,profile=PROFILE_EXE,nonce=nonce,maps=[],expected={},cells=0)
        patches=[]
        for path in maps:
            raw=bounded(path,32<<20);orig=bounded(self.source/'Data'/'MapData'/path.name,32<<20)
            require(Resource(orig).same_structure(Resource(raw)),'CSV_ARRANQUE_MAPA_CAMBIO')
            name=path.stem;script=[]
            for t,n in TABLES.items():
                stem=f'{name}-{t}'
                script.append(csv_cmd(t,0,n,f'{prefix}/{stem}-before.csv',True))
                if t in self.plan:
                    parts,cells,expected=self.plan[t]
                    for a,count,piece in parts:
                        fname=f'{stem}-{a}-input.csv';atom(root/fname,piece)
                        script.append(csv_cmd(t,a,count,f'{prefix}/{fname}'))
                    script.append(csv_cmd(t,0,n,f'{prefix}/{stem}-after.csv',True))
                    record['expected'][str(t)]=expected;record['cells']+=cells
            changed=append_event(raw,script)
            backup=self.state/(nonce+'-'+path.name);atom(backup,raw)
            record['maps'].append(dict(name=path.name,original=digest(raw),patched=digest(changed)));patches.append((path,changed))
        atom(self.receipt,json.dumps(record,separators=(',',':')).encode('utf8'))
        self.record=record
        try:
            for path,raw in patches:
                atom(path,raw);require(path.read_bytes()==raw,'CSV_ARRANQUE_RELECTURA')
                self.active.add(path)
        except BaseException:
            self.restore(record);raise
        self.worker.update(native_startup_state='native_import_armed' if self.plan else 'native_probe_armed',
                           native_startup_maps=len(patches),native_startup_planned_cells=record['cells'],
                           native_startup_runtime_verified=False,export_pending_scan=True)
    def finish(self):
        if self.record:
            self.restore(self.record)
            self.collect(self.record)
