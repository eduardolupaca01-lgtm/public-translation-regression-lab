"""Native loose Electron profile. No copying/repacking, no game resource writes."""
import ctypes,hashlib,json,os,re,socket,stat,subprocess,sys,threading,time,urllib.request,urllib.parse
from html.parser import HTMLParser
from pathlib import Path
import psutil
from websockets.sync.client import connect
import translate as opus
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
REV='electron-typed-v1'; RECEIPT='.ia-javascript-install-v2'; FLAG=0x08000000 if os.name=='nt' else 0
PAGES=('onlineoffline.html','index.html','wrka.html')
def regular(p):
    try:s=p.lstat();return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def safe_dir(p):
    try:s=p.lstat();return stat.S_ISDIR(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p,limit=16<<20):
    if not regular(p) or p.stat().st_size>limit:raise ValueError('ARCHIVO_INVALIDO')
    return p.read_bytes()
def report(side,**data):
    try:opus.atomic(side/'status.json',json.dumps(dict(revision=REV,**data),ensure_ascii=False).encode())
    except OSError:pass
class Page(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.skip=0;self.rows=[]
    def handle_starttag(self,t,a):
        if t in ('script','style','textarea','title'): self.skip+=1
    def handle_endtag(self,t):
        if t in ('script','style','textarea','title'):self.skip=max(0,self.skip-1)
    def handle_data(self,s):
        if not self.skip and opus.visible(s.strip()):self.rows.append(s.strip())
def catalogue(app,scene):
    ui=[];dialog=[];other=[]
    for p in PAGES:
        h=Page();h.feed(read(app/p,2<<20).decode('utf-8-sig'));ui.extend(h.rows)
    j=json.loads(read(app/scene));scenes=0;entries=0
    if not isinstance(j,dict) or not 1<=len(j)<=20000:raise ValueError('CATALOG_SCHEMA')
    for val in j.values():
        if not isinstance(val,dict) or not isinstance(val.get('dialog'),list):raise ValueError('CATALOG_SCHEMA')
        scenes+=1
        for v in val['dialog']:
            if not isinstance(v,dict) or not isinstance(v.get('text'),str) or not isinstance(v.get('id'),int):raise ValueError('DIALOG_SCHEMA')
            entries+=1
            if opus.visible(v['text'].strip()):dialog.append(v['text'].strip())
    for name,root,fields in [('inventory_config.json','inventoryConfig',('title','notification','description')),('gallery.json','gallery_items',('scene_title',))]:
        p=app/'static'/'json'/name
        if not regular(p):continue
        j=json.loads(read(p,2<<20));vals=j.get(root,[]);vals=vals.values() if isinstance(vals,dict) else vals
        if not isinstance(vals,(list,type({}.values()))):continue
        for v in vals:
            if not isinstance(v,dict):continue
            for f in fields:
                s=v.get(f); 
                if isinstance(s,str) and opus.visible(s.strip()):other.append(s.strip())
    uniq=lambda rows:list(dict.fromkeys(rows))
    return uniq(ui),uniq(dialog),uniq(other),scenes,entries
def owned(port,pid):
    try:
        p=psutil.Process(pid)
        for q in [p]+p.children(recursive=True):
            try:
                if any(c.status==psutil.CONN_LISTEN and c.laddr.port==port and c.laddr.ip=='127.0.0.1' for c in q.net_connections(kind='tcp')):return True
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    return False
def local_url(url,app):
    try:
        z=urllib.parse.urlsplit(url)
        if z.scheme!='file' or z.netloc not in ('','localhost'):return False
        p=Path(urllib.request.url2pathname(z.path));return p.resolve().parent==app.resolve() and p.name in PAGES
    except (ValueError,OSError):return False
class CDP:
    def __init__(self,port,pid,app):self.port=port;self.pid=pid;self.app=app;self.ws=None;self.seq=0
    def attach(self):
        if not owned(self.port,self.pid):return False
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open('http://127.0.0.1:%d/json/list'%self.port,timeout=.8) as r:rows=json.loads(r.read(512<<10))
            for t in rows:
                if t.get('type')!='page' or not local_url(t.get('url',''),self.app):continue
                ws=urllib.parse.urlsplit(t.get('webSocketDebuggerUrl',''))
                if ws.scheme!='ws' or ws.hostname not in ('localhost','127.0.0.1') or ws.port!=self.port or not ws.path.startswith('/devtools/page/'):continue
                self.ws=connect('ws://127.0.0.1:%d%s'%(self.port,ws.path),proxy=None,compression=None,open_timeout=1.5,close_timeout=.2,max_size=4<<20);return True
        except Exception:pass
        return False
    def eval(self,source):
        self.seq+=1;seq=self.seq;self.ws.send(json.dumps({'id':seq,'method':'Runtime.evaluate','params':{'expression':source,'returnByValue':True}}))
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            reply=json.loads(self.ws.recv(timeout=1.5))
            if reply.get('id')==seq:return reply.get('result',{}).get('result',{}).get('value')
        return None
    def close(self):
        if self.ws:
            try:self.ws.close()
            except Exception:pass
        self.ws=None
def verify():
    me=Path(sys.executable).resolve();root=me.parent;side=root/'IA Traductora'/'.local'/'JAVASCRIPT-NATIVE';app=root/'resources'/'app'
    for p in (root,side.parent.parent,side.parent,side,app.parent,app,app/'static',app/'static'/'json'):
        if not safe_dir(p):raise ValueError('RUTA_INVALIDA')
    r=json.loads(read(root/RECEIPT,65536));name=r.get('game');scene=r.get('scene')
    if r.get('schema')!='ia-javascript-native-v1' or r.get('revision')!=REV or r.get('launcher_sha256')!=digest(me):raise ValueError('RECIBO_INVALIDO')
    if not isinstance(name,str) or Path(name).name!=name or not name.lower().endswith('.exe') or any(c in name for c in '/\\:'):raise ValueError('EXE_INVALIDO')
    if not isinstance(scene,str) or not re.fullmatch(r'static/json/v[0-9_]+\.json',scene):raise ValueError('CATALOGO_INVALIDO')
    exe=root/name
    if not regular(exe) or digest(exe)!=r.get('game_sha256'):raise ValueError('ORIGINAL_CAMBIADO_REINSTALAR')
    if digest(app/scene)!=r.get('scene_sha256'):raise ValueError('CATALOGO_CAMBIADO_REINSTALAR')
    return root,exe,side,app,r

def engine(side,pins):
    root=side/'engine'
    if not isinstance(pins,dict) or len(pins)<11 or 'siglus/IATraductoraSiglus.exe' not in pins:raise ValueError('OPUS_PINS')
    for n,h in pins.items():
        if n=='siglus/IATraductoraSiglus.exe':p=root/'IATraductoraSiglus.exe'
        elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(c in n for c in '\\:') and '..' not in n.split('/'):p=root/n
        else:raise ValueError('OPUS_RUTA')
        if not regular(p) or digest(p)!=h:raise ValueError('OPUS_HASH')
    return root/'IATraductoraSiglus.exe'
def lock(side):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True);k.CreateMutexW.restype=w.HANDLE;k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR]
    h=k.CreateMutexW(None,True,'Local\\IAJavascriptNative-'+hashlib.sha256(str(side).lower().encode()).hexdigest())
    if not h or ctypes.get_last_error()==183:
        if h:k.CloseHandle(ctypes.c_void_p(h))
        return None
    return h

