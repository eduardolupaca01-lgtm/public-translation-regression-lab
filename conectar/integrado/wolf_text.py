"""WOLF. Lectura estructural completa antes de producir una copia con textos localizados."""
import collections,struct,re,unicodedata

def require(ok,code):
    if not ok:raise ValueError(code)
class Reader:
    def __init__(self,b):self.b=b;self.p=0
    def take(self,n):
        require(0<=n<=len(self.b)-self.p,'TRUNCADO')
        self.p+=n
        return self.b[self.p-n:self.p]
    def u(self):return int.from_bytes(self.take(4),'little')
    def count(self,lim):
        n=self.u();require(n<=lim,'CONTEO');return n
    def one(self):return self.take(1)[0]
    def expect(self,b):require(self.take(len(b))==b,'ESTRUCTURA')
    def string(self):
        raw=self.take(self.count(1024*1024))
        require(raw[-1:]==b'\0' and b'\0' not in raw[:-1],'CADENA')
        return raw[:-1]
    def strings(self):
        for _ in range(self.count(4096)):self.string()

def probable_display_text(value):
    # Diagnostic only: human-like text outside a verified presentation slot.
    # Exclude common paths, controls, identifiers and code-like delimiters.
    if not 5<=len(value)<=1200 or re.search(r'[\\/{}<>=$@|_\x00]',value):return False
    if re.search(r'[ぁ-ヿ一-鿿]',value):return len(value)>=8 and bool(re.search(r'[。！？、…\s]',value))
    return len(re.findall(r"[A-Za-zÀ-ÿ]{2,}",value))>=3

def inventory_field(review,start,raw,encoding):
    # Structural inventory only, including short strings, paths and empty
    # fields. No text retained, no inference of presentation eligibility.
    if not isinstance(review,Slots):return
    review.field_count+=1
    if len(review.field_inventory)>=200000:
        review.inventory_limited=True
        return
    try:value=raw.decode(encoding)
    except UnicodeError:kind='decode_error'
    else:
        kind='empty' if not value.strip() else 'probable' if probable_display_text(value) else 'other'
    review.field_inventory[start]=kind

def audit_field(review,start,kind,raw,encoding):
    if not isinstance(review,Slots):return
    try:value=raw.decode(encoding)
    except UnicodeError:return
    if probable_display_text(value):
        if len(review.audit_fields)<50000:review.audit_fields[start]=kind
        else:review.audit_limited=True

