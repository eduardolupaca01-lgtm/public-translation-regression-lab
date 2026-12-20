"""One registered Tyrano v4 installation or the self-contained test window."""
import ctypes,io,json,os,re,socket,subprocess,sys,threading,time
from pathlib import Path
from collections import deque
from core import Vault,ordinary,digest,small,require,sha,b64,pack
from profiles import ENTRY

def pcm16(buf):
    import array,math
    require(len(buf)%8==0,'AUDIO_NO_VALIDO')
    return array.array('h',(int(max(-1,min(1,x))*32767) if math.isfinite(x) else 0
                            for x in array.array('f',buf))).tobytes()

def verify(exe):
    ordinary(exe)
    require(exe.name==ENTRY[15],'SELECCIONA_TYRANO_IA')
    home=ordinary(exe.parent/'IA Traductora'/'TYRANO',True)
    require(not (home/'IA_COPIA_WEB_INCOMPLETA.txt').exists(),'INSTALACION_INCOMPLETA')
    receipt=json.loads(small(home/'web-copy-v1.json',16384))
    require(receipt.get('schema')=='ia-tyrano-desktop-v1' and
            receipt.get('tyrano_install_mode')=='private-inplace-v4','REVISION_INCOMPATIBLE')
    require(type(receipt['port']) is int and 1024<=receipt['port']<=65535)
    hosts=receipt['host_sha256']
    require(set(hosts)=={exe.name,exe.name+'.config','Microsoft.Web.WebView2.Core.dll',
        'Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll','WebView2-LICENSE.txt'},'HOST_INCOMPLETO')
    require(digest(exe)==hosts[exe.name],'LANZADOR_CAMBIADO')
    files=receipt['engine_sha256']
    require({'IATraductora.exe','models/opus_en_es/model.bin','models/opus_ja_es/model.bin'}<=set(files) and len(files)<=65)
    rpg=home/'IA Traductora'/'.local'/'Rpg'
    for folder,mapping in ((home,hosts),(rpg/'engine',files),(home,{
        'index.html':receipt['index_sha256'],'tyrano-assets-v2.json':receipt['tyrano_assets_sha256']})):
        for name,h in mapping.items():
            require(mapping is not files or all(re.fullmatch('[a-zA-Z0-9_.-]+',s) and not s.endswith('.') for s in name.split('/')))
            require(digest(folder/name)==h,'RECURSO_CAMBIADO')
    return home,rpg,receipt

def processes(names):
    import psutil
    paths={os.path.normcase(str(x)) for x in names}
    for proc in psutil.process_iter(['exe']):
        try:
            if os.path.normcase(proc.info['exe'] or '') in paths:yield proc
        except psutil.Error:continue

def game_window(pid,title=None):
    import win32gui as gui,win32process as proc
    wins=[]
    def accept(h,_):
        if not gui.IsWindowVisible(h) or gui.IsIconic(h):return
        if proc.GetWindowThreadProcessId(h)[1]!=pid:return
        if title and gui.GetWindowText(h)!=title:return
        _,_,w,hgt=gui.GetClientRect(h)
        if 100<=w<=7680 and 80<=hgt<=4320:wins.append((w*hgt,h))
    gui.EnumWindows(accept,None)
    require(wins,'ESPERANDO_VENTANA')
    return max(wins)[1]

def frame(hwnd,pid):
    import win32gui as gui, win32ui, win32process
    from PIL import Image
    _,_,w,h=gui.GetClientRect(hwnd)
    require(100<=w<=7680 and 80<=h<=4320 and w*h<=18000000,'VENTANA_NO_VISIBLE')
    dc=gui.GetDC(hwnd)
    original=win32ui.CreateDCFromHandle(dc)
    copy=original.CreateCompatibleDC()
    bitmap=win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(original,w,h)
    previous=copy.SelectObject(bitmap)
    try:
        require(win32process.GetWindowThreadProcessId(hwnd)[1]==pid,'VENTANA_CAMBIADA')
        # PW_CLIENTONLY | PW_RENDERFULLCONTENT. Never fall back to desktop capture.
        require(ctypes.windll.user32.PrintWindow(ctypes.c_void_p(hwnd),ctypes.c_void_p(copy.GetSafeHdc()),3),'CAPTURA_NO_DISPONIBLE')
        require(win32process.GetWindowThreadProcessId(hwnd)[1]==pid,'VENTANA_CAMBIADA')
        im=Image.frombuffer('RGB',(w,h),bitmap.GetBitmapBits(True),'raw','BGRX',0,1)
        im.thumbnail((1152,720))
        out=io.BytesIO()
        im.save(out,'JPEG',quality=75)
        return out.getvalue()
    finally:
        copy.SelectObject(previous)
        gui.DeleteObject(bitmap.GetHandle())
        copy.DeleteDC()
        if hasattr(original,"Detach"):original.Detach()
        gui.ReleaseDC(hwnd,dc)

