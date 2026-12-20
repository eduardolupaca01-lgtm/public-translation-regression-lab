"""Independent, read-only diagnostics. Never edits game resources."""
from pathlib import Path
import re,struct,collections
from core import require,small,ordinary
ENGINES=("REN'PY","RPG","WEB","GODOT","UNITY","FLASH","SRPG","SIGLUS","VISUAL NOVEL","BGI","SOFTPAL","CATSYSTEM2","QLIE","MAGES","REALLIVE","TYRANO","NEXAS","WOLF RPG","RPG BAKIN","JAVASCRIPT")
ENTRY=(None,None,'Jugar-IA.exe',None,None,'Flash IA.exe','SRPG IA.exe','SIGLUS IA.exe','Visual Novel IA.exe','BGI IA.exe','SoftPAL IA.exe','CatSystem2 IA.exe','QLIE IA.exe','MAGES IA.exe','REALLIVE IA.exe','TYRANO IA.exe','NeXAS IA.exe',None,None,None)
def control_id(index):
    require(0<=index<17)
    return 300+index+int(index>=8)

def candidate(src,role):
    if role not in ('dialogue','choice','menu','description'):return False
    if not isinstance(src,str) or len(src)>1800 or not re.search('[A-Za-zぁ-ヿ一-鿿]',src):return False
    rest=TOKEN.sub('',src)
    if re.search(r'[\\/#=<>{}%$\[\];@^|\x00-\x09\x0b\x0c\x0e-\x1f]|\w+\s*\(|\w+_\w+|(?:^|\s)\w+\.\w{2,4}\b',rest):return False
    return True
TOKEN=re.compile(r'\\(?:[cCvVnNsS]\[\d+\]|[.!|>^<])|\{[A-Za-z_]\w*\}|%[dsif]|\r\n|[\r\n]|\d+|["“”「」]')
def safe_translation(original,result,role,context,active,names=()):
    if context!=active or not candidate(original,role) or not candidate(result,role):return original
    if TOKEN.findall(original)!=TOKEN.findall(result):return original
    if any(original.count(n)!=result.count(n) for n in names):return original
    return result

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
        fields=[r.string() for _ in range(r.one())]
        route=r.one()
        if route:
            require(route==1,'RUTA')
            r.take(6)
            for _ in range(r.count(65536)):
                r.one();r.take(r.one()*4);r.expect(b'\x01\x00')
        if extra:r.take(r.one())
        counts['commands']+=1
        if (op==101 and len(fields)==1) or (op==102 and 1<=len(fields)<=8):
            role='dialogue' if op==101 else 'choice'
            for field in fields:
                counts[role]+=1
                try:source=field.decode(encoding)
                except UnicodeError:continue
                if candidate(source,role):
                    counts['review']+=1
                    if review is not None and len(review)<100:
                        review.append((str(counts['commands'])+'.'+str(counts[role]),role,source))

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
            require(r.u()==3,'PAGINA');r.take(3);r.expect(b'z')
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
    else:
        r.expect(b'\0W\0\0OL\0FC\0\x8f')
        encoding='cp932' 
    total=r.count(10000); counts=collections.Counter(events=total)
    for event in range(total):
        r.expect(b'\x8e')
        require(r.u()==event,'INDICE')
        r.take(11)
        r.string()
        commands(r,counts,encoding,encoding=='utf8',review)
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
    r.expect(b'\x8f' if encoding=='cp932' else b'\x92');require(r.p==len(r.b),'COLA')
    return counts

def scan(path):
    path=ordinary(path)
    root=ordinary(path.parent,True)
    if path.suffix.lower()=='.exe':
        with path.open('rb') as f:
            buf=f.read(32*1024*1024)
            f.seek(-4,2);tail=f.read(4)
        require(buf[:2]==b'MZ' and len(buf)>64,'PE_INVALIDO')
        pos=int.from_bytes(buf[60:64],'little')
        require(buf[pos:pos+4]==b'PE\0\0','PE_INVALIDO')
        arch={0x14c:'x86',0x8664:'x64'}.get(int.from_bytes(buf[pos+4:pos+6],'little'),'otra')
        if tail==b'GDPC':return 'GODOT','PCK incrustado · '+arch
        if b'wolf rpg editor' in buf.lower() and (root/'Data.wolf').is_file():
            ordinary(root/'Data.wolf')
            return 'WOLF RPG',arch+' · Data.wolf único. Paquete sin modificar.'
        if b'wolf rpg editor' in buf.lower() and (root/'Data').is_dir():
            d=ordinary(root/'Data',True)
            if (d/'BasicData.wolf').is_file() and (d/'MapData.wolf').is_file():
                return 'WOLF RPG',arch+' · '+str(len(list(d.glob('*.wolf'))))+' paquetes .wolf. Sin escritura.'
            events=d/'BasicData'/'CommonEvent.dat'
            if events.is_file() and (events.parent/'Game.dat').is_file():
                b=small(events,32<<20)
                require(b.startswith(b'\0W\0\0OL'),'FORMATO')
                msg=arch+' · datos sueltos · '+str(len(list((d/'MapData').glob('*.mps'))))+' mapas'
                try:
                    stats=common_events(b)
                    paths=list((d/'MapData').glob('*.mps'))
                    require(len(paths)<=2048,'LIMITE')
                    for f in paths:
                        try:stats.update(map_events(small(f,32<<20)))
                        except (OSError,ValueError):stats['skipped']+=1
                    msg+='\nMapas leídos {maps} · omitidos {skipped} · eventos de mapa {map_events}\nEventos comunes {events} · comandos {commands}\nMensajes {dialogue} · campos de opción {choice} · para revisión {review}'.format_map(stats)
                except ValueError:
                    msg+='\nVariante de eventos sin lector aprobado. Se mantiene el original.'
                return 'WOLF RPG',msg
        packs=[]
        for d in (root,root/'data',root/'Data'):
            if d.is_dir():
                for item in ordinary(d,True).glob('*.rbpack'):
                    with ordinary(item).open('rb') as f:
                        if f.read(6)==b'BKNPAK':packs.append(item)
        if packs and (b'RPG Developer Bakin' in buf or 'RPG Developer Bakin'.encode('utf-16le') in buf):
            return 'RPG BAKIN','Firma Bakin y paquetes BKNPAK · '+arch+' · edición sin confirmar. Paquetes intactos.'
        if packs:return 'SIN CONFIRMAR','Paquete BKNPAK sin firma de motor concordante.'
    if path.name.lower()=='index.html':
        html=small(path,2<<20).decode('utf8',errors='replace').lower()
        if any((root/x).is_file() or x in html for x in ('js/rpg_core.js','js/rmmz_core.js','js/rpg_managers.js')):return 'RPG','MV o MZ'
        if (root/'tyrano').is_dir() or 'tyrano.js' in html:return 'TYRANO','KAG'
        if (root/'data/ENGINE.js').is_file() or 'com.degica.vnm' in html:return 'VISUAL NOVEL','VNM'
        if re.search(r'''<script\b[^>]*\bsrc=["'](?:\./)?phaser(?:\.min)?\.js["']''',html):
            for n in ('phaser.js','phaser.min.js'):
                lib=root/n
                if lib.is_file() and b'Phaser v3.' in small(lib,12<<20)[:4096]:
                    return 'JAVASCRIPT','Phaser 3 local · candidato. Se requiere validar el renderer.'
        return 'WEB','HTML sin firma de juego JS especializada'
    return 'SIN CONFIRMAR','El nombre o la extensión no acreditan el motor.'