def commands(r,counts,encoding,extra=False,review=None):
    pending=None;scene_pending=None
    scene=getattr(review,"scene_profile",False)
    for line in range(r.count(200000)):
        argument_at=r.p+5
        n=r.one()
        require(n>0,'PARAMETROS')
        op=r.u();args=[r.u() for _ in range(n-1)];indent=r.one()
        fields=[]
        for _ in range(r.one()):
            pos=r.p
            raw=r.string()
            fields.append((pos,r.p,raw))
        route=r.one()
        if route:
            require(route==1,'RUTA')
            r.take(6)
            for _ in range(r.count(65536)):
                r.one();r.take(r.one()*4);r.expect(b'\x01\x00')
        if extra:r.take(r.one())
        counts['commands']+=1
        # Metadata only: 251 is CSV I/O, not proof of import direction or execution.
        # Record literal references to existing data paths; never synthesize commands.
        if isinstance(review,Slots) and op==251 and len(args)==5 and len(fields)==4:
            value=fields[0][2].decode(encoding,errors='replace').replace('\\','/')
            if re.fullmatch(r'(?i)Data/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.csv',value):
                key=value.casefold()
                if key in review.csv_io_refs or len(review.csv_io_refs)<256:review.csv_io_refs.add(key)
                else:review.csv_input_limited=True
                # Official WOLF 3.396.2024.913 Editor laboratory:
                # UDB CSV input created with (table,start,max)=(0,0,1)
                # and (2,3,4) encoded [table,start,0,512,max].
                # A matching input instruction is still not runtime proof.
                if (args[2:4]==[0,512] and args[0]<10000 and args[1]<10000
                        and 0<args[4]<=20000 and not any(raw for _,_,raw in fields[1:])
                        and route==0):
                    if review.csv_input_count>=4096 or key not in review.csv_io_refs:
                        review.csv_input_limited=True
                    else:
                        review.csv_input_count+=1
                        review.csv_input_refs.setdefault(key,set()).add((args[0],args[1],args[4]))
        if isinstance(review,Slots) and op==210 and args and 500000<=args[0]<510000:
            review.calls.setdefault(getattr(review,'event',-1),set()).add(args[0]-500000)
        if isinstance(review,Slots) and op==150 and fields and any(re.fullmatch(r'(?i)(?:Picture[/\\])?(?:OPtext|IntroText|TitleText)[_-]?\d+\.(?:png|bmp|jpg)',raw.decode(encoding,errors='replace')) for _,_,raw in fields):
            counts['image_text_assets']+=1
        # Verified display pipeline: assignment to S0 immediately consumed by
        # the same-indentation log event. Never replace arbitrary variables.
        if pending is not None:
            previous_indent,(start,end,raw)=pending
            if op==210 and args in ([500027,0],[500028,0]) and not fields and previous_indent==indent:
                counts['dialogue']+=1;counts['variable_dialogue']+=1
                if getattr(review,'event',-1)==110:review.priority.add(start)
                try:review.append((start,end,'dialogue',raw.decode(encoding)))
                except UnicodeError:pass
            pending=None
        if scene and scene_pending is not None:
            previous_indent,(start,end,raw)=scene_pending
            if op==210 and args==[501150,85,0,0,0,0,0,1600005,1600005,1600005,1600005,1600005] and previous_indent==indent and not fields:
                try:
                    review.append((start,end,'dialogue',raw.decode(encoding)))
                    review.events[start]=review.event
                    counts['dialogue']+=1;counts['variable_dialogue']+=1
                except UnicodeError:pass
            scene_pending=None
        if scene and op==122 and args==[1600005,0,0] and len(fields)==1:
            scene_pending=(indent,fields[0])
        if getattr(review,'variable_dialogue',False) and op==122 and args==[3000000,0] and len(fields)==1:
            pending=(indent,fields[0])
        if getattr(review,'center_choices',False) and getattr(review,'event',-1)==63 and line==48:
            # The validated message-window initializer sets Sys3 from a scale
            # which can be zero. -1 selects WOLF's native default center.
            require(op==121 and args in ([9000003,16,1600088,8192],[9000003,0xffffffff,0,0]) and not fields,'LAYOUT_CONTRATO')
            review.layout[argument_at+4]=struct.pack('<III',0xffffffff,0,0)
        role=None;selected=fields
        if op==101 and len(fields)==1:role='dialogue'
        elif op==102 and 1<=len(fields)<=20:role='choice'
        # WOLF text-picture display (low byte 0x20); not file images (0x30),
        # movement/deletion or script strings. All numeric layout operands stay intact.
        elif op==150 and len(args)>=11 and args[0]&255==32 and len(fields)==1:
            role='picture'
        elif op==250 and getattr(review,'variable_dialogue',False) and len(args)==4 and args[:2]==[0,0] and 33<=args[2]<=36 and args[3]==2 and len(fields)==4 and not any(v for _,_,v in fields[1:]):
            # Exact verified catalog: database row 0, display-choice string
            # fields 33..36. Do not translate unrelated database assignments.
            role='choice';selected=fields[:1];counts['variable_choice']+=1
        elif scene and op==122 and getattr(review,'event',-1)==77 and line in (64,69,74,79,84,89,92) and args==[1600007,0,0] and len(fields)==1:
            # Branches assign display variable 7, rendered at command 113.
            role='choice'
        elif scene and op==300 and len(fields)==2 and ((args==[0,4114,450,60,0] and fields[0][2].decode(encoding,errors='replace')=='┃　┣ミニ題名') or (args==[0,4112,0] and fields[0][2].decode(encoding,errors='replace')=='┃　┣何をしているのか表示')):
            role='choice';selected=fields[1:]
        elif scene and op==210 and len(args)==13 and args[:3]==[500012,16904277,2] and len(fields)==6 and not any(fields[i][2] for i in (0,4,5)):
            # Verified choice renderer: prompt and two visible choices.
            start,end,raw=fields[1]
            try:
                review.append((start,end,'dialogue',raw.decode(encoding)))
                review.events[start]=review.event;counts['dialogue']+=1
            except UnicodeError:pass
            role='choice';selected=fields[2:4];counts['variable_choice']+=2
        elif op==122 and getattr(review,'character_message',False) and getattr(review,'event',-1)==250 and line in (3,7) and args==[1600005,0,0] and len(fields)==1:
            role='hud'
        elif op==122 and getattr(review,'character_message',False) and getattr(review,'event',-1)==245 and line==36 and args==[1600005,0,0] and len(fields)==1:
            # Local variable 5 is directly displayed in the following choice.
            role='choice'
        elif op==210 and getattr(review,'character_message',False) and ((len(args)==4 and args[:2]==[500246,4113]) or (len(args)==5 and args[:2]==[500246,4114])) and len(fields)==2:
            role='dialogue';selected=fields[1:]
        # Count unclassified strings by opcode and field index, never expose
        # their content or auto-promote assignments / identifiers.
        marked={a for a,_,_ in selected} if role else set()
        for idx,(start,_,raw) in enumerate(fields):
            inventory_field(review,start,raw,encoding)
            if start not in marked:audit_field(review,start,('command',op,len(args),idx),raw,encoding)
        if role:
            group=max((width(v.decode(encoding,errors='replace')) for _,_,v in selected),default=0)
            for start,end,field in selected:
                counts[role]+=1
                try:source=field.decode(encoding)
                except UnicodeError:continue
                if review is not None:
                    review.append((start,end,role,source))
                    if isinstance(review,Slots):
                        review.events[start]=getattr(review,'event',-1)
                        if op==101:review.native_dialogue[start]=getattr(review,'layout_group',getattr(review,'event',-1))
                        elif op==150 and role=='picture':review.picture_geometry[start]=(getattr(review,'layout_group',getattr(review,'event',-1)),tuple(args))
                    if getattr(review,'variable_dialogue',False) and getattr(review,'event',-1) in (110,111,112,113,114):review.priority.add(start)
                    if getattr(review,'opening_events',()) and getattr(review,'event',-1) in review.opening_events and role=='dialogue':review.priority.add(start)
                    if hasattr(review,'limits') and role=='choice':review.limits[start]=max(group+1,int(group*(1.25 if group<=10 else 1.55)))
                    if hasattr(review,'limits') and role in ('picture','hud'):review.limits[start]=max(width(source),int(width(source)*1.15))
