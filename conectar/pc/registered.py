"""User-approved Windows sessions for the other 16 routes. No paths over the wire."""
from pathlib import Path
from collections import deque
import json,os,subprocess,socket
from core import Vault,require,ordinary,small,sha,pack,digest
from entries import NAMES,proof
from profiles import ENTRY,ENGINES
from session import Game,processes,game_window

def route(path):
    table={**{x:i for i,x in enumerate(ENTRY) if x},**{n:i for i,n in NAMES.items()}}
    require(path.name in table,'ENTRADA_IA_DESCONOCIDA')
    return table[path.name]

def game_file(p):
    p=ordinary(p)
    require(p.suffix.lower()=='.exe' and p.name.lower() not in
         ('servidor.exe','iatraductora.exe','conectar-pc.exe','cmd.exe','powershell.exe','uninstall.exe','unins000.exe'))
    with p.open('rb') as f:
        head=f.read(64)
        require(len(head)==64 and head.startswith(b'MZ'),'EXE_INVALIDO')
        f.seek(int.from_bytes(head[60:64],'little'))
        require(f.read(4)==b'PE\0\0','EXE_INVALIDO')
    return p

def target(entry,local):
    import win32crypt
    i=route(entry)
    require(i in NAMES and entry.parent.parent==local/'entradas','USA_ENTRADA_LOCAL')
    data=small(entry.parent.with_suffix('.cnr'),1<<20)
    rows=win32crypt.CryptUnprotectData(data,None,None,None,1)[1].decode().split('\n')
    require(rows[0]=='CONECTAR-ENTRY-1')
    exe=game_file(Path(rows[2].split('\t')[0]))
    pins=proof(i,exe)
    expected=[str(n)+'\t'+v for n,v in [(entry,digest(Path(__file__).with_name('Entry.exe'))),*pins.items()]]
    require(rows[1:]==expected and digest(entry)==digest(Path(__file__).with_name('Entry.exe')),'RECIBO_CAMBIADO')
    return exe

def identity(entry,child,i):
    require(i==route(entry) and i!=15)
    game_file(entry);game_file(child)
    root=child.parent if i in NAMES else entry.parent
    require(root.parent!=root and child.is_relative_to(root) and len(child.relative_to(root).parts)<=5,'FUERA_DEL_JUEGO')
    if i not in NAMES:
        require(child==entry or child.name.lower() not in [x.lower() for x in ENTRY if x],'OTRA_ENTRADA')
    return root,(digest(entry),digest(child) if child!=entry else None)

def storage(i,root):
    if i==0:choices=[('renpy-saves',root/'game/saves')]
    elif i==1:choices=[('rpg-mv',root/'www/save'),('rpg-mv',root/'save'),('rpg-mz',root/'save')]
    elif i==2:choices=[('web-local',root/'IA Traductora/.local/Rpg/webview-profile/EBWebView/Default/Local Storage/leveldb')]
    else:return None
    options=[]
    for kind,path in choices:
        if not path.is_dir():continue
        ordinary(path,True)
        if kind=='rpg-mv' and not any(path.glob('*.rpgsave')):continue
        if kind=='rpg-mz' and not any(path.glob('*.rmmzsave')):continue
        options.append((kind,path))
    return options[0] if len(options)==1 else None