def control(hwnd,pid,msg):
    import win32gui as gui,win32process as wp,win32api as api,win32con as win
    require(gui.GetForegroundWindow()==hwnd and wp.GetWindowThreadProcessId(hwnd)[1]==pid,'ENFOCA_EL_JUEGO_EN_PC')
    def inside(child):
        return child and (child==hwnd or gui.IsChild(hwnd,child))
    k=msg.get('key')
    if k in ('click','rightClick'):
        x,y=msg['x'],msg['y']
        require(all(type(t) in (int,float) and 0<=t<1 for t in (x,y)))
        _,_,w,h=gui.GetClientRect(hwnd)
        point=gui.ClientToScreen(hwnd,(int(x*w),int(y*h)))
        target=gui.WindowFromPoint(point)
        require(inside(target),'VENTANA_CUBIERTA')
        a,b=gui.ScreenToClient(target,point)
        pos=api.MAKELONG(a,b)
        down,up,flags=(513,514,1) if k=='click' else (516,517,2)
        gui.PostMessage(target,512,0,pos)
        gui.PostMessage(target,down,flags,pos)
        gui.PostMessage(target,up,0,pos)
    else:
        keys={'up':38,'down':40,'left':37,'right':39,'ok':13,'back':27,'f10':121}
        require(k in keys,'CONTROL_NO_ADMITIDO')
        vk=keys[k];scan=ctypes.windll.user32.MapVirtualKeyW(vk,0)
        class Focus(ctypes.Structure):
            _fields_=[('size',ctypes.c_uint),('flags',ctypes.c_uint),('active',ctypes.c_void_p),
                      ('focus',ctypes.c_void_p),('etc',ctypes.c_void_p*4),('rect',ctypes.c_int*4)]
        info=Focus();info.size=ctypes.sizeof(info)
        ctypes.windll.user32.GetGUIThreadInfo(0,ctypes.byref(info))
        target=info.focus if inside(info.focus) else hwnd
        flags=1|(scan<<16)|(int(37<=vk<=40)<<24)
        gui.PostMessage(target,win.WM_KEYDOWN,vk,flags)
        gui.PostMessage(target,win.WM_KEYUP,vk,ctypes.c_int(flags|0xc0000000).value)

