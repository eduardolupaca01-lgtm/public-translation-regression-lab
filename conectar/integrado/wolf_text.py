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
def printable(text):
    # Solo se recortan marcas conocidas al principio de la copia en RAM.
    text=re.sub(r'^(?:@[0-9]+\r?\n|\\E(?!\[)|\\[cC]\[\d{1,3}\])+','',text)
    return ' '.join(text.split())
def safe(f):
    s=f.lstat()
    return not (f.is_symlink() or getattr(s,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
class Catalog:
    def __init__(self):
        self.by_key={};self.prefix=defaultdict(list)
        self.stats=dict(messages=0,choices=0,filtered=0,files=0,skipped=0,indexed=0)
    def add(self,b):
        self.stats['files']+=1
        for kind,text in read_commands(b):
            self.stats['messages' if kind=='dialogue' else 'choices']+=1
            value=printable(text);k=normal(value)
            if not valid(value) or len(k)<2 or len(self.by_key)>=85000:
                self.stats['filtered']+=1;continue
            if k in self.by_key:continue
            self.by_key[k]=(kind,value)
            if len(k)>=18 and len(self.prefix[k[:5]])<80:self.prefix[k[:5]].append(k)
        self.stats['indexed']=len(self.by_key)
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
