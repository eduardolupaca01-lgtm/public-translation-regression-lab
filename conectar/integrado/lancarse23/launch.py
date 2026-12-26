"""Lancarse V0.2. Bounded preparation and verified MTBL lookup substitution."""
import sys,os,ctypes,time,json,subprocess,traceback
from pathlib import Path
from lpkg import Game,Index,TableBundle,PARTS,PINS,SIZES,CONTROL,candidate,regular,dir_safe,atomic,digest,file_digest,require
import translate as opus
opus.CONTROL=CONTROL
opus.visible=candidate
REV="lancarse-v0.2"
RECEIPT=".ia-lancarse-install-v2"
def message(s):
    ctypes.windll.user32.MessageBoxW(None,str(s),"IA Traductora | LANCARSE",0x10)
def closed():
    from ctypes import wintypes as w
    class PE(ctypes.Structure):
        _fields_=[("size",w.DWORD),("usage",w.DWORD),("pid",w.DWORD),("heap",ctypes.c_size_t),("module",w.DWORD),("threads",w.DWORD),("parent",w.DWORD),("priority",w.LONG),("flags",w.DWORD),("exe",w.WCHAR*260)]
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateToolhelp32Snapshot.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE]
    for fn in (k.Process32FirstW,k.Process32NextW):fn.argtypes=[w.HANDLE,ctypes.POINTER(PE)]
    h=k.CreateToolhelp32Snapshot(2,0);require(h not in (0,ctypes.c_void_p(-1).value),"PROCESS_SNAPSHOT")
    p=PE();p.size=ctypes.sizeof(p)
    try:
        require(k.Process32FirstW(h,ctypes.byref(p)),"PROCESS_FIRST")
        while True:
            require(p.exe.lower()!="mt.exe","CLOSE_MT_FIRST")
            if not k.Process32NextW(h,ctypes.byref(p)):
                require(ctypes.get_last_error()==18,"PROCESS_ENUM");break
    finally:k.CloseHandle(h)
def lock(root):
    from ctypes import wintypes as w
    k=ctypes.WinDLL("kernel32",use_last_error=True);k.CreateMutexW.restype=w.HANDLE;k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CloseHandle.argtypes=[w.HANDLE]
    h=k.CreateMutexW(None,True,"Local\\IALancarse-"+digest(str(root).lower().encode()))
    require(h and ctypes.get_last_error()!=183,"SESSION_ACTIVE")
    return h
def jwrite(p,x):atomic(p,json.dumps(x,ensure_ascii=False,separators=(",",":")).encode())
def verify(self,root,side):
    r=root/RECEIPT;require(regular(r) and r.stat().st_size<8192,"RECEIPT")
    x=json.loads(r.read_text("utf8"))
    require(x.get("schema")==RECEIPT[1:] and x.get("motor")==23 and x.get("revision")==REV and x.get("launcher_sha256")==file_digest(self),"RECEIPT_MISMATCH")
    pins=x.get("opus",{});require(isinstance(pins,dict) and "siglus/IATraductoraSiglus.exe" in pins and len(pins)>=11,"OPUS_PINS")
    for n,h in pins.items():
        if n=="siglus/IATraductoraSiglus.exe":p=side/"engine"/"IATraductoraSiglus.exe"
        else:
            require(n.startswith(("models/opus_en_es/","models/opus_ja_es/")) and ".." not in n.split("/") and "\\" not in n and ":" not in n,"OPUS_PATH")
            p=side/"engine"/n
        require(regular(p) and file_digest(p)==h,"OPUS_HASH")
    return side/"engine"/"IATraductoraSiglus.exe"