class Game:
    def __init__(self,exe,local,key,confirm):
        self.exe=exe
        self.confirm=confirm
        self.proc=None
        self.tap=None
        self.pcm=deque(maxlen=18)
        self.audio='En espera'
        self.local=local
        self.n=0
        self.revoked=False
        self.demo=exe is None
        if self.demo:
            self.title='Paseo de prueba'
            self.engine='DEMO LOCAL'
            self.child=Path(sys.executable)
            self.folder=local/'practica'
            self.folder.mkdir(exist_ok=True)
            ordinary(self.folder,True)
            if not (self.folder/'slot.json').exists():
                with (self.folder/'slot.json').open('xb') as f:f.write(pack({'step':0}))
            ident={'profile':'demo','id':'practica','engine':'demo'}
            self.edition='1'
        else:
            home,self.rpg,r=verify(exe)
            self.registered=sha(pack(r))
            self.title=exe.parent.name[:80]
            self.engine='TYRANO · IA'
            self.child=home/exe.name
            self.folder=self.rpg/'webview-profile'/'EBWebView'/'Default'/'Local Storage'/'leveldb'
            self.edition=r.get('tyrano_source_sha256') or r['tyrano_assets_sha256']
            ident={'profile':'tyrano-v4','id':sha(os.path.normcase(str(home)).encode()),'engine':16,'port':r['port']}
        self.vault=Vault(self.folder,ident,self.edition,key,self.closed)
    def info(self):
        return dict(title=self.title,pc=socket.gethostname(),engine=self.engine,saves=bool(self.vault))
    def current(self):
        if self.demo:
            if self.proc and self.proc.poll() is None:return self.proc.pid
            return None
        ps=list(processes([self.child]))
        require(len(ps)<2,'SESIONES_MULTIPLES')
        return ps[0].pid if ps else None
    def closed(self):
        require(not self.revoked and not self.current(),'CIERRA_EL_JUEGO')
        if self.demo:return
        require(not list(processes([self.exe])),'CIERRA_EL_JUEGO')
        require(sha(pack(verify(self.exe)[2]))==self.registered,'VOLVER_A_REGISTRAR')
        import win32file,win32con
        for path in (self.rpg/'web-desktop.lock',self.folder/'LOCK'):
            if path.exists():
                ordinary(path)
                try:
                    h=win32file.CreateFile(str(path),win32con.GENERIC_READ,0,None,win32con.OPEN_EXISTING,0,None)
                    h.Close()
                except Exception:raise ValueError('PERFIL_OCUPADO') from None
    def export(self):
        return self.vault.export()
    def restore(self,data):
        def ask(date,old,new):
            extra='\nEdición distinta. No se conoce la compatibilidad.' if old!=new else ''
            return self.confirm('¿Restaurar la copia de '+str(date)[:19]+' UTC en '+self.title+'?'+extra+
                                '\nSe conservará el estado anterior en el equipo.') and not self.revoked
        self.vault.restore(data,ask)
    def start(self):
        require(not self.revoked,'REVOCADO')
        if not self.demo:require(sha(pack(verify(self.exe)[2]))==self.registered,'VOLVER_A_REGISTRAR')
        if self.current():return
        if self.demo:
            args=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('pc.py'))])+['--demo']
        else:
            require(not list(processes([self.exe])),'INICIO_EN_CURSO')
            args=[str(self.exe)]
        require(not self.revoked,'REVOCADO')
        self.proc=subprocess.Popen(args,cwd=self.local if self.demo else self.exe.parent,shell=False)
    def release(self):
        tap,self.tap=self.tap,None
        if tap:
            try:tap.close()
            except Exception:pass
        self.pcm.clear()
        self.audio='En espera'
    def listen(self,pid):
        if self.demo or self.tap or self.audio=='Sin audio de proceso':return
        if not getattr(self,'audio_enabled',False):self.audio='Desactivado';return
        try:
            from proctap import ProcessAudioCapture,STANDARD_SAMPLE_RATE,STANDARD_CHANNELS
            require(STANDARD_SAMPLE_RATE==48000 and STANDARD_CHANNELS==2)
            def callback(buf,_frames):
                if not self.revoked and self.tap is tap:self.pcm.append(pcm16(buf))
            tap=ProcessAudioCapture(pid,on_data=callback)
            self.tap=tap
            self.tap.start()
            self.audio='Captura solicitada'
        except Exception:
            self.release()
            self.audio='Sin audio de proceso'
    def window(self,pid):
        return game_window(pid,'Conectar · Práctica' if self.demo else 'TYRANO · IA Traductora')
    def handle(self,op,msg):
        require(not self.revoked,'REVOCADO')
        if op=='start':
            self.start()
            return {'ok':True}
        if op=='detach':
            self.release()
            return {'ok':True}
        pid=self.current()
        if op=='status':
            info='Juego abierto' if pid else 'Juego cerrado'
            info+='\nTramas enviadas · '+str(self.n)+'\nAudio · '+('Demo sin sonido' if self.demo else self.audio)
            if not self.demo:
                info+='\nOPUS · sin confirmación directa'
                try:
                    live=json.loads(small(self.rpg/'tyrano-live-v1.json',16384))
                    if live['schema']=='ia-tyrano-live-v1':
                        info+='\nÚltimo registro del adaptador'
                        for k in ('dialogs','choices','ready','fallback','failures'):
                            if type(live.get(k)) is int:info+='\n'+k+' · '+str(live[k])
                except Exception:pass
            return {'diag':info}
        require(pid,'ESPERANDO_JUEGO')
        hwnd=self.window(pid)
        if op=='input':
            control(hwnd,pid,msg)
            return {'ok':True}
        if op=='close':
            require(self.confirm('¿Solicitar el cierre normal de '+self.title+'?\nPrimero guarda desde el juego.'),'CANCELADO_EN_PC')
            require(not self.revoked and pid==self.current() and hwnd==self.window(pid),'VENTANA_CAMBIADA')
            import win32gui
            win32gui.PostMessage(hwnd,16,0,0)
            self.release()
            return {'notice':'Cierre solicitado'}
        require(op=='frame')
        raw=frame(hwnd,pid)
        if self.tap and self.audio_pid!=pid:self.release()
        self.audio_pid=pid
        self.listen(pid)
        buf=[]
        while self.pcm:buf.append(self.pcm.popleft())
        if buf:self.audio='PCM del juego'
        self.n+=1
        return {'jpeg':b64(raw),'pcm':b64(b''.join(buf)[-38400:])}