def map_events(data,review=None):
    r=Reader(data);r.expect(b'\0'*10+b'WOLFM\0')
    fmt=r.u();version=r.u();mode=r.one()
    if fmt==85 and (version,mode) in ((101,103),(103,105)):
        expected=r.u();size=r.u();require(size+33==len(data),'MAPA_TAMAÑO')
        data=unpack(r.take(size),expected);r=Reader(data)
    else:require(fmt in (0,85) and version==100 and mode in (101,102),'MAPA_VERSION')
    r.string();r.u()
    w,h,num=r.count(8192),r.count(8192),r.count(10000)
    layers=3
    if mode==105:
        layers=r.count(12);require(layers>0 and r.u()==layers,'CAPAS')
    if num==0 and r.b[r.p:]==b'\xa0':return collections.Counter(maps=1)
    if w*h and r.u()!=0xffffffff:r.take(w*h*layers*4-4)
    counts=collections.Counter(maps=1,map_events=num)
    for _ in range(num):
        r.expect(b'o9\x30\0\0')
        event_id=r.u();r.string();r.take(8);pages=r.count(500);r.expect(bytes(4))
        if isinstance(review,Slots):review.layout_group=event_id
        for _ in range(pages):
            r.expect(b'y');r.u();r.string();r.take(41+6)
            for _ in range(r.count(65536)):
                r.one();r.take(r.one()*4);r.expect(b'\x01\x00')
            commands(r,counts,'utf8' if fmt else 'cp932',mode==105,review)
            width=r.u();require(width in (3,4),'PAGINA');r.take(width);r.expect(b'z')
        r.expect(b'p')
    r.expect(b'f');require(r.p==len(data),'COLA')
    return counts

def unpack(block,expected):
    require(0<expected<=32<<20,'LIMITE')
    try:
        from lz4.block import decompress
        raw=decompress(block,uncompressed_size=expected)
    except Exception:raise ValueError('COMPRESION') from None
    require(len(raw)==expected,'TAMAÑO')
    return raw

def common_events(data,review=None):
    r=Reader(data)
    if data[:10]==b'\0W\0\0OLUFC\0' and data[10] in (147,204):
        r.take(11);expected=r.u();size=r.u();require(size+19==len(data),'TAMAÑO')
        r=Reader(unpack(r.take(size),expected))
        encoding='utf8'
    elif data[:10]==b'\0W\0\0OLUFC\0' and data[10:11] in (b'\x90',b'\x91',b'\xc9'):
        r.take(11);encoding='utf8'
    else:
        r.expect(b'\0W\0\0OL\0FC\0\x8f')
        encoding='cp932' 
    total=r.count(10000); counts=collections.Counter(events=total)
    for event in range(total):
        r.expect(b'\x8e')
        require(r.u()==event,'INDICE')
        r.take(11)
        r.string()
        if isinstance(review,Slots):review.event=event
        commands(r,counts,encoding,data[10] in (147,204),review)
        r.expect(b'\x01\0\0\0\0')
        r.string();r.expect(b'\x8f')
        r.strings();r.take(r.count(4096))
        for _ in range(r.count(4096)):r.strings()
        for _ in range(r.count(4096)):r.take(4*r.count(4096))
        r.take(4*r.count(4096));r.expect(b'\x90');r.u()
        for _ in range(100):r.string()
        r.expect(b'\x91');r.string()
        marker=r.one()
        if marker==146:
            r.string();r.u();r.expect(b'\x92')
        else:require(marker==145,'FIN_EVENTO')
    r.expect(bytes([{143:143,144:144,145:145,147:146,201:144,204:146}[data[10]]]));require(r.p==len(r.b),'COLA')
    return counts


# Preserve engine escape sequences, variables, format placeholders and line breaks.
ESCAPE=re.compile(r'\\(?:[A-Za-z]+[0-9]*(?:[+-](?=\[))?|[^\w\s])(?:\[(?:[^\[\]\r\n]|\[[^\[\]\r\n]{0,100}\]){0,100}\])?|%\d*\$?[dsif]|\{[A-Za-z_]\w{0,32}\}|<<[^>\r\n]+>>')
def visible_payload(text):
    """Require at least one printable visible character, excluding engine controls."""
    if not isinstance(text,str):return False
    return any(unicodedata.category(c)[0] in ('L','N','P','S') and not c.isspace() for c in ESCAPE.sub('',text))

def width(text):
    text=ESCAPE.sub('',text)
    return max((sum(2 if unicodedata.east_asian_width(c) in ('W','F') else 0 if unicodedata.combining(c) else 1 for c in line) for line in text.splitlines()),default=0)
def translation_role(role,text,detect_picture_dialogue=True):
    if role!='picture':return role
    # A picture can be an original text-rendered narration, not just a label.
    # Text-picture command 150 is already a verified presentation slot.
    # Long or multiline prose does not become a menu because a particular
    # per-title variable profile was not recognized.
    plain=ESCAPE.sub('',text)
    return 'dialogue' if (len(plain.splitlines())>1 or width(plain)>45 or
        (len(re.findall(r"[A-Za-zÀ-ÿ]+",plain))>=7 and re.search(r'[.!?…]$',plain.strip()))) else 'choice' 
def compatible(text):
    text=text.translate(str.maketrans({'—':'-','–':'-','‑':'-','−':'-','…':'...','“':'"','”':'"','„':'"','‘':"'",'’':"'",'ʼ':"'",'‹':"'",'›':"'",'«':'"','»':'"','¿':'','¡':'',' ':' ',' ':' ','：':':'}))
    return text.translate(str.maketrans('áéíóúüñÁÉÍÓÚÜÑ','aeiouunAEIOUUN'))
