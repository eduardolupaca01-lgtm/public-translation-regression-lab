"""Índice de consulta local. Nunca se recompilan mapas, tablas ni órdenes."""
from collections import defaultdict
from pathlib import Path
import difflib,re,struct,stat,unicodedata
COMMAND=re.compile(rb'(?:\x01\x65\0\0\0[\x00-\x40]\x01|\x02\x66\0\0\0....[\x00-\x40][\x01-\x14])',re.S)
def normal(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if c.isalnum())
def valid(s):
    if not 2<=len(s)<=420 or not re.search(r'[a-zA-Zぁ-ヿ一-鿿]',s):return False
    if re.search(r'[\\/\[\]{}$%<>_@#=|;^\x60\x00-\x1f]|(?:\b\w+)\.\w{2,5}\b|[A-Za-z0-9_]\(|\b(?:function|eval|return|javascript|var|let|const|if|switch)\s*[(=:]|\b(?:https?|data|file):',s,re.I):return False
    return not re.search(r'\b(?:function|var|const|let|return|import|class)\s+\w+',s)
def decode_map(b,limit=24<<20):
    # Variante 101 / 103. Bloque LZ4 de tamaño explícito, sin archivos temporales.
    if not b.startswith(b'\0'*10+b'WOLFM\0') or b[20:25]!=b'e\0\0\0g':return b
    if len(b)<34:raise ValueError('MAP_HEADER')
    size,count=struct.unpack_from('<II',b,25)
    if not 0<size<=limit or count!=len(b)-33:raise ValueError('MAP_SIZE')
    p=33;out=bytearray()
    def length(n):
        nonlocal p
        if n==15:
            while True:
                if p>=len(b):raise ValueError('MAP_LENGTH')
                ext=b[p];p+=1;n+=ext
                if ext!=255:break
        return n
    while p<len(b):
        tag=b[p];p+=1;literal=length(tag>>4)
        if p+literal>len(b) or len(out)+literal>size:raise ValueError('MAP_LITERAL')
        out+=b[p:p+literal];p+=literal
        if p==len(b):break
        if p+2>len(b):raise ValueError('MAP_DISTANCE')
        back=b[p]+(b[p+1]<<8);p+=2
        repeat=length(tag&15)+4
        if not 0<back<=len(out) or len(out)+repeat>size:raise ValueError('MAP_RANGE')
        pos=len(out)-back
        chunk=out[pos:pos+min(back,repeat)]
        out+=(chunk*((repeat+len(chunk)-1)//len(chunk)))[:repeat]
    if len(out)!=size:raise ValueError('MAP_TRUNCATED')
    return b[:25]+bytes(out)
def read_commands(b):
    if b.startswith(b'\0W\0\0OL') and b[7:10]==b'FC\0':abi=b[6]
    elif b.startswith(b'\0'*10+b'WOLFM\0'):abi=b[16] if len(b)>16 else -1
    else:return
    if abi not in (0,85):return
    codec='utf-8' if abi else 'cp932'
    end=0
    for m in COMMAND.finditer(b):
        if m.start()<end:continue
        p=m.end()
        kind='dialogue' if b[m.start()]==1 else 'choice'
        items=[]
        try:
            for _ in range(b[p-1]):
                size=struct.unpack_from('<I',b,p)[0];p+=4
                if not 1<=size<=4096 or p+size>=len(b) or b[p+size-1]!=0:break
                raw=b[p:p+size-1];p+=size
                if b'\0' in raw:break
                items.append(raw.decode(codec))
            else:
                if b[p]!=0:continue
                end=p+1
                for text in items:yield kind,text
        except (struct.error,UnicodeDecodeError):continue
SPEAKER=re.compile(r"^\[([a-zA-ZÀ-ÿぁ-ヿ一-鿿][a-zA-ZÀ-ÿぁ-ヿ一-鿿・ .'’-]{0,27})\][ \t]*\r?\n")
STYLE=re.compile(r"\\(?:[iIcCfF]\[[0-9]{1,5}\]|[><])")
def separate(text):
    # En la copia de consulta únicamente. Las variables conservan su forma y el filtro las excluye.
    speaker=SPEAKER.match(text)
    if speaker:text=text[speaker.end():]
    text=re.sub(r'^(?:@[0-9]+\r?\n|\\E(?!\[))+','',text)
    value=STYLE.sub('',text)
    value=' '.join(value.split())
    return (speaker[1] if speaker else ''),value
def printable(text):return separate(text)[1]
def safe(f):
    s=f.lstat()
    return not (f.is_symlink() or getattr(s,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
class Catalog:
    def __init__(self):
        self.by_key={};self.prefix=defaultdict(list);self.names=set();self.total=0
        self.stats=dict(messages=0,choices=0,filtered=0,files=0,skipped=0,indexed=0,compressed_maps=0,speakers=0,formatted=0,variables=0,choice_index=0)
    def insert(self,kind,text):
        self.stats['messages' if kind=='dialogue' else 'choices']+=1
        speaker,value=separate(text)
        if speaker:
            self.names.add(normal(speaker));self.stats['speakers']=len(self.names)
        if speaker or STYLE.search(text):self.stats['formatted']+=1
        if '\\' in value:self.stats['variables']+=1
        k=normal(value)
        if not valid(value) or len(k)<2 or len(self.by_key)>=85000:
            self.stats['filtered']+=1;return
        if k in self.by_key:
            if kind=='choice' and self.by_key[k][0]!='choice':
                self.by_key[k]=(kind,value);self.stats['choice_index']+=1
            return
        self.by_key[k]=(kind,value)
        if kind=='choice':self.stats['choice_index']+=1
        if len(k)>=18 and len(self.prefix[k[:5]])<80:self.prefix[k[:5]].append(k)
        self.stats['indexed']=len(self.by_key)
    def add(self,b):
        try:raw=decode_map(b,min(24<<20,(128<<20)-self.total))
        except ValueError:self.stats['skipped']+=1;return
        if len(raw)+self.total>128<<20:self.stats['skipped']+=1;return
        self.total+=len(raw)
        if raw is not b:self.stats['compressed_maps']+=1
        self.stats['files']+=1
        for kind,text in read_commands(raw):self.insert(kind,text)
    def load(self,root):
        data=Path(root)/'Data'
        if not data.is_dir() or not safe(data):return
        paths=[data/'BasicData'/'CommonEvent.dat']
        folder=data/'MapData'
        if folder.is_dir() and safe(folder):paths+=sorted(f for f in folder.iterdir() if f.suffix.lower()=='.mps')[:2000]
        total=0
        for f in paths:
            try:
                if not f.is_file() or not safe(f.parent) or not safe(f):continue
                n=f.stat().st_size
                if n>24<<20 or total+n>128<<20:self.stats['skipped']+=1;continue
                with f.open('rb') as src:b=src.read(n)
                total+=n;self.add(b)
            except OSError:self.stats['skipped']+=1
    def lookup(self,text):
        k=normal(text)
        if k in self.by_key:return self.by_key[k]
        if len(k)<18:return None
        candidates=[]
        for other in self.prefix.get(k[:5],()):
            if abs(len(k)-len(other))>max(2,len(k)//12):continue
            if re.findall(r'\d+',k)!=re.findall(r'\d+',other):continue
            if difflib.SequenceMatcher(None,k,other,autojunk=False).ratio()>=.955:candidates.append(other)
        if len(candidates)==1:return self.by_key[candidates[0]]
