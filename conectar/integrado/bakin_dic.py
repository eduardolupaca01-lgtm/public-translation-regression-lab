"""Diccionario del reproductor Bakin. Solo en una sesión privada y en versiones reconocidas."""
import base64,hashlib,json,os,re,shutil,subprocess,time
from pathlib import Path
from regiones import UI
from memoria import allowed,plain,SPEAKER,CONTROL
PLAYER='6701c41d305dddca80c94e879644b1f5d017d0548b462e497c6cdc6bf0c0b449'
ENGINE='3791fa8bf0628d64c5990fd6c2a7f8468fbb5aeda86da75e7432f4202e26e237'
COMMON='c892f8d47353c5b27b1cb03fd2686a5af013f7dc861d79da3f01a192085265a3'

def recognized(data,hashfile):
    try:
        return all(hashfile(data/n)==sha for n,sha in (
            ('bakinplayer.pak',PLAYER),('bakinengine.dll',ENGINE),('common.dll',COMMON)))
    except (OSError,ValueError):return False

def permitted(t):
    # El diccionario trabaja por coincidencia global. Excluir claves, nombres, etiquetas y mandatos.
    return (plain(t) and not SPEAKER.match(t) and not CONTROL.search(t) and '~~' not in t and
            (' ' in t or re.search(r'[?!.。！？]',t)) and t.strip()==t and
            not re.match(r'^(?:if |set |call |goto |switch |script |return |command )',t,re.I))
def initial():
    return {s:UI[s.casefold()] for s in ("What's your name?","What’s your name?","What is your name?",
        "New Game","Load Game","Save Game","Start Game","Exit Game","Return to Title","Game Over","Main Menu","Quit Game")}
def dump(rows):
    pairs=[(s,t) for s,t in rows.items() if permitted(s) and allowed(s,t) and '~~' not in t]
    raw=''.join(s+'\t'+t+'\r\n' for s,t in pairs).encode('utf8')
    if len(raw)>32<<20:raise ValueError('DICCIONARIO_GRANDE')
    return raw,len(pairs)
def prepare_tool(home,work):
    # Solo usa el compilador .NET del sistema y la interfaz de catálogo verificada de esta edición.
    csc=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if not csc.is_file():return None
    src=Path(__file__).with_name('CatalogoBakin.cs')
    target=work/'CatalogoBakin.exe'
    code=subprocess.run([str(csc),'/nologo','/target:exe','/platform:x64','/optimize+','/out:'+str(target),
        '/r:'+str(home/'data/common.dll'),str(src)],cwd=work,timeout=20,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW).returncode
    if code or not target.is_file():return None
    return target