class Registered(Game):
    def __init__(self,entry,child,local,key,confirm):
        self.local=local
        i=self.index=route(entry)
        if i in NAMES:require(target(entry,local)==child)
        elif i not in (5,6):require(registered_window(entry)==child)
        self.root,self.pins=identity(entry,child,i)
        self.exe,self.child=entry,child
        self.confirm=confirm
        self.title=self.root.name[:80]
        self.engine=ENGINES[i]+' · piloto'
        self.n=0;self.proc=None;self.revoked=False;self.demo=False
        self.tap=None;self.pcm=deque(maxlen=18);self.audio='En espera'
        self.vault=None;self.active=None
        self.edition=self.pins[1] or self.pins[0]
        store=storage(i,self.root)
        if store:
            kind,self.folder=store
            if kind=='web-local':
                receipt=json.loads(small(self.root/'web-copy-v1.json',65536))
                require(receipt.get('schema')=='ia-web-desktop-v1' and type(receipt.get('port'))==int)
            ident={'engine':i+1,'profile':kind,'id':sha(os.path.normcase(str(self.folder)).encode())}
            if kind=='web-local':ident['port']=receipt['port']
            self.vault=Vault(self.folder,ident,self.edition,key,self.closed)
    def validate(self):
        require(not self.revoked and identity(self.exe,self.child,self.index)[1]==self.pins,'VOLVER_A_REGISTRAR')
        if self.index in NAMES:require(target(self.exe,self.local)==self.child)
        elif self.index not in (5,6):require(registered_window(self.exe)==self.child)
    def current(self):
        import psutil
        if self.active and self.active.is_running():return self.active.pid
        self.active=None
        group=list(processes([self.child]))
        if not group:return None
        def top(p):
            try:return not any(x in group for x in p.parents())
            except psutil.Error:return False
        roots=[p for p in group if top(p)]
        require(len(roots)==1,'SESIONES_MULTIPLES')
        p=roots[0]
        self.validate()
        require(p.is_running(),'ESPERANDO_JUEGO')
        self.active=p
        return p.pid
    def start(self):
        self.validate()
        if self.current():return
        require(not list(processes([self.exe])) and (not self.proc or self.proc.poll()!=None),'INICIO_EN_CURSO')
        require(self.confirm('¿Iniciar este lanzador de confianza?\n'+str(self.exe)+'\nVentana autorizada\n'+str(self.child)),'CANCELADO_EN_PC')
        self.validate()
        require(not list(processes([self.exe,self.child])),'INICIO_EN_CURSO')
        self.proc=subprocess.Popen([str(self.exe)],cwd=self.exe.parent,shell=False)
    def closed(self):
        self.validate()
        require(not list(processes([self.child,self.exe])) and (not self.proc or self.proc.poll()!=None),'CIERRA_EL_JUEGO')
        require(self.vault and storage(self.index,self.root)==(self.vault.identity['profile'],self.folder),'REVISA_LAS_PARTIDAS')
        if self.index==2:
            require(json.loads(small(self.root/'web-copy-v1.json',65536)).get('port')==self.vault.identity['port'])
            check_idle([self.folder/'LOCK',self.root/'IA Traductora/.local/Rpg/web-desktop.lock'])
    def export(self):
        require(self.vault,'SIN_PERFIL_DE_COPIA')
        return super().export()
    def restore(self,data):
        require(self.vault,'SIN_PERFIL_DE_COPIA')
        return super().restore(data)
    def handle(self,op,msg):
        if op=='status':
            require(not self.revoked)
            text='Juego abierto' if self.current() else 'Juego cerrado'
            return {'diag':text+'\nPerfil experimental · '+self.exe.name+'\nOPUS · verificar con F10 en el juego\nTramas · '+str(self.n)+'\nAudio · '+self.audio+'\nPartidas · '+(self.vault.identity['profile'] if self.vault else 'Solo guardado dentro del juego')}
        return super().handle(op,msg)
    def window(self,pid):
        import win32gui
        hwnd=game_window(pid)
        require(win32gui.GetClassName(hwnd)!='#32770','DIALOGO_DE_WINDOWS')
        require(self.active and self.active.is_running() and self.active.pid==pid,'VENTANA_CAMBIADA')
        return hwnd

def check_idle(paths):
    import win32file,win32con
    for path in paths:
        if path.exists():
            ordinary(path)
            try:
                f=win32file.CreateFile(str(path),win32con.GENERIC_READ,0,None,win32con.OPEN_EXISTING,0,None)
                f.Close()
            except Exception:raise ValueError('PERFIL_OCUPADO') from None

RECEIPTS={9:'bgi',10:'softpal',11:'catsystem2',12:'qlie',13:'mages',14:'reallive',16:'nexas'}
def registered_window(entry):
    """Resolve only names from each known installer receipt next to its launcher."""
    i=route(entry)
    root=entry.parent
    def read(n):return json.loads(small(root/n,1<<20))
    def match(name,game_sha,launch_sha):
        require(isinstance(name,str) and name==Path(name).name and '/' not in name and '\\' not in name and ':' not in name)
        child=game_file(root/name)
        require(child!=entry and digest(entry)==launch_sha and (game_sha is None or digest(child)==game_sha),'INSTALACION_CAMBIADA')
        return child
    if i in RECEIPTS:
        schema='ia-'+RECEIPTS[i]+'-install-v1'
        m=read('.'+schema)
        require(m['schema']==schema and len(m['game_sha256'])==64,'RECIBO_NO_COMPATIBLE')
        if i==16:require(m['profile']=='nexas-1.05-pac3-bin-v1','PERFIL_NEXAS')
        return match(m['game_exe'],m['game_sha256'],m['launcher_sha256'])
    if i==8:
        m=read('.ia-visual-novel-install-v1')
        return match(m['GameEXE'],None,m['LauncherSHA256'])
    if i==7:
        m=read('IA Traductora/SIGLUS/install-v1.json')
        require(m['schema']=='ia-siglus-live-install-v1' and m['state']=='active' and len(m['engine_sha256'])==64)
        return match(m['engine_name'],m['engine_sha256'],m['files'][entry.name])
    if i==2:
        m=read('web-copy-v1.json')
        require(m['schema']=='ia-web-desktop-v1' and digest(entry)==m['host_sha256'][entry.name] and digest(root/'index.html')==m['index_sha256'])
        return entry
    return None
