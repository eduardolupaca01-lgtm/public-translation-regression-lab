"""KIRIKIRI IA V0.1 — native copy for known resources + optional visual OCR."""
import os,sys,ctypes,time,json,hashlib,subprocess,threading
from pathlib import Path
import resources as res
from kag import candidate
import translate as opus
REV='kirikiri-v0.1'
RECEIPT='.ia-kirikiri-install-v1'

def verify(self,root,side):
    rec=root/RECEIPT
    if not res.safe(rec) or not rec.is_file() or rec.stat().st_size>65536:raise ValueError('RECIBO')
    r=json.loads(rec.read_text('utf-8'))
    if r.get('schema')!='ia-kirikiri-install-v1' or r.get('motor')!=24 or r.get('revision')!=REV or r.get('launcher_sha256')!=res.digest(self):raise ValueError('RECIBO_NO_VERIFICADO')
    game=r.get('game','')
    if not isinstance(game,str) or Path(game).name!=game or not game.lower().endswith('.exe') or ':' in game or '/' in game or '\\' in game:raise ValueError('EXE_PATH')
    exe=root/game
    if not res.inside_regular(exe,root) or res.digest(exe)!=r.get('game_sha256'):raise ValueError('EXE_CAMBIO')
    pins=r.get('opus')
    if not isinstance(pins,dict) or 'siglus/IATraductoraSiglus.exe' not in pins or len(pins)<11:raise ValueError('OPUS_PINS')
    engine=side/'engine'
    for n,h in pins.items():
        p=engine/'IATraductoraSiglus.exe' if n=='siglus/IATraductoraSiglus.exe' else engine/n
        if n!='siglus/IATraductoraSiglus.exe' and (not n.startswith(('models/opus_en_es/','models/opus_ja_es/')) or '..' in n.split('/') or '\\' in n or ':' in n):raise ValueError('OPUS_PATH')
        if not res.inside_regular(p,side) or res.digest(p)!=h:raise ValueError('OPUS_HASH')
    return exe,engine/'IATraductoraSiglus.exe'

def lock(root):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE
    h=k.CreateMutexW(None,True,'Local\\IAKirikiri-'+hashlib.sha256(str(root).lower().encode()).hexdigest())
    if not h or ctypes.get_last_error()==183:raise ValueError('SESION_ACTIVA')
    return h

def closed(exe):
    # Read-only enumeration; never kill a running game.
    from ctypes import wintypes as w
    class PE(ctypes.Structure):
        _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',ctypes.c_size_t),('module',w.DWORD),('threads',w.DWORD),('parent',w.DWORD),('priority',w.LONG),('flags',w.DWORD),('exe',w.WCHAR*260)]
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE]
    for fn in (k.Process32FirstW,k.Process32NextW):fn.argtypes=[w.HANDLE,ctypes.POINTER(PE)];fn.restype=w.BOOL
    h=k.CreateToolhelp32Snapshot(2,0)
    if h in (0,ctypes.c_void_p(-1).value):raise ValueError('PROCESS_SNAPSHOT')
    p=PE();p.size=ctypes.sizeof(p)
    try:
        if not k.Process32FirstW(h,ctypes.byref(p)):raise ValueError('PROCESS_LIST')
        while True:
            if p.exe.casefold()==exe.name.casefold():raise ValueError('CIERRA_JUEGO_PRIMERO')
            if not k.Process32NextW(h,ctypes.byref(p)):
                if ctypes.get_last_error()!=18:raise ValueError('PROCESS_LIST')
                break
    finally:k.CloseHandle(h)

def show_error(s):
    ctypes.windll.user32.MessageBoxW(None,str(s),'IA Traductora | KIRIKIRI',0x10)