class DictionarySession:
    def __init__(self,adapter,hashfile,safe,atom):
        self.ad=adapter;self.home=adapter.home;self.side=adapter.side
        self.worker=adapter.worker;self.live=adapter.live
        self.safe=safe;self.atom=atom;self.hash=hashfile
        self.temp=adapter.exchange/'temp'
        self.ready=self.temp/'bakin_engine_tmp'
        self.table=self.side/('bakin-'+adapter.sha+'.tsv')
        self.data=initial()
        self.worker.update(state='dic',reason='',dictionary_mode=True,catalog_files=0,catalog_status='pending')
        if self.table.is_file() and safe(self.table) and self.table.stat().st_size<=32<<20:
            for row in self.table.read_text('utf8').splitlines():
                if row.count('\t')==1:
                    k,v=row.split('\t')
                    if permitted(k) and allowed(k,v):self.data[k]=v
        self.payload,self.count=dump(self.data)
        self.live.update(dic_entries=0,dic_next=self.count,dic_written=False)
    def launch(self,env):
        self.ready.mkdir(parents=True)
        env.update(TMP=str(self.temp),TEMP=str(self.temp))
        return [str(getattr(self.ad,'procgame',self.ad.game)),'/Dic']
    def locate(self):
        until=time.monotonic()+55
        while not self.ad.s.done.is_set() and time.monotonic()<until:
            dirs=[p for p in self.ready.iterdir() if p.is_dir() and self.safe(p) and p.resolve().parent==self.ready.resolve()]
            if len(dirs)==1:return dirs[0]
            if len(dirs)>1:break
            self.ad.s.done.wait(.02)
    def place(self,folder):
        out=folder/'dic.txt'
        try:
            with out.open('xb') as f:f.write(self.payload)
        except FileExistsError:
            self.worker['reason']='DICCIONARIO_EXISTENTE';return False
        self.live.update(dic_entries=self.count,dic_written=True)
        return True
    def persist(self):
        raw,n=dump(self.data)
        if n>self.live['dic_next']:
            self.atom(self.table,raw);self.live['dic_next']=n
    def scan(self,folder):
        # Solo *.rbr ordinarios ya expuestos por la sesión del reproductor.
        for i in range(60):
            if self.ad.s.done.wait(.20):return []
            paths=list(folder.glob('*.rbr'))+list((folder/'map').glob('*.rbr'))
            if paths and (self.ad.s.session.get('player_ready') or i>=18):break
        self.worker['catalog_files']=len(paths)
        if not paths:self.worker['catalog_status']='sin_rbr';return []
        runtime=self.ad.exchange/'catalog'
        runtime.mkdir()
        tool=prepare_tool(self.home,runtime)
        if not tool:self.worker['catalog_status']='sin_compilador';return []
        lib=self.home/'data/common.dll'
        shutil.copyfile(lib,runtime/'common.dll')
        if self.hash(runtime/'common.dll')!=COMMON:raise ValueError('BIBLIOTECA')
        env=os.environ.copy()
        env['PATH']=str(self.home/'data')+os.pathsep+env.get('PATH','')
        # Las dependencias de catálogo se resuelven en el espacio privado, no en el juego.
        for name in ['YamlDotNet.dll','System.Collections.Immutable.dll','System.Memory.dll','System.Buffers.dll','System.Runtime.CompilerServices.Unsafe.dll','System.Numerics.Vectors.dll']:
            p=self.home/'data'/name
            if p.is_file() and self.safe(p):shutil.copyfile(p,runtime/name)
        with (runtime/'items').open('xb') as sink:
            res=subprocess.run([str(tool)],cwd=folder,stdout=sink,stderr=subprocess.DEVNULL,timeout=55,
                env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        if res.returncode:
            self.worker['catalog_status']='no_compatible';return []
        items=[]
        with (runtime/'items').open('rb') as f:
            for line in f:
                try:
                    role,value=line.strip().split(b'\t')
                    text=base64.b64decode(value,validate=True).decode('utf8')
                    if role in (b'choice',b'dialogue') and permitted(text):
                        items.append((role.decode('ascii'),text))
                except (ValueError,UnicodeError):continue
        self.worker['catalog_status']='ok' if items else 'sin_literales'
        return items
    def run(self):
        folder=self.locate()
        if not folder:
            self.worker.update(state='unconfirmed',reason='BAKIN_SIN_DIRECTORIO');return
        if not self.place(folder):return
        self.worker.update(state='dic_preparado')
        try:items=self.scan(folder)
        except Exception as e:self.worker['catalog_status']=type(e).__name__;return
        bank=self.ad.bank
        self.worker.update(choices=sum(k=='choice' for k,v in items),messages=sum(k=='dialogue' for k,v in items),indexed=len(items))
        if not items:return
        self.worker.update(state='prefetch')
        try:
            for i in range(0,len(items),6):
                if self.ad.s.done.is_set():break
                batch=items[i:i+6]
                bank.infer([k for key in batch for k in bank.segments(*key)])
                for role,src in batch:
                    dst=bank.lookup(role,src)
                    if src!=dst:self.data[src]=dst
                self.worker['pending']=max(0,len(items)-i-len(batch))
                if i%120==0:self.persist()
        finally:self.persist()
        self.worker.update(state='dic_preparado')