def display_encoding(text,codec,ascii_compat=False):
    """Only normalize visible typography. Reject unknown glyphs; never use '?'."""
    normalized=0;out=[]
    for i,part in enumerate(re.split('('+ESCAPE.pattern+')',text)):
        if i%2:out.append(part);continue
        current=compatible(part) if ascii_compat or codec=='cp932' else part
        if codec=='cp932':
            chars=[]
            for c in current:
                try:c.encode(codec);chars.append(c);continue
                except UnicodeEncodeError:pass
                # Safe transliteration for Latin diacritic variants only.
                base=''.join(q for q in unicodedata.normalize('NFKD',c) if not unicodedata.combining(q))
                if base and all(q.isascii() and q.isalpha() for q in base) and 'LATIN' in unicodedata.name(c,''):
                    chars.append(base)
                elif c in ('\u200b','\ufeff'):continue
                else:raise UnicodeEncodeError(codec,c,0,1,'unsupported display glyph')
            current=''.join(chars)
        if current!=part:normalized+=1
        out.append(current)
    result=''.join(out);result.encode(codec)
    return result,normalized

LANGUAGE_IDS=frozenset({'ENG','JPN','KOR','CHS','CHT','ZH-cn','ZH-tw','EN','JA','JP','CN','TW'})

class Slots(list):
    def __init__(self,character_message=False,center_choices=False,variable_dialogue=False):
        super().__init__();self.limits={};self.character_message=character_message;self.center_choices=center_choices;self.variable_dialogue=variable_dialogue;self.layout={};self.priority=set();self.calls={};self.events={};self.native_dialogue={};self.picture_geometry={};self.audit_fields={};self.audit_limited=False;self.field_inventory={};self.field_count=0;self.inventory_limited=False;self.csv_io_refs=set();self.csv_input_refs={};self.csv_input_count=0;self.csv_input_limited=False
def dialogue_geometry(slots):
    # Inference from original, plain direct message commands in the same
    # event. A custom renderer or control sequence is not assumed to wrap.
    from wolf_bank import speaker
    samples=collections.defaultdict(list)
    for start,_,role,src in slots:
        if start not in slots.native_dialogue or ESCAPE.search(src):continue
        clean=src[len(speaker(src)):]
        rows=src.splitlines()
        if width(clean)>=12 and 1<=len(rows)<=4:
            samples[slots.native_dialogue[start]].append((width(clean),len(rows)))
    geometry={}
    for group,rows in samples.items():
        if len(rows)<6 or max(r for _,r in rows)<2:continue
        widths=sorted(w for w,_ in rows);cols=widths[int((len(widths)-1)*.95)]
        if cols<24:continue
        geometry[group]=(min(56,cols),max(r for _,r in rows))
    return geometry

def picture_capacity(slots):
    # Compare messages displayed using the exact same drawing arguments,
    # inside the same event. Never borrow capacities across UI elements.
    groups=collections.defaultdict(list)
    for start,_,role,src in slots:
        group=slots.picture_geometry.get(start)
        if not group or ESCAPE.search(src) or role!='picture':continue
        if width(src)<18 or len(src.splitlines())>4:continue
        groups[group].append(width(src))
    return {key:min(72,sorted(values)[int((len(values)-1)*.9)]) for key,values in groups.items()
            if len(values)>=8 and max(values)>=32 and max(values)-min(values)>=12}

def wrap_dialogue(src,dst,columns,rows):
    """Return a complete reflow or None; no truncation/new commands/pages."""
    from wolf_bank import speaker
    if width(dst)<=columns and len(dst.splitlines())<=rows:return dst
    if ESCAPE.search(src) or ESCAPE.search(dst):return None
    source_actor=speaker(src);actor=speaker(dst)
    if bool(source_actor)!=bool(actor):return None
    newline='\r\n' if '\r\n' in dst else '\r' if '\r' in dst and '\n' not in dst else '\n'
    body=dst[len(actor):]
    paragraphs=re.split(r'((?:\r\n|\r|\n)[ \t]*(?:\r\n|\r|\n)(?:(?:[ \t]*)(?:\r\n|\r|\n))*)',body)
    result=[]
    for i,part in enumerate(paragraphs):
        if i%2:result.append(part);continue
        words=part.split();lines=[];line=''
        for word in words:
            if width(word)>columns:return None
            candidate=(line+' '+word).strip()
            if line and width(candidate)>columns:lines.append(line);line=word
            else:line=candidate
        if line:lines.append(line)
        result.append(newline.join(lines))
    value=actor+''.join(result)
    if width(value)>columns or len(value.splitlines())>rows or re.findall(r'\S+',value)!=re.findall(r'\S+',dst):return None
    return value

def read_project(data,codec):
    r=Reader(data);types=[]
    for _ in range(r.count(1000)):
        name=r.string().decode(codec);fields=[r.string().decode(codec) for _ in range(r.count(500))]
        for _ in range(r.count(100000)):r.string()
        r.string();r.take(r.count(500));r.take(r.count(500)*5)
        for _ in range(r.count(500)):
            for _ in range(r.count(10000)):r.string()
        for _ in range(r.count(500)):r.take(r.count(10000)*4)
        r.take(r.count(500)*4);types.append((name,fields))
    require(r.p==len(data),'PROJECT_COLA');return types