def main():
    if '--self-test' in sys.argv:return 0 if (ROOT/'native_adapter.js').is_file() else 2
    root,exe,side,app,r=verify();h=lock(side)
    if not h:return 0
    w=None;cdp=None;stop=threading.Event();state={};thread=None
    try:
        for p in psutil.process_iter(['exe']):
            try:
                if p.info['exe'] and Path(p.info['exe']).resolve()==exe.resolve():raise ValueError('CIERRA_EL_JUEGO_PRIMERO')
            except (psutil.NoSuchProcess,psutil.AccessDenied,OSError):pass
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        if ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000:
            subprocess.Popen([str(exe)],cwd=root);return 0
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        # The original desktop app starts immediately, never a WebView wrapper.
        game=subprocess.Popen([str(exe),'--remote-debugging-address=127.0.0.1','--remote-debugging-port='+str(port)],cwd=root)
        cdp=CDP(port,game.pid,app);report(side,state='ORIGINAL_ABIERTO',pid=game.pid)
        def prep():
            try:
                ui,dialogs,other,nsc,nd=catalogue(app,r['scene']);state.update(catalog=len(set(ui+dialogs+other)),scenes=nsc,dialog_entries=nd)
                q=opus.Work(side,engine(side,r['opus']));state['work']=q
                for x in ui+other+dialogs[:40]:q.add(x,'inicio',high=True)
                for x in dialogs[40:]:q.add(x,'catalogo')
                if not stop.is_set():q.start()
                state['sources']=list(dict.fromkeys(ui+other+dialogs))
            except Exception as e:state['error']=type(e).__name__
        thread=threading.Thread(target=prep,daemon=True);thread.start()
        script=(ROOT/'native_adapter.js').read_text('utf8');sources=[];sent=set();pending=set();queued=set();last=0;last_report={};was=False;cursor=0
        while game.poll() is None:
            if cdp.ws is None:
                if not cdp.attach():time.sleep(.4);continue
                was=False;sent.clear();cursor=0
            try:
                # Guard the current renderer URL after each navigation. Never inject into remote pages.
                url=cdp.eval('location.href')
                if not isinstance(url,str) or not local_url(url,app):cdp.close();time.sleep(.4);continue
                allowed=json.dumps([urllib.parse.unquote(urllib.parse.urlsplit((app/p).as_uri()).path).lower() for p in PAGES])
                def local_eval(expr):
                    return cdp.eval('(function(){if(location.protocol!=="file:"||!'+allowed+'.includes(decodeURIComponent(location.pathname).toLowerCase()))return null;return ('+expr.strip().rstrip(';')+');})()')
                if local_eval('typeof window.__iaJavascriptNative')!='object':local_eval(script);sent.clear();was=False;cursor=0
                data=local_eval('window.__iaJavascriptNative ? window.__iaJavascriptNative.drain() : null')
                if not isinstance(data,dict):time.sleep(.2);continue
                was=True;q=state.get('work')
                for s in data.get('requests',[])[:40]:
                    if isinstance(s,str) and opus.visible(s) and len(pending)<5000:pending.add(s)
                if q:
                    for s in list(pending-queued):q.add(s,'visible',high=True,urgent=True);queued.add(s)
                    sources=state.get('sources',[])
                    result=[]
                    warm=sources[cursor:cursor+250];cursor=cursor+250 if cursor+250<len(sources) else 0
                    candidates=list(pending)+warm
                    for s in dict.fromkeys(candidates):
                        if s in sent:continue
                        t=q.complete(s)
                        if t!=s and t.strip():result.append([s,t]);sent.add(s);pending.discard(s)
                        if len(result)>=160:break
                    if result:local_eval('window.__iaJavascriptNative.receive('+json.dumps(result,ensure_ascii=True)+')')
                if time.monotonic()-last>=1:
                    counts=q.count() if q else {};last_report=dict(state='NATIVO_CONECTADO',pid=game.pid,profile=REV,catalog=state.get('catalog',0),scenes=state.get('scenes',0),dialog_entries=state.get('dialog_entries',0),applied=data.get('applied',0),ready=len(sent),pending=counts.get('pending',0),opus=counts.get('opus','preparando'),error=state.get('error',''))
                    local_eval('window.__iaJavascriptNative.status('+json.dumps(last_report)+')');report(side,**last_report);last=time.monotonic()
                time.sleep(.22)
            except Exception:
                cdp.close();time.sleep(.4)
        last_report.update(state='CERRADO',connected=was);report(side,**last_report)
    finally:
        stop.set()
        if cdp:cdp.close()
        if thread:thread.join(timeout=4)
        q=state.get('work')
        if q:q.close()
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(h));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(h))
    return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        if os.name=='nt':ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | JAVASCRIPT',0x10)
        sys.exit(1)
