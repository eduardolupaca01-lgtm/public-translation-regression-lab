"""Validated ANIM script languages: message, voiced/named message and choice lists.
Only the indexed text operand is replaced; all instructions and resource references stay intact.
"""
from dataclasses import dataclass
import struct,re,unicodedata,collections
from anim_codec import decrypt,encrypt,stored_key

MAX_ENC=32<<20
PROFILES={0xD5:('anim-sce-d5',0xD2,0xD3,0xC8),0xDF:('anim-sce-df',0xDC,0xDD,0xCE)}
U32=struct.Struct('<I')
MENU={'start':'Iniciar','new game':'Nueva partida','load game':'Cargar partida','continue':'Continuar','save':'Guardar','load':'Cargar','quick save':'Guardado rapido','quick load':'Carga rapida','title':'Titulo','title screen':'Pantalla de titulo','back':'Atras','return':'Volver','exit':'Salir','quit':'Salir','config':'Configuracion','configuration':'Configuracion','settings':'Configuracion','options':'Opciones','skip':'Saltar','auto':'Automatico','auto mode':'Modo automatico','backlog':'Historial','history':'Historial','gallery':'Galeria','volume':'Volumen','voice':'Voz','music':'Musica','sound':'Sonido','yes':'Si','no':'No','ok':'Aceptar','cancel':'Cancelar','confirm':'Confirmar','close':'Cerrar','select':'Elegir','next':'Siguiente','previous':'Anterior','screen':'Pantalla','fullscreen':'Pantalla completa','full screen':'Pantalla completa','window':'Ventana','windowed':'Ventana','help':'Ayuda'}
MENU.update({'q.save':'G. RAP.','q.load':'C. RAP.','q.save.':'G. RAP.','q.load.':'C. RAP.','flow':'Rutas','conf':'Ajustes','vol.':'Vol.','b-log':'Hist.','menu':'Menu','音声待ち':'Voz','オート待ち':'Auto'})
CTRL=re.compile(r'(%(?:[0-9]+\$)?[sdif]|\{[^{}]+\}|<[^<>]+>|\\[A-Za-z]+(?:\[[^\]]*\])?)')
WRAPS={'"':'"','“':'”','‘':'’','「':'」','『':'』','【':'】','[':']','［':'］','（':'）','《':'》','〈':'〉'}
def unwrap(t):
    pre='';post=''
    # preserve whitespace and exact native quote pairs; do not strip control tags
    left=len(t)-len(t.lstrip());right=len(t.rstrip())
    pre=t[:left];post=t[right:];t=t[left:right]
    while len(t)>2 and t[0] in WRAPS and t[-1]==WRAPS[t[0]]:
        pre+=t[0];post=t[-1]+post;t=t[1:-1]
    return pre,t,post
def plain_ascii(t):
    t=t.translate(str.maketrans({'¿':'','¡':'','…':'...','“':'"','”':'"','’':"'",'‘':"'",'—':'-','–':'-','　':' '}))
    # Preserve encodable ANIM punctuation; fallback only unsupported Latin marks.
    out=[]
    for c in t:
        try:c.encode('cp932');out.append(c)
        except UnicodeError:out.extend(x for x in unicodedata.normalize('NFKD',c) if not unicodedata.combining(x) and ord(x)<128)
    return ''.join(out)
def human(t):
    _,q,_=unwrap(t)
    return bool(q.strip() and len(q)<=3500 and any(c.isalpha() for c in q) and not any(ord(c)<32 and c not in '\r\n\t' for c in q))