def database_role(table,field,row=None):
    field=unicodedata.normalize('NFKC',field).strip()
    # Explicit display-message column in event-info databases, including
    # modern WolfTL exports. Do not infer a role from arbitrary value prose.
    table_norm=unicodedata.normalize('NFKC',table).strip()
    if field=='表示メッセージ' and re.fullmatch(r'[\w・]{0,40}Ev基本情報',table_norm,re.I):return 'dialogue'
    if re.fullmatch(r'特殊処理設定(?:\([^()]{1,16}\))?',table_norm) and re.fullmatch(r'選択肢[1-9][0-9]?',field):return 'choice'
    # Typed localization columns: English slot 2 is verified by the
    # project's schema, not inferred from arbitrary strings or file paths.
    # Explicit English columns of the multilingual catalog. Never localize
    # character names, spell/layout tokens, IDs, notes or other languages.
    if field=='英語':
        m=re.fullmatch(r'【Txt(\d{2})】(.+)',table)
        if m:
            allowed={'01':'地名','03':'アイテム名','04':'ワナ名','05':'単語','06':'メニュー名','07':'アイテム仮名','08':'リザルト','09':'ワナ説明','10':'アイテム説明','11':'使用関連','12':'システム文','13':'イベント会話','15':'武器タグ','16':'防具タグ'}
            if allowed.get(m[1])==m[2]:return 'dialogue' if m[1] in ('09','10','11','12','13') else 'choice'
    if unicodedata.normalize('NFKC',table)=='メイン' and re.fullmatch(r'選択肢文字[1-4]',field):return 'choice'
    if table=='ゲーム内テキスト':
        if field=='Language2':return None if row==1 else 'choice' # immutable language-directory ID
        if re.fullmatch(r'説明[12]_Language2',field):return 'dialogue'
    if table=='料理・特性テキスト':
        if field=='商品名 言語2':return 'choice'
        if field=='説明文 言語2':return 'dialogue'
    if table=='名称テキスト' and field=='説明文 言語2':return 'dialogue'
    if table=='客層' and field=='表示名-言語2':return 'choice'
    if table=='店舗設備':
        if field=='設備名称-英':return 'choice'
        if field=='説明文-英':return 'dialogue'
    if table=='用語設定' and field.startswith(('[メニュー]','[ステータス]')):return 'choice'
    if table=='システム設定' and re.fullmatch(r'■特殊メニュー[A-Z]名称',field):return 'choice'
    if table=='曜日、時間帯' and re.fullmatch(r'曜日、時間帯[0-6]',field):return 'choice'
    if table=='主人公状態変化・ヒロイン気持ち' and re.fullmatch(r'段階[0-9]+',field):return 'choice'
    if table=='戦闘コマンド' and field=='コマンド名':return 'choice'
    if (table,field) in {('★カタログ一覧','カタログ名'),('★自室のメニュー','メニュー名'),('★曜日一覧','英語')}:return 'choice'
    if (table,field) in {('技能','技能の名前'),('アイテム','アイテム名'),('武器','武器の名前'),('防具','防具の名前'),('状態設定','表示名')}:
        return 'choice'
    # Explicit typed message catalogs: only known presentation column names
    # in named dialogue/message tables. Never localize row IDs or script fields.
    norm=unicodedata.normalize('NFKC',table).strip().casefold()
    display_table=norm in ('dialogues','dialogue','messages','message','npc dialogues','npc dialogue','event dialogue','event dialogues','event messages','会話','台詞','セリフ','イベント会話','会話テキスト','メッセージ')
    if display_table and field.casefold() in ('text','message','dialogue','line','english','english text','英語','本文','文章','会話文','台詞','セリフ','メッセージ'):return 'dialogue'
    if field in ('説明','アイテム説明','スキル説明','解説','Description','Help Text'):return 'dialogue' 
    if table in ('技能','アイテム','武器','防具','戦闘コマンド') and re.fullmatch(r'(?:説明文|武器の説明|防具の説明|コマンドの説明文)(?:\[2行まで可\])?',field):
        return 'dialogue'
    return None
class _BoundDatabaseSchema:
    """Internal schema from a fully matched open native database and its export."""
    def __init__(self,tables):
        self.tables=tuple((name,tuple(fields)) for name,fields in tables)

def is_open_database(data):
    return (len(data)>=11 and data[:6]==b'\0W\0\0OL' and data[6] in (0,85)
            and data[7:10]==b'FM\0' and data[10] in (193,194,196))

def database_payload(data,strict=True):
    # Retain the pre-existing parser contract for an ordinary native project;
    # the export fallback additionally requires a known encoding marker.
    require(len(data)>=11 and data[:6]==b'\0W\0\0OL' and
            data[7:10]==b'FM\0' and data[10] in (193,194,196)
            and (not strict or is_open_database(data)),'DB_VERSION')
    codec='utf8' if data[6]==85 else 'cp932'
    fmt=data[10]
    compressed=fmt==196
    if compressed:
        require(len(data)>=19 and int.from_bytes(data[15:19],'little')+19==len(data),'DB_TAMAÑO')
        body=unpack(data[19:],int.from_bytes(data[11:15],'little'))
    else:body=data[11:]
    return codec,fmt,data[:11],compressed,body