def main():
    import tkinter as tk
    from hud import HUD
    from visual import Visual
    # Keep Win32 window/capture coordinates physical across DPI.
    try:ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:pass
    self=Path(sys.executable).absolute();root=self.parent;side=root/'IA Traductora'/'.local'/'KIRIKIRI'
    if not all(res.safe(d) and d.is_dir() for d in (root,root/'IA Traductora',side.parent,side)):raise ValueError('DIRECTORIO_NO_VERIFICADO')
    mutex=lock(root);work=None;hud=None;vis=None;tkroot=None;proc=None
    state={'schema':'ia-kirikiri-live-v1','motor':24,'revision':REV}
    def report(**kwargs):
        state.update(kwargs);res.jwrite(side/'diagnostico.json',state)
    try:
        exe,worker=verify(self,root,side);closed(exe)
        report(state='indexando')
        catalog=res.Catalog(root);report(catalog=dict(catalog.stats),signed=catalog.signed)
        work=opus.Work(side,worker)
        # Accept spans already classified by KAG/OCR only; keep OPUS control checks.
        catalog.enqueue(work);work.start()
        tkroot=tk.Tk();tkroot.title('IA Traductora | KIRIKIRI V0.1');tkroot.geometry('610x300');tkroot.configure(bg='#21172d')
        label=tk.Label(tkroot,bg='#21172d',fg='#eadcf2',justify='left',anchor='w',font=('Segoe UI',11),padx=14,pady=8);label.pack(fill='both',expand=True)
        visual=tk.BooleanVar(value=True);lang=tk.StringVar(value='en-US')
        tk.Checkbutton(tkroot,text='OCR visual sobre el juego (F9). Incluye opciones gráficas; experimental.',variable=visual,bg='#21172d',fg='#eadcf2',activebackground='#21172d',activeforeground='white',selectcolor='#402758').pack(anchor='w',padx=12)
        r=tk.Frame(tkroot,bg='#21172d');r.pack(anchor='w',padx=12)
        for name,val in [('OCR inglés','en-US'),('OCR japonés','ja-JP')]:
            tk.Radiobutton(r,text=name,variable=lang,value=val,bg='#21172d',fg='#eadcf2',activebackground='#21172d',selectcolor='#402758').pack(side='left')
        done=[False,False]
        tk.Button(tkroot,text='Jugar con lo listo',command=lambda:done.__setitem__(0,True),bg='#773b9b',fg='white',font=('Segoe UI',10,'bold')).pack(pady=6)
        tkroot.protocol('WM_DELETE_WINDOW',lambda:done.__setitem__(1,True))
        preparation_started=time.monotonic()
        while not any(done):
            c=work.count();s=catalog.stats
            profile='Firmas: solo OCR visual (sin cambios de recursos)' if catalog.signed else ('Copia nativa + OCR opcional' if catalog.scenes else 'Sin guiones verificados: OCR visual')
            label.config(text=f'{profile}\nEscenas: {s.get("escenas",0)} · Fragmentos: {s.get("fragmentos",0)}\nOPUS: {c["opus"]} · Listos: {c["ready"]}/{c["indexed"]} · Rechazos: {c["rejected"]}\nEspera para preparar todos los textos. Puedes jugar con lo listo.\nSi usas copia, las nuevas partidas quedan en ella.')
            tkroot.update()
            if time.monotonic()-preparation_started>=4 and (c['pending']==0 or c['opus'].startswith('worker-error')):break
            time.sleep(.1)
        if done[1]:return
        # If OCR is the only route and disabled, do not present a false translation.
        if not catalog.scenes and not visual.get():raise ValueError('PERFIL_SIN_TRADUCCION_NATIVA_ACTIVA_F9')
        target=exe;cwd=root;native={}
        if catalog.scenes:
            report(state='preparando_copia')
            label.config(text='Preparando copia independiente; los originales no se modifican.\nConserva los archivos de guardado de esta copia.');tkroot.update()
            def progress(i,n):
                label.config(text=f'Copiando juego sin alterar originales: {i}/{n}\nPreparación de textos continúa...');tkroot.update()
            copy=catalog.clone(side,progress)
            native=catalog.prepare(copy,work);target=copy/exe.name;cwd=copy
            if not res.inside_regular(target,copy) or res.digest(target)!=res.digest(exe):raise ValueError('COPIA_EXE')
        use_visual=visual.get();language=lang.get()
        report(state='preparado',native=native,opus=work.count(),visual_enabled=use_visual,copia=(cwd!=root))
        closed(exe);tkroot.withdraw()
        proc=subprocess.Popen([str(target)],cwd=str(cwd))
        hud=HUD()
        try:vis=Visual(tkroot,proc.pid,work,hud,use_visual,language)
        except Exception as e:report(ocr_error=type(e).__name__)
        started=time.monotonic();last=0
        while proc.poll() is None:
            c=work.count()
            if vis:vis.tick()
            info=f'KIRIKIRI V0.1 · OPUS {c["opus"]}\nListos {c["ready"]}/{c["indexed"]} · Pend. {c["pending"]}\nEn recursos {native.get("fragmentos",0)} · Opciones {native.get("opciones",0)}\nOCR F9: {vis.status if vis else "no disponible"}\nOCR escaneos {vis.scans if vis else 0} · visibles {vis.applied if vis else 0}'
            hud.tick(proc.pid,info)
            if time.monotonic()-last>2:
                report(state='jugando',opus=c,ocr={'escaneos':vis.scans,'lineas':vis.recognized,'visibles':vis.applied,'fallos':vis.fails,'estado':vis.status} if vis else {},hud=hud.diagnostics())
                last=time.monotonic()
            tkroot.update();time.sleep(.075)
        report(state='cerrado',opus=work.count())
    except Exception as e:
        report(state='error',reason=type(e).__name__+': '+str(e)[:160]);raise
    finally:
        if vis:
            try:vis.close()
            except Exception:pass
        if hud:hud.close()
        if work:work.close()
        if tkroot:
            try:tkroot.destroy()
            except Exception:pass
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(mutex));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(mutex))

if __name__=='__main__':
    if '--self-test' in sys.argv:
        import tests
        sys.exit(0 if tests.run() else 1)
    try:main()
    except Exception as e:show_error(str(e))