class Transaction:
    def __init__(self,root,side,guard=closed):
        self.root=root;self.side=side;self.guard=guard;self.journal=side/"session-v1.json"
    def backup(self,n):return self.side/("original-"+Path(n).name+".bak")
    def recover(self):
        if not self.journal.exists() and not self.journal.is_symlink():return
        self.guard();require(regular(self.journal) and self.journal.stat().st_size<65536,"SESSION_JOURNAL")
        x=json.loads(self.journal.read_text("utf8"));require(x.get("schema")=="lancarse-session-v1","SESSION_SCHEMA")
        files=x.get("files");require(isinstance(files,dict) and set(files)<=set(PINS)-{"MT.exe"},"SESSION_PATH")
        # Pre-validate everything before any restoration. Never overwrite foreign edits.
        for n,h in files.items():
            p=self.root/n;b=self.backup(n)
            require(regular(b) and file_digest(b)==PINS[n],"BACKUP_ORIGINAL_HASH")
            require(regular(p) and file_digest(p) in (PINS[n],h),"EXTERNAL_CHANGE_"+p.name)
        for n in sorted(files,key=lambda s:s.endswith("data.lpkg")):
            self.guard();p=self.root/n
            if file_digest(p)!=PINS[n]:atomic(p,self.backup(n).read_bytes())
            require(file_digest(p)==PINS[n],"RESTORE_HASH")
        self.journal.unlink()
    def apply(self,patch):
        if not patch:return
        self.guard();require(not self.journal.exists(),"SESSION_ALREADY_EXISTS")
        require(set(patch)<=set(PINS)-{"MT.exe"} and "app/data.lpkg" in patch,"PATCH_PATH")
        for n,b in patch.items():
            p=self.root/n;backup=self.backup(n)
            require(regular(p) and file_digest(p)==PINS[n],"SOURCE_CHANGED")
            if backup.exists() or backup.is_symlink():require(regular(backup) and file_digest(backup)==PINS[n],"FOREIGN_BACKUP")
            else:
                with backup.open("xb") as f:f.write(p.read_bytes());f.flush();os.fsync(f.fileno())
            require(file_digest(backup)==PINS[n],"BACKUP_HASH")
        jwrite(self.journal,{"schema":"lancarse-session-v1","files":{n:digest(b) for n,b in patch.items()}})
        for n in sorted(patch,key=lambda s:s.endswith("data.lpkg")):
            self.guard();require(file_digest(self.root/n)==PINS[n],"SOURCE_CHANGED")
            atomic(self.root/n,patch[n]);require(file_digest(self.root/n)==digest(patch[n]),"PATCH_HASH")
def prepare(root,work,rows):
    import tkinter as tk
    root.title("IA Traductora | LANCARSE");root.configure(bg="#21172d");root.geometry("530x215");root.resizable(False,False)
    label=tk.Label(root,bg="#21172d",fg="#e9d9f6",justify="left",anchor="w",font=("Segoe UI",11),padx=14,pady=8);label.pack(fill="both",expand=True)
    choice=tk.BooleanVar(root,value=False);cb=tk.Checkbutton(root,text="Probar tildes y ñ (fuente nativa todavía sin verificar)",variable=choice,bg="#21172d",fg="#e9d9f6",activebackground="#21172d",activeforeground="white",selectcolor="#402758");cb.pack(anchor="w",padx=14)
    done=[False,False]
    def play():done[0]=True
    def cancel():done[0]=True;done[1]=True
    btn=tk.Button(root,text="Jugar ahora",command=play,bg="#773b9b",fg="white",relief="flat",font=("Segoe UI",10,"bold"));btn.pack(pady=8)
    root.protocol("WM_DELETE_WINDOW",cancel);root.deiconify()
    deadline=time.monotonic()+15
    while not done[0] and time.monotonic()<deadline:
        remaining=max(0,int(deadline-time.monotonic()+.999))
        c=work.count();label.config(text=f"Motor 23 · LPKG / MTBL · {rows} filas candidatas\nOPUS: {c['opus']} · Listas: {c['ready']}/{c['indexed']}\nPendientes: {c['pending']} · Rechazos: {c['rejected']}\nInicio automático en {remaining} s.\nLa traducción continúa durante la partida.")
        root.update()
        if c["pending"]==0 or c["opus"].startswith("worker-error"):btn.config(text="Entrar al juego")
        time.sleep(.15)
    root.withdraw();return not done[1],choice.get()
