"""Read the observed ANIM 8-byte-header, label/indexed string table variants.
Never change opcodes, labels, voice names, asset paths or unclassified operands.
The two validated layouts differ in the dialogue opcode. A literal string operand
is accepted only where the observed 0x48 pattern and human text agree.
"""
from dataclasses import dataclass
import struct,re,unicodedata,collections
from anim_codec import decrypt,encrypt,stored_key

MAX_ENC=32<<20
PROFILES={0xD5:'anim-sce-d5',0xDF:'anim-sce-df'}
U32=struct.Struct('<I')
MENU={'start':'Iniciar','new game':'Nueva partida','load game':'Cargar partida','continue':'Continuar','save':'Guardar','load':'Cargar','quick save':'Guardado rapido','quick load':'Carga rapida','title':'Titulo','title screen':'Pantalla de titulo','back':'Atras','return':'Volver','exit':'Salir','quit':'Salir','config':'Configuracion','configuration':'Configuracion','settings':'Configuracion','options':'Opciones','skip':'Saltar','auto':'Automatico','auto mode':'Modo automatico','backlog':'Historial','history':'Historial','gallery':'Galeria','volume':'Volumen','voice':'Voz','music':'Musica','sound':'Sonido','yes':'Si','no':'No','ok':'Aceptar','cancel':'Cancelar','confirm':'Confirmar','close':'Cerrar','select':'Elegir','next':'Siguiente','previous':'Anterior','screen':'Pantalla','fullscreen':'Pantalla completa','full screen':'Pantalla completa','window':'Ventana','windowed':'Ventana','help':'Ayuda'}
PATH=re.compile(r'(?i)(?:\.[a-z0-9]{2,5}$|[/\\]|^[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+$|^[0-9]+[-_][0-9]+$|^#[A-Za-z0-9])')
JP=re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')
WORD=re.compile(r'[A-Za-z]{2,}')
CTRL=re.compile(r'(%(?:[0-9]+\$)?[sdif]|\{[^{}]+\}|<[^<>]+>|\\[A-Za-z]+|\[[^\[\]]+\])')
def plain_ascii(t):
    t=t.translate(str.maketrans({'¿':'','¡':'','…':'...','“':'"','”':'"','’':"'",'‘':"'",'—':'-','–':'-','　':' '}))
    return ''.join(c for c in unicodedata.normalize('NFKD',t) if not unicodedata.combining(c) and ord(c)<128)
def human(t,choice=False):
    q=t.strip()
    if not (1<=len(q)<=2000) or any(ord(c)<32 for c in q) or PATH.search(q):return False
    if q.casefold() in MENU:return True
    if JP.search(q):return choice or len(q)>=2
    if choice:return bool(WORD.search(q) and (' ' in q or q.endswith(('!','?','.'))))
    return bool(WORD.search(q) and (' ' in q or q.endswith(('!','?','.')) or len(q)>=4))
@dataclass(frozen=True)
class Entry:
    index:int
    text:str
    kind:str
    offset:int
class Scenario:
    def __init__(self,blob):
        if not 29<=len(blob)<=MAX_ENC:raise ValueError('ANIM_SIZE')
        self.blob=blob;self.raw=decrypt(blob);self.key=stored_key(blob)
        self.a,self.z=struct.unpack_from('<II',self.raw)
        if not 8<self.a<self.z<len(self.raw):raise ValueError('ANIM_OFFSETS')
        p=self.a;self.labels=0
        while p<self.z-1:
            n=self.raw.find(b'\0',p,self.z)
            if n<=p or n+5>self.z or U32.unpack_from(self.raw,n+1)[0]>=self.a:raise ValueError('ANIM_LABEL')
            p=n+5;self.labels+=1
        if p!=self.z-1 or self.raw[p]!=0 or self.labels<1:raise ValueError('ANIM_LABEL_END')
        self.strings=self.raw[self.z:].split(b'\0')
        if len(self.strings)<4 or len(self.strings)>1000000 or self.strings[-1]!=b'':raise ValueError('ANIM_TABLE')
        self.decoded=[]
        for s in self.strings:
            try:self.decoded.append(s.decode('cp932'))
            except UnicodeError:raise ValueError('ANIM_CP932')
        references={x:{} for x in PROFILES};literal={}
        for p in range(8,self.a-4):
            op=self.raw[p]
            if op not in (*PROFILES,0x48):continue
            i=U32.unpack_from(self.raw,p+1)[0]
            if i<=0 or i>=len(self.strings) or not self.strings[i]:continue
            if op==0x48:
                # The observed literal operand ends in an additional zero byte.
                # Do not treat generic 0x43 integer operands as string references.
                if p+5<self.a and self.raw[p+5]==0:literal.setdefault(i,p)
            else:references[op].setdefault(i,p)
        rank=sorted(PROFILES,key=lambda x:len(references[x]),reverse=True)
        op=rank[0];matched=references[op]
        if len(matched)<2 or len(matched)<5*len(references[rank[1]]):raise ValueError('ANIM_OPCODE_VARIANT')
        self.profile=PROFILES[op]
        self.entries=[]
        for i,p in matched.items():
            if human(self.decoded[i]):self.entries.append(Entry(i,self.decoded[i],'dialogue',p))
        for i,p in literal.items():
            if i not in matched and human(self.decoded[i],True):
                self.entries.append(Entry(i,self.decoded[i],'choice_candidate',p))
        self.entries.sort(key=lambda e:e.offset)
        if not self.entries:raise ValueError('ANIM_NO_TEXT')
    def rebuild(self,lookup):
        out=self.strings[:];stat=collections.Counter()
        for e in self.entries:
            src=e.text;target=lookup(src)
            if target is None:stat['pending']+=1;continue
            if not isinstance(target,str) or not target.strip() or any(ord(c)<32 for c in target) or CTRL.findall(src)!=CTRL.findall(target):stat['rejected']+=1;continue
            # CP932 cannot represent Spanish accented vowels. Preserve the
            # letters rather than injecting missing glyphs or corrupt bytes.
            target=plain_ascii(target)
            if not target.strip() or len(target)>max(150,3*len(src)) or CTRL.findall(src)!=CTRL.findall(target):stat['rejected']+=1;continue
            b=target.encode('ascii')
            if b!=out[e.index]:
                out[e.index]=b;stat['translated']+=1;stat[e.kind]+=1
            else:stat['unchanged']+=1
        raw=self.raw[:self.z]+b'\0'.join(out)
        if len(raw)>MAX_ENC-20:raise ValueError('ANIM_OUTPUT_LIMIT')
        data=self.blob if raw==self.raw else encrypt(raw,self.key)
        assert decrypt(data)==raw and raw[:self.z]==self.raw[:self.z] and len(raw[self.z:].split(b'\0'))==len(self.strings)
        return data,dict(stat)