def database(body,project,codec,fmt,review,evidence=None):
    r=Reader(body)
    schema=project.tables if isinstance(project,_BoundDatabaseSchema) else read_project(project,codec)
    n=r.count(2000)
    require(n==len(schema),'DB_SCHEMA');counts=collections.Counter(database=1,tables=n)
    if evidence is not None:require(len(evidence)==n,'DB_EXPORT_TABLAS')
    for table_idx,(table,fields) in enumerate(schema):
        require(r.u()==0xfffffffe,'DB_TIPO');id_mode=r.u()
        fields_count=r.count(512)
        # WOLF 3.x data ID method 120000 stores a metadata string before
        # field indices. The string stays byte-identical; EOF is validated.
        if fmt==196 and id_mode==120000:r.string().decode(codec)
        ids=[r.u() for _ in range(fields_count)]
        require(len(ids)==len(fields) or (not ids and tuple(fields)==('',)),'DB_CAMPOS')
        ss=[i for i,v in enumerate(ids) if v//1000==2];ii=[i for i,v in enumerate(ids) if v//1000==1]
        require(len(ss)+len(ii)==len(ids) and all([ids[i]%1000 for i in slots]==list(range(len(slots))) for slots in (ss,ii)),'DB_INDICES')
        rows=r.count(200000)
        duplicate_fields={v for v,n in collections.Counter(fields).items() if n>1} if isinstance(project,_BoundDatabaseSchema) else set()
        if evidence is not None:
            exported=evidence[table_idx]
            require(len(exported)==rows,'DB_EXPORT_FILAS')
        for row in range(rows):
            if evidence is None:r.take(len(ii)*4)
            else:
                record=exported[row]
                require(isinstance(record,dict) and isinstance(record.get('data'),list),'DB_EXPORT_FILA')
                cells=record['data']
                require(len(cells)==len(ids),'DB_EXPORT_CAMPOS')
                for i,cell in enumerate(cells):
                    require(isinstance(cell,dict) and cell.get('name')==fields[i] and 'value' in cell,'DB_EXPORT_CELDA')
                for i in ii:
                    value=cells[i]['value'];native=r.u()
                    require(type(value) is int and -(1<<31)<=value<1<<32 and native==(value&0xffffffff),'DB_EXPORT_NUMERO')
            for i in ss:
                start=r.p;raw=r.string();source=raw.decode(codec)
                if evidence is not None:
                    value=cells[i]['value']
                    require(isinstance(value,str) and source==value,'DB_EXPORT_TEXTO')
                if review is None:continue
                field=fields[i]
                role=database_role(table,field,row)
                # Export-only labels must be explicitly scoped to their table.
                # Generic description fields and duplicate names are not safe
                # evidence of a presentation role without the original project.
                if isinstance(project,_BoundDatabaseSchema) and (
                        unicodedata.normalize('NFKC',field).strip() in
                        ('説明','アイテム説明','スキル説明','解説','Description','Help Text')
                        or field in duplicate_fields):
                    role=None
                inventory_field(review,start,raw,codec)
                if role:
                    counts[role]+=1;review.append((start,r.p,role,source))
                    if table=='【Txt13】イベント会話' and 90<=row<=150 and fields[i]=='英語':review.priority.add(start)
                else:audit_field(review,start,('database',table_idx,i,0),raw,codec)
    r.expect(bytes([fmt]));require(r.p==len(body),'DB_COLA');return counts

def bind_open_database(data,export,ascii_compat=False):
    """Recover presentation column names only, never recreate a database.

    The original native container must be readable. Every field index,
    row count, numeric operand and string value has to agree with the export
    before accepting a schema. The normal native writer preserves the original
    layout/IDs and verifies readback. No protected/unknown format is accepted.
    """
    codec,fmt,_,_,body=database_payload(data)
    require(isinstance(export,dict) and isinstance(export.get('types'),list),'DB_EXPORT_ESQUEMA')
    types=export['types']
    require(len(types)<=2000,'DB_EXPORT_LIMITE')
    schema=[];evidence=[];cells_total=0
    def valid_name(value):return isinstance(value,str) and len(value)<=4096 and '\0' not in value
    for table in types:
        require(isinstance(table,dict) and valid_name(table.get('name')) and
                isinstance(table.get('fields'),list) and isinstance(table.get('data'),list),'DB_EXPORT_TABLA')
        fields=table['fields'];rows=table['data']
        require(len(fields)<=512 and len(rows)<=200000,'DB_EXPORT_LIMITE')
        require(all(isinstance(f,dict) and valid_name(f.get('name')) for f in fields),'DB_EXPORT_ESQUEMA')
        # Bound both CPU use and allocations even for a compact/malformed JSON.
        cells_total+=max(1,len(fields))*len(rows)
        require(cells_total<=250000,'DB_EXPORT_LIMITE')
        schema.append((table['name'],[f['name'] for f in fields]));evidence.append(rows)
    proof=_BoundDatabaseSchema(schema)
    database(body,proof,codec,fmt,None,evidence)
    return Resource(data,proof,ascii_compat)

class Resource:
    """Offsets accepted only after full schema/EOF validation."""
    def __init__(self,data,project=None,ascii_compat=False,character_message=False,center_choices=False,variable_dialogue=False,scene_profile=None):
        self.source=data;self.project=project;self.ascii_compat=ascii_compat;self.character_message=character_message
        self.export_schema_bound=isinstance(project,_BoundDatabaseSchema)
        self.center_choices=center_choices;self.variable_dialogue=variable_dialogue;self.slots=Slots(character_message,center_choices,variable_dialogue);self.slots.opening_events=(73,72) if __import__('hashlib').sha256(data).hexdigest()=='57dabd0b7e09faa663510cf4f30e55e606f4f6da2f537a0710faacc241f3d54d' else ();self.fit_skipped=0;self.misses=collections.Counter();self.layout_applied=0
        # Match the fully inspected common-event resource, not executable hashes
        # shared by different games. Reopen carries this validated contract.
        self.scene_profile=(__import__('hashlib').sha256(data).hexdigest()=='99060048cb2f724fb708e88aa4b0bbb3440176c9352d87fe2e19f65cb602b8ec') if scene_profile is None else scene_profile
        self.slots.scene_profile=self.scene_profile

        common=data[:6]==b'\0W\0\0OL'
        db=common and data[7:10]==b'FM\0'
        if db:
            require(project is not None,'DB_VERSION')
            self.codec,fmt,self.prefix,self.compressed,self.body=database_payload(data,strict=self.export_schema_bound)
            self.counts=database(self.body,project,self.codec,fmt,self.slots)
        else:
            self.counts=(common_events if common else map_events)(data,self.slots)
            self.codec='utf-8' if data[6 if common else 16]==85 else 'cp932'
            n=(11 if data[10] in (147,204) else 0) if common else (25 if data[24] in (103,105) else 0)
            self.prefix=data[:n];self.compressed=bool(n)
            self.body=unpack(data[n+8:],int.from_bytes(data[n:n+4],'little')) if n else data
        if self.center_choices:require(len(self.slots.layout)==1,'LAYOUT_CONTRATO')
        self.dialogue_geometry=dialogue_geometry(self.slots)
        self.picture_capacity=picture_capacity(self.slots)
        self.picture_rows=collections.defaultdict(int)
        for a,_,role,src in self.slots:
            group=self.slots.picture_geometry.get(a)
            if role=='picture' and group in self.picture_capacity and not ESCAPE.search(src) and 1<=len(src.splitlines())<=4:
                self.picture_rows[group]=max(self.picture_rows[group],len(src.splitlines()))
        chosen={a for a,_,_,_ in self.slots}
        tracked=self.slots.field_inventory
        self.field_inventory=collections.Counter(parsed_string_fields=self.slots.field_count,
            verified_fields=0,unclassified_probable=0,unclassified_other=0,
            unclassified_empty=0,unclassified_decode_error=0,unclassified_untracked=self.slots.field_count-len(tracked))
        for offset,kind in tracked.items():
            self.field_inventory['verified_fields' if offset in chosen else 'unclassified_'+kind]+=1
        self.inventory_limited=self.slots.inventory_limited
        tracked.clear()
        self.audit=collections.Counter(':'.join(map(str,k)) for a,k in self.slots.audit_fields.items() if a not in chosen)
        self.references=collections.Counter()
        for _,_,role,value in self.slots:
            if role in ('dialogue','choice','picture'):
                for control in ESCAPE.findall(value):
                    m=re.match(r'\\(udb|cdb|sdb|cself|self|s)\[',control)
                    if m:self.references[m[1]]+=1
    def reopen(self,data):return Resource(data,self.project,self.ascii_compat,self.character_message,self.center_choices,self.variable_dialogue,self.scene_profile)
    def normalized_body(self):
        if not self.slots.layout:return self.body
        body=bytearray(self.body)
        for start,value in self.slots.layout.items():body[start:start+len(value)]=value
        return bytes(body)
    def same_structure(self,other):
        if self.prefix!=other.prefix or self.counts!=other.counts or len(self.slots)!=len(other.slots):return False
        a=b=0;left=self.normalized_body();right=other.normalized_body()
        if len(self.slots.layout)!=len(other.slots.layout):return False
        for (p,q,role,_),(i,j,kind,_) in zip(self.slots,other.slots):
            if left[a:p]!=right[b:i] or role!=kind:return False
            a,b=q,j
        return left[a:]==right[b:]
    def build(self,lookup):
        chunks=[];pos=0;changes=[];choices=0;self.fit_skipped=0;self.misses.clear();self.wrapped=0;self.fit_alternatives=0;self.picture_fit_recovered=0;self.encoding_normalized=0
        body=self.normalized_body();self.layout_applied=sum(self.body[p:p+len(v)]!=v for p,v in self.slots.layout.items())
        for start,end,role,src in self.slots:
            if src.strip() in LANGUAGE_IDS:continue
            if role=='hud':
                terms={'Condition:':'Estado:','Affection:':'Afecto:','Interest:':'Interés:'}
                dst=''.join(part if i%2 else re.sub(r'Condition:|Affection:|Interest:',lambda m:terms[m[0]],part) for i,part in enumerate(re.split('('+ESCAPE.pattern+')',src)))
            else:dst=lookup(translation_role(role,src),src)
            if not dst or src==dst:
                if ESCAPE.sub('',src).strip():self.misses[role]+=1
                continue
            try:dst,normal=display_encoding(dst,self.codec,self.ascii_compat)
            except UnicodeEncodeError:self.misses['encoding']+=1;continue
            self.encoding_normalized+=normal
            if ESCAPE.findall(src)!=ESCAPE.findall(dst):self.misses['control']+=1;continue
            if visible_payload(src) and not visible_payload(dst):
                self.misses['invisible_result']+=1;continue
            if any(unicodedata.category(c)=='Cc' and c not in '\n\r\t' for c in ESCAPE.sub('',dst)):
                self.misses['invalid_display_control']+=1;continue
            geometry=self.dialogue_geometry.get(self.slots.native_dialogue.get(start)) if start in self.slots.native_dialogue else None
            if geometry and not ESCAPE.search(src):
                # Preserve originally wider/taller layouts; apply only to
                # translated text, never to untouched source or other fields.
                columns=max(geometry[0],width(src));rows=max(geometry[1],len(src.splitlines()))
                if width(dst)>columns or len(dst.splitlines())>rows:
                    adjusted=wrap_dialogue(src,dst,columns,rows)
                    if adjusted is None:self.misses['dialogue_fit']+=1;self.fit_skipped+=1;continue
                    if adjusted!=dst:self.wrapped+=1;dst=adjusted
            limit=self.slots.limits.get(start)
            # Expand only to a width proven by another message using the
            # exact same draw command and event; no changes to coordinates.
            if role=='picture' and limit is not None and not ESCAPE.search(src) and (width(src)>=28 or len(src.splitlines())>1):
                group=self.slots.picture_geometry.get(start)
                observed=self.picture_capacity.get(group,0)
                if limit<width(dst)<=observed and len(dst.splitlines())<=len(src.splitlines()):
                    self.picture_fit_recovered+=1;limit=observed
                elif observed and translation_role(role,src)=='dialogue' and self.picture_rows.get(group,0)>1 and not ESCAPE.search(dst):
                    cols=max(width(src),observed);rows=max(len(src.splitlines()),self.picture_rows[group])
                    if width(dst)>cols or len(dst.splitlines())>rows:
                        adjusted=wrap_dialogue(src,dst,cols,rows)
                        if adjusted is not None and adjusted!=dst:
                            dst=adjusted;limit=cols;self.wrapped+=1;self.picture_fit_recovered+=1
            if limit is not None and width(dst)>limit:
                short={'save':'Gdar.','load':'Carg.','item':'Obj.','equip':'Eq.','system':'Sist.','continue':'Seguir','new game':'Nuevo','game end':'Salir','change settings':'Ajustes','title screen':'Título','confirm':'OK','delete':'Borrar','keyboard input':'Teclado','back':'Atrás','option':'Opc.','options':'Opc.','next':'Sig.','escape success chance':'Prob. de huida','use the arrow keys to navigate':'Flechas para navegar','press the cancel key to close':'Cancelar para cerrar'}
                key=ESCAPE.sub('',src).strip().casefold();fit=short.get(key)
                if fit:
                    # Only simple single token label with optional outer presentation codes.
                    visible=ESCAPE.sub('',src)
                    if visible in src and src.count(visible)==1:
                        dst=src.replace(visible,fit,1)
                        if self.ascii_compat or self.codec=='cp932':dst=compatible(dst)
                if width(dst)>limit:
                    alternative=getattr(lookup,'fit_alternative',None)
                    if alternative:
                        fitted=alternative(translation_role(role,src),src,dst,limit,self.ascii_compat or self.codec=='cp932')
                        if fitted:dst=fitted;self.fit_alternatives+=1
                if width(dst)>limit or ESCAPE.findall(src)!=ESCAPE.findall(dst):
                    self.fit_skipped+=1;self.misses['fit']+=1;continue
            try:raw=dst.encode(self.codec)
            except UnicodeEncodeError:self.misses['encoding']+=1;continue
            if not raw or b'\0' in raw or len(raw)>4095 or raw==self.body[start+4:end-1]:continue
            if raw.decode(self.codec).encode(self.codec)!=raw:continue
            changes.append((start,end,role,raw.decode(self.codec)))
            chunks.extend((body[pos:start],struct.pack('<I',len(raw)+1),raw,b'\0'))
            pos=end;choices+=int(role=='choice')
        if not changes and not self.layout_applied:return self.source,0,0
        chunks.append(body[pos:]);payload=b''.join(chunks)
        if self.compressed:
            from lz4.block import compress
            block=compress(payload,store_size=False)
            out=self.prefix+struct.pack('<II',len(payload),len(block))+block
        else:out=self.prefix+payload
        verified=self.reopen(out)
        require(self.same_structure(verified) and verified.normalized_body()==verified.body,'RELECTURA')
        changed={p:v for p,e,k,v in changes}
        for (p,q,role,source),(_,_,_,value) in zip(self.slots,verified.slots):
            require(value==changed.get(p,source),'LITERAL')
        return out,len(changes),choices


def opening_priority(docs):
    """Prioritize direct startup maps and only their explicit common-event calls."""
    title=re.compile(r'(?i)(?:title(?:map)?|start(?:map)?|opening|prologue|intro|op)(?:[_ -]?\d+)?')
    calls=set();marked=0;common=None
    for path,doc in docs.items():
        if not isinstance(doc,Resource):continue
        if path.name.casefold()=='commonevent.dat':common=doc;continue
        if path.suffix.lower()=='.mps' and title.fullmatch(path.stem):
            doc.opening_rank=0
            selected=[p for p,e,role,t in doc.slots if role in ('dialogue','choice')][:128]
            doc.slots.priority.update(selected);marked+=int(bool(selected))
            calls.update(doc.slots.calls.get(-1,set()))
    if common and calls:
        # Bounded direct call graph. No inference of branches or variables.
        first=set(calls)
        for event in sorted(first)[:32]:calls.update(common.slots.calls.get(event,set()))
        candidates=[(p,common.slots.events.get(p)) for p,e,role,t in common.slots if role=='dialogue' and common.slots.events.get(p) in calls]
        counts=collections.Counter()
        for p,event in candidates:
            if len(common.slots.priority)>=1200:break
            if counts[event]<96:common.slots.priority.add(p);counts[event]+=1
        marked+=int(bool(counts))
    if not marked and not any(getattr(d.slots,'priority',()) or getattr(d,'opening_priority',()) for d in docs.values()):
        # Some title screens have no literal dialog. Sample the first pages of
        # short map scripts, rather than letting a huge common-event DB starve
        # these first scenes. No assumption that these maps are really loaded first.
        maps=sorted(((p,d) for p,d in docs.items() if isinstance(d,Resource) and p.suffix.lower()=='.mps' and d.slots),key=lambda x:(len(x[1].slots),x[0].name))
        for path,doc in maps[:8]:
            selected=[p for p,e,role,t in doc.slots if role in ('dialogue','choice')][:32]
            if selected:doc.slots.priority.update(selected);doc.opening_rank=0;marked+=1
    return marked