class HUD:
    def __init__(self,root):
        import tkinter as tk
        from ctypes import wintypes as w
        self.u=ctypes.windll.user32;u=self.u;self.w=w
        self.root=root;self.win=tk.Toplevel(root);self.win.withdraw();self.win.overrideredirect(True);self.win.attributes("-topmost",True)
        self.label=tk.Label(self.win,text="IA Traductora | LANCARSE | F10",font=("Segoe UI",10),bg="#30203e",fg="#e2c8f7",padx=9,pady=3);self.label.pack()
        self.detail=tk.Label(self.win,font=("Segoe UI",10),bg="#21172d",fg="#e8dcef",padx=9,pady=5,justify="left",anchor="w")
        self.win.update_idletasks();u.GetParent.argtypes=[w.HWND];u.GetParent.restype=w.HWND
        self.frame=u.GetParent(self.win.winfo_id()) or self.win.winfo_id()
        u.GetWindowLongW.argtypes=[w.HWND,ctypes.c_int];u.SetWindowLongW.argtypes=[w.HWND,ctypes.c_int,ctypes.c_long]
        u.SetWindowLongW(self.frame,-20,u.GetWindowLongW(self.frame,-20)|0x08000000|0x20|0x80)
        u.GetForegroundWindow.restype=w.HWND;u.GetWindowThreadProcessId.argtypes=[w.HWND,ctypes.POINTER(w.DWORD)]
        u.GetClientRect.argtypes=[w.HWND,ctypes.POINTER(w.RECT)];u.ClientToScreen.argtypes=[w.HWND,ctypes.POINTER(w.POINT)]
        u.SetWindowPos.argtypes=[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
        u.IsWindowVisible.argtypes=[w.HWND];u.IsIconic.argtypes=[w.HWND]
        self.held=False;self.expanded=False;self.shown=False
        self.cbtype=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        u.EnumWindows.argtypes=[self.cbtype,w.LPARAM]
    def game_window(self,pid):
        u=self.u;w=self.w;found=[]
        @self.cbtype
        def visit(h,lparam):
            p=w.DWORD();u.GetWindowThreadProcessId(h,ctypes.byref(p))
            if p.value==pid and u.IsWindowVisible(h) and not u.IsIconic(h):
                r=w.RECT()
                if u.GetClientRect(h,ctypes.byref(r)) and r.right>=200 and r.bottom>=120:found.append((r.right*r.bottom,h))
            return True
        u.EnumWindows(visit,0)
        return max(found)[1] if found else None
    def tick(self,pid,info):
        u=self.u;w=self.w;h=self.game_window(pid);fg=u.GetForegroundWindow();p=w.DWORD()
        if fg:u.GetWindowThreadProcessId(fg,ctypes.byref(p))
        pressed=bool(u.GetAsyncKeyState(0x79)&0x8000)
        if not h or (p.value!=pid and fg!=self.frame):
            if self.shown:self.win.withdraw();self.shown=False
            self.held=pressed;return bool(h)
        if pressed and not self.held:
            self.expanded=not self.expanded
            if self.expanded:self.detail.pack(fill="both")
            else:self.detail.pack_forget()
        self.held=pressed;self.detail.config(text=info);self.win.update_idletasks()
        r=w.RECT()
        if not u.GetClientRect(h,ctypes.byref(r)):return bool(h)
        pt=w.POINT(r.right,r.top);u.ClientToScreen(h,ctypes.byref(pt))
        a,b=self.win.winfo_reqwidth(),self.win.winfo_reqheight()
        if not self.shown:self.win.deiconify();self.win.update_idletasks()
        u.SetWindowPos(self.frame,w.HWND(-1),pt.x-a-6,pt.y+6,a,b,0x10|0x40);self.shown=True
        return True
def main():
    import tkinter as tk
    from live import Catalog,Remote,processes,HEADER,SLOT_BYTES
    self=Path(sys.executable).absolute();root=self.parent;side=root/"IA Traductora"/".local"/"LANCARSE"
    require(all(dir_safe(p) for p in (root,root/"app",root/"IA Traductora",side.parent,side)),"PROFILE_DIR")
    h=lock(root);work=None;proc=None;tkroot=None;tx=Transaction(root,side)
    status=lambda **v:jwrite(side/"diagnostico.json",{"schema":"ia-lancarse-live-v1","motor":23,"revision":REV,**v})
    try:
        closed();worker=verify(self,root,side);tx.recover();g=Game(root);exe=root/"MT.exe"
        if ctypes.windll.user32.GetAsyncKeyState(0x11)&0x8000:
            subprocess.Popen([str(exe)],cwd=root);return
        work=opus.Work(side,worker);rows=list(g.texts())
        priority={r.key for r in g.index.rows if r.part in (11,16)}
        for k,i,o,s in rows:work.add(s,f"{k:016x}/{i}/{o}",high=k in priority)
        work.start();tkroot=tk.Tk();tkroot.withdraw()
        play,unicode_mode=prepare(tkroot,work,len(rows))
        if not play:return
        def memory():
            with work.lock:return dict(work.mem),dict(work.rejected)
        cat=Catalog(rows);hook_error="";window_observed=False;calls=0;relaunches=0;last_seen_pid=None
        base={"resources":len(g.index.rows),"bundles":len(g.bundles),"candidates":len(rows),"unicode":unicode_mode,"preparation_max_seconds":15,"original_packages_unchanged":True}
        def record(state,**kw):
            status(**base,state=state,pid=proc.pid if proc else None,hooks=2 if proc and proc.installed else 0,hook_error=hook_error,window_observed=window_observed,lookup_calls=calls,visible_sources=len(cat.seen),applied=len(cat.applied),published=len(cat.ready),relaunches=relaunches,**work.count(),**kw)
        record("launching")
        proc=Remote.launch(exe)
        try:proc.install(cat,*memory(),unicode_mode)
        except Exception as e:
            hook_error=str(e)[:140];proc.close();proc=Remote.launch(exe);cat=Catalog(rows)
        proc.start();record("starting-game")
        hud=HUD(tkroot);last_write=0;last_generation=None
        while True:
            code=proc.poll()
            if code is not None:
                if window_observed or code!=0 or relaunches>=2:break
                # Steam may legitimately restart the executable; observe only
                # its exact authorized path. Never alter Steam or its checks.
                oldpid=proc.pid;proc.close();proc=None;record("waiting-for-game-relaunch",exit_code=code)
                until=time.monotonic()+20
                while time.monotonic()<until and proc is None:
                    for pid in processes(exe):
                        if pid==oldpid:continue
                        try:proc=Remote.attach(exe,pid)
                        except Exception:continue
                        break
                    if proc is None:tkroot.update();time.sleep(.25)
                if proc is None:break
                relaunches+=1;cat=Catalog(rows);calls=0;last_generation=None
                try:proc.install(cat,*memory(),unicode_mode);hook_error=""
                except Exception as e:hook_error=str(e)[:140]
                record("game-relaunched")
            q=work.count()
            if proc.installed:
                try:
                    generation=(q["ready"],q["rejected"],q["new"])
                    if generation!=last_generation:
                        cat.refresh(proc,*memory(),unicode_mode);last_generation=generation
                    calls,seen=cat.observations(proc.read(proc.data,HEADER+SLOT_BYTES))
                    for source in seen:work.add(source,"runtime-mtbl",high=True,urgent=True)
                except (ValueError,OSError) as e:
                    hook_error=str(e)[:140]
                    if proc.poll() is not None:continue
            info=f"Lancarse V0.2 · OPUS {q['opus']}\nHooks nativos: {2 if proc.installed else 0}/2 · Consultas: {calls}\nTextos vistos: {len(cat.seen)} · Aplicados: {len(cat.applied)}\nTraducciones disponibles: {len(cat.ready)}\nListas: {q['ready']}/{q['indexed']} · Pendientes: {q['pending']}\nRechazos: {q['rejected']} · {'Unicode' if unicode_mode else 'Latin basico'}"
            if hook_error:info+="\nAdaptador: "+hook_error[:70]
            window_observed=hud.tick(proc.pid,info) or window_observed
            if time.monotonic()-last_write>=1.0:
                record("running" if window_observed else "starting-game");last_write=time.monotonic()
            tkroot.update();time.sleep(.25)
        record("game-closed" if window_observed else "game-window-not-observed",exit_code=code)
        if not window_observed:
            message("MT.exe terminó sin abrir una ventana de juego. Abre Steam e inicia el juego normalmente para verificar su arranque; después vuelve a probar Lancarse IA.exe. No se han alterado los paquetes originales. Revisa IA Traductora/.local/LANCARSE/diagnostico.json.")
    finally:
        if work:work.close()
        if proc:proc.close()
        if tkroot:tkroot.destroy()
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(h))
if __name__=="__main__":
    if "--self-test" in sys.argv:
        from tests import self_test
        from test_live import self_test as live_test
        self_test();live_test()
    else:
        try:main()
        except Exception as e:
            message(f"No se pudo iniciar la sesión. Cierra MT.exe y vuelve a iniciar Lancarse IA.exe.\n{type(e).__name__}: {str(e)[:240]}")
            sys.exit(1)
