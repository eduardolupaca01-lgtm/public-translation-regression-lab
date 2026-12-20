"""WOLF. Lectura estructural completa antes de producir una copia con textos localizados."""
import collections,struct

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

def commands(r,counts,encoding,extra=False,review=None):
    for line in range(r.count(200000)):
        n=r.one()
        require(n>0,'PARAMETROS')
        op=r.u();r.take((n-1)*4);r.one()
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
        if (op==101 and len(fields)==1) or (op==102 and 1<=len(fields)<=20):
            role='dialogue' if op==101 else 'choice'
            for start,end,field in fields:
                counts[role]+=1
                try:source=field.decode(encoding)
                except UnicodeError:continue
                if review is not None:review.append((start,end,role,source))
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
        r.u();r.string();r.take(8);pages=r.count(500);r.expect(bytes(4))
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
    if data.startswith(b'\0W\0\0OLUFC\0\xcc'):
        r.take(11);expected=r.u();size=r.u();require(size+19==len(data),'TAMAÑO')
        r=Reader(unpack(r.take(size),expected))
        encoding='utf8'
    elif data[:10]==b'\0W\0\0OLUFC\0' and data[10:11] in (b'\x91',b'\xc9'):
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
        commands(r,counts,encoding,data[10]==204,review)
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
    r.expect(bytes([{143:143,145:145,201:144,204:146}[data[10]]]));require(r.p==len(r.b),'COLA')
    return counts


class Resource:
    """Offsets are only accepted after the final page and EOF were parsed."""
    def __init__(self,data):
        self.source=data
        self.slots=[]
        common=data[:6]==b'\0W\0\0OL'
        self.counts=(common_events if common else map_events)(data,self.slots)
        self.codec='utf-8' if data[6 if common else 16]==85 else 'cp932'
        n=(11 if data[10]==204 else 0) if common else (25 if data[24] in (103,105) else 0)
        self.prefix=data[:n]
        self.body=unpack(data[n+8:],int.from_bytes(data[n:n+4],'little')) if n else data
    def build(self,lookup):
        chunks=[];pos=0;changes=[];choices=0
        for start,end,role,src in self.slots:
            dst=lookup(role,src)
            if not dst or src==dst:continue
            try:raw=dst.encode(self.codec)
            except UnicodeEncodeError:
                if self.codec!='cp932':continue
                # No introducir secuencias inválidas en los juegos de una sola página de códigos.
                raw=dst.translate(str.maketrans('áéíóúüñÁÉÍÓÚÜÑ¿¡','aeiouunAEIOUUN  ')).strip()
                try:raw=raw.encode(self.codec)
                except UnicodeEncodeError:continue
            if not raw or b'\0' in raw or len(raw)>4095 or raw==self.body[start+4:end-1]:continue
            if raw.decode(self.codec).encode(self.codec)!=raw:continue
            changes.append((start,end,role,raw.decode(self.codec)))
            chunks.extend((self.body[pos:start],struct.pack('<I',len(raw)+1),raw,b'\0'))
            pos=end;choices+=int(role=='choice')
        if not changes:return self.source,0,0
        chunks.append(self.body[pos:])
        payload=b''.join(chunks)
        out=payload
        if self.prefix:
            from lz4.block import compress
            block=compress(payload,store_size=False)
            out=self.prefix+struct.pack('<II',len(payload),len(block))+block
        verified=Resource(out)
        require(verified.counts==self.counts and len(self.slots)==len(verified.slots),'RELECTURA')
        # Todos los bytes externos a las cadenas traducidas, incluso comandos, rutas e índices.
        a=b=0
        changed={p:v for p,e,k,v in changes}
        for (p,q,role,source),(i,j,kind,value) in zip(self.slots,verified.slots):
            require(self.body[a:p]==verified.body[b:i] and role==kind,'ORDEN')
            require(value==changed.get(p,source),'LITERAL')
            a,b=q,j
        require(self.body[a:]==verified.body[b:],'FINAL')
        return out,len(changes),choices