@dataclass(frozen=True)
class Entry:
    index:int
    text:str
    kind:str
    offset:int
    message_id:int=-1
    @property
    def source(self):return unwrap(self.text)[1]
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
        self.decoded=[s.decode('cp932') for s in self.strings]
        self.offsets=[];off=0
        for s in self.strings:self.offsets.append(off);off+=len(s)+1
        # Message IDs form a consecutive series starting at zero. Validate all
        # candidates against the typed operand counts and the exact ID sequence.
        variants=[]
        for narr,(profile,voice,named,choice) in PROFILES.items():
            formats={narr:(1,'dialogue'),voice:(3,'voiced'),named:(2,'named')}
            candidates=[]
            for p in range(8,self.a-8):
                op=self.raw[p]
                if op not in formats:continue
                n,kind=formats[op];end=p+1+4*(n+1)
                if end>self.a:continue
                vals=struct.unpack_from('<'+'I'*(n+1),self.raw,p+1)
                if any(v>=len(self.strings)-1 for v in vals[:-1]) or vals[-1]>=1000000:continue
                candidates.append((p,vals[-2],vals[-1],kind,end))
            # With the real bytecode all IDs are consecutive. Select by ID
            # and strictly increasing code position; reject ambiguous matches.
            # Index operands may also be zero/empty (blank native message).
            by=collections.defaultdict(list)
            for c in candidates:by[c[2]].append(c)
            stream=[];end=8
            for mid in range(len(by)+1):
                valid=[c for c in by.get(mid,()) if c[0]>=end]
                # False positives far later can share an ID. Earliest valid
                # instruction is acceptable only if the resulting entire
                # sequence is unambiguous at each position and near complete.
                if not valid:break
                c=valid[0];stream.append(c);end=c[4]
            variants.append((len(stream),profile,choice,stream))
        variants.sort(key=lambda v:v[0],reverse=True)
        count,self.profile,choice,stream=variants[0]
        if count<4 or count<5*max(1,variants[1][0]) and variants[1][0]>0:raise ValueError('ANIM_OPCODE_VARIANT')
        # Reject a short accidental run when other correctly shaped IDs
        # continue much later. Exact coverage on the two observed formats.
        if count<20 and self.a>10000:raise ValueError('ANIM_MESSAGE_SEQUENCE')
        self.entries=[];self.message_count=count;self.choice_groups=0
        for p,i,mid,kind,_ in stream:
            if human(self.decoded[i]):self.entries.append(Entry(i,self.decoded[i],kind,p,mid))
        for p in range(8,self.a-10):
            if self.raw[p]!=choice:continue
            n=self.raw[p+1];end=p+2+n*8
            if not 2<=n<=16 or end>=self.a or self.raw[end]!=choice+1:continue
            pairs=[struct.unpack_from('<II',self.raw,p+2+j*8) for j in range(n)]
            if len({f for f,i in pairs})!=n or any(f>100000 or not 0<i<len(self.strings)-1 or not human(self.decoded[i]) for f,i in pairs):continue
            self.choice_groups+=1
            self.entries.extend(Entry(i,self.decoded[i],'choice',p+j*8) for j,(_,i) in enumerate(pairs))
        self.entries.sort(key=lambda e:e.offset)
        if not self.entries:raise ValueError('ANIM_NO_TEXT')
        self.by_index={}
        for e in self.entries:self.by_index.setdefault(e.index,e)
    def replacement(self,e,lookup):
        pre,source,post=unwrap(e.text);target=lookup(source)
        if target is None:return None
        if not isinstance(target,str) or not target.strip():return False
        # When OPUS adds an outer quote, use the existing engine delimiters.
        if pre.strip() or post.strip():target=unwrap(target)[1]
        if any(ord(c)<32 and c not in '\r\n\t' for c in target) or CTRL.findall(source)!=CTRL.findall(target) or len(target)>max(180,4*len(source)):return False
        target=plain_ascii(target)
        if not target.strip() or CTRL.findall(source)!=CTRL.findall(target):return False
        try:return (pre+target+post).encode('cp932')
        except UnicodeError:return False
    def table(self,lookup):
        out=self.strings[:];stats=collections.Counter()
        for i,e in self.by_index.items():
            b=self.replacement(e,lookup)
            if b is None:stats['pending']+=1
            elif b is False:stats['rejected']+=1
            elif b!=out[i]:out[i]=b;stats['translated']+=1;stats[e.kind]+=1
            else:stats['unchanged']+=1
        return out,dict(stats)
    def rebuild(self,lookup):
        out,stats=self.table(lookup)
        raw=self.raw[:self.z]+b'\0'.join(out)
        if len(raw)>MAX_ENC-20:raise ValueError('ANIM_OUTPUT_LIMIT')
        data=self.blob if raw==self.raw else encrypt(raw,self.key)
        assert decrypt(data)==raw and raw[:self.z]==self.raw[:self.z] and len(out)==len(self.strings)
        return data,stats
