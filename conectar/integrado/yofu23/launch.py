"""YOFU v1 launcher. All game bytes are read and adapted on the player's PC."""
import ctypes, json, os, re, secrets, subprocess, sys, threading, time, traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from yofu_profile import (Game,REV,EXE_SHA,check,digest,filehash,safe,path_safe,candidate,adapt,html_overlay,inventory)
import translate as opus
RECEIPT=".ia-yofu-install-v1"
SCHEMA="ia-yofu-session-v1"
# Preserve format controls, but translate the visible payload of recognized rich tags.
old_control=opus.CONTROL
rich=re.compile(r"\{(b|sh):([^{}:]+)\}|\{(c|rb):([^{}:]+):([^{}:]+)\}")
def segments(s):
    pos=0
    def generic(v):
        for i,p in enumerate(old_control.split(v)):
            if p:yield (i%2==0,p)
    for m in rich.finditer(s):
        yield from generic(s[pos:m.start()])
        if m.group(1):
            yield False,"{"+m.group(1)+":";yield True,m.group(2);yield False,"}"
        elif m.group(3)=="c":
            yield False,"{c:"+m.group(4)+":";yield True,m.group(5);yield False,"}"
        else:
            yield False,"{rb:";yield True,m.group(4);yield False,":"+m.group(5)+"}"
        pos=m.end()
    yield from generic(s[pos:])
def fragments(s):
    for yes,p in segments(s):
        if yes and candidate(p.strip()):yield p.strip()
def replace(s,lookup):
    out=[]
    for yes,p in segments(s):
        v=p.strip();t=lookup(v) if yes and candidate(v) else None
        # The grammar uses ':' inside tags. Preserve tag topology and markup.
        if t is not None and ("{" in t or "}" in t or "\x00" in t or (":" in t and any(m.group(0).find(v)>=0 for m in rich.finditer(s)))):
            t=None
        out.append(p if t is None else p[:len(p)-len(p.lstrip())]+t+p[len(p.rstrip()):])
    return "".join(out)
opus.visible=candidate;opus.fragments=fragments;opus.replace=replace

def jbytes(x):return json.dumps(x,ensure_ascii=False,separators=(",",":")).encode("utf8")
def jwrite(p,x):opus.atomic(p,jbytes(x))
def regular(p):return safe(p)
def create(p,b):
    with p.open("xb") as f:f.write(b);f.flush();os.fsync(f.fileno())
    check(filehash(p)==digest(b),"YOFU_WRITE_VERIFY")
def closed(exe):
    if os.name!="nt":return
    from ctypes import wintypes as w
    class PE(ctypes.Structure):
        _fields_=[("size",w.DWORD),("usage",w.DWORD),("pid",w.DWORD),("heap",ctypes.c_size_t),("module",w.DWORD),("threads",w.DWORD),("parent",w.DWORD),("priority",w.LONG),("flags",w.DWORD),("name",w.WCHAR*260)]
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateToolhelp32Snapshot.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE]
    for fn in (k.Process32FirstW,k.Process32NextW):fn.argtypes=[w.HANDLE,ctypes.POINTER(PE)]
    h=k.CreateToolhelp32Snapshot(2,0);check(h not in (0,ctypes.c_void_p(-1).value),"YOFU_PROCESS_SNAPSHOT")
    p=PE();p.size=ctypes.sizeof(p)
    try:
        check(k.Process32FirstW(h,ctypes.byref(p)),"YOFU_PROCESS_FIRST")
        while True:
            check(p.name.casefold()!=exe.casefold(),"YOFU_CLOSE_GAME")
            if not k.Process32NextW(h,ctypes.byref(p)):
                check(ctypes.get_last_error()==18,"YOFU_PROCESS_ENUM");break
    finally:k.CloseHandle(h)
def lock(root):
    if os.name!="nt":return None
    from ctypes import wintypes as w
    k=ctypes.WinDLL("kernel32",use_last_error=True);k.CreateMutexW.restype=w.HANDLE;k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR]
    h=k.CreateMutexW(None,True,"Local\\IAYofu-"+digest(str(root).lower().encode()))
    check(h and ctypes.get_last_error()!=183,"YOFU_SESSION_ACTIVE");return h
def verify(root,side,self):
    r=root/RECEIPT
    check(regular(r) and r.stat().st_size<16384,"YOFU_RECEIPT")
    x=json.loads(r.read_text("utf8"))
    check(x.get("schema")==RECEIPT[1:] and x.get("revision")==REV and x.get("launcher_sha256")==filehash(self),"YOFU_RECEIPT_MISMATCH")
    name=x.get("game","");check(isinstance(name,str) and name.lower().endswith(".exe") and Path(name).name==name and "/" not in name and "\\" not in name and ":" not in name,"YOFU_GAME_NAME")
    exe=root/name;check(regular(exe) and exe.stat().st_size==246342656 and x.get("game_sha256")==EXE_SHA,"YOFU_EXE_PROFILE")
    # Installer validates the full game hash, launch verifies the exact pinned ASAR
    # header and the selected presentation bundle; do not hash gigabytes every play.
    pins=x.get("opus",{});check(isinstance(pins,dict) and len(pins)>=11 and "siglus/IATraductoraSiglus.exe" in pins,"YOFU_OPUS_PINS")
    for n,h in pins.items():
        if n=="siglus/IATraductoraSiglus.exe":p=side/"engine"/"IATraductoraSiglus.exe"
        else:
            check(n.startswith(("models/opus_en_es/","models/opus_ja_es/")),"YOFU_OPUS_PATH");p=path_safe(side/"engine",n)
        check(regular(p) and filehash(p)==h,"YOFU_OPUS_HASH")
    return exe,side/"engine"/"IATraductoraSiglus.exe"
class Session:
    def __init__(self,patch,side,guard):
        self.patch=patch;self.journal=side/"session-v1.json";self.guard=guard;self.token=None
    def paths(self,t):
        check(isinstance(t,str) and re.fullmatch("[a-f0-9]{32}",t),"YOFU_SESSION_TOKEN")
        return ("index.html",f"assets/ia-yofu-{t}.js",f"ia-yofu-{t}/runtime.js",f"ia-yofu-{t}/memory.json")
    def recover(self):
        if not self.journal.exists() and not self.journal.is_symlink():return
        self.guard()
        check(regular(self.journal) and self.journal.stat().st_size<16384,"YOFU_SESSION_JOURNAL")
        x=json.loads(self.journal.read_text("utf8"));check(x.get("schema")==SCHEMA,"YOFU_SESSION_SCHEMA")
        t=x.get("token");html,bundle,runtime,mem=self.paths(t);pins=x.get("files")
        check(isinstance(pins,dict) and set(pins)=={html,bundle,runtime},"YOFU_SESSION_FILES")
        for n in (html,bundle,runtime):
            p=path_safe(self.patch,n)
            if p.exists():check(filehash(p)==pins[n],"YOFU_FOREIGN_EDIT")
        m=path_safe(self.patch,mem)
        if m.exists():
            check(m.stat().st_size<64*1024*1024 and json.loads(m.read_text("utf8")).get("session")==t,"YOFU_FOREIGN_MEMORY")
        # Remove published HTML first. Never touch the existing English overlay or ASAR.
        for n in (html,bundle,runtime,mem):
            p=path_safe(self.patch,n)
            if p.exists():p.unlink()
        d=self.patch/f"ia-yofu-{t}"
        if d.exists():
            check(safe(d,"dir"),"YOFU_SESSION_DIR")
            try:d.rmdir()
            except OSError:pass
        self.journal.unlink();self.token=None
    def apply(self,game,t,bundle,runtime,initial):
        self.guard();check(not self.journal.exists() and not self.journal.is_symlink(),"YOFU_SESSION_ACTIVE")
        html,bn,rt,mem=self.paths(t)
        data={html:html_overlay(game.html,t),bn:bundle,rt:runtime}
        for n in (*data,mem):
            p=path_safe(self.patch,n);check(not p.exists() and not p.is_symlink(),"YOFU_FOREIGN_OVERLAY")
        d=self.patch/f"ia-yofu-{t}";check(not d.exists(),"YOFU_SESSION_DIR")
        if not (self.patch/"assets").exists():(self.patch/"assets").mkdir()
        check(safe(self.patch/"assets","dir"),"YOFU_ASSET_PATH")
        create(self.journal,jbytes({"schema":SCHEMA,"token":t,"files":{n:digest(v) for n,v in data.items()}}))
        d.mkdir()
        self.token=t
        create(path_safe(self.patch,bn),data[bn]);create(path_safe(self.patch,rt),data[rt])
        create(path_safe(self.patch,mem),jbytes(initial))
        self.guard();create(path_safe(self.patch,html),data[html])
    def write(self,data):
        t=self.token;check(t and data.get("session")==t,"YOFU_SESSION_STATE")
        p=path_safe(self.patch,self.paths(t)[3])
        check(regular(p),"YOFU_MEMORY_PATH")
        # Same-session ownership check before replacement.
        check(p.stat().st_size<64*1024*1024 and json.loads(p.read_text("utf8")).get("session")==t,"YOFU_MEMORY_OWNER")
        jwrite(p,data)
class Catalog:
    def __init__(self,side,worker,rows,names,counts,token):
        self.work=opus.Work(side,worker);self.rows=dict(rows);self.names=names;self.counts=counts;self.token=token;self.lock=threading.RLock();self.renderer={};self.dynamic=set();self.promoted={}
        for s,rank in sorted(rows.items(),key=lambda a:a[1]):
            if s not in names:self.work.add(s,"inventory",high=rank<=1)
    def visible(self,texts):
        with self.lock:
            for s in reversed(texts):
                if not candidate(s) or s in self.names:continue
                if s not in self.rows:
                    if len(self.dynamic)>=15000:continue
                    self.rows[s]=0;self.dynamic.add(s)
                now=time.monotonic()
                if now-self.promoted.get(s,-100)>3:
                    self.promoted[s]=now;self.work.add(s,"visible",urgent=True)
    def snapshot(self,only=None):
        with self.lock,self.work.lock:
            memory={}
            for s in (self.rows if only is None else only):
                if s in self.names:continue
                fs=list(fragments(s))
                if fs and all(self.work.lookup(f) is not None for f in fs):
                    memory[s]=self.work.complete(s)
            return {"session":self.token,"memory":memory,"stats":{**self.work.count(),"resources":len(self.counts),"candidates":len(self.rows),"dynamic":len(self.dynamic)}}
class Bridge:
    def __init__(self,catalog,token):
        self.catalog=catalog;path="/"+token+"/visible";self.path=path
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def valid(self):return self.path==path and self.headers.get("Origin")=="app://game" and self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"
            def cors(self):
                self.send_header("Access-Control-Allow-Origin","app://game")
                self.send_header("Access-Control-Allow-Methods","POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers","Content-Type")
                self.send_header("Access-Control-Allow-Private-Network","true")
                self.send_header("Cache-Control","no-store")
            def do_OPTIONS(self):
                if not self.valid():self.send_error(403);return
                self.send_response(204);self.cors();self.end_headers()
            def do_POST(self):
                if not self.valid():self.send_error(403);return
                try:
                    n=int(self.headers.get("Content-Length",0));check(0<n<=200000,"YOFU_REQUEST_SIZE")
                    self.connection.settimeout(2)
                    x=json.loads(self.rfile.read(n));texts=x["texts"]
                    check(isinstance(texts,list) and len(texts)<=48 and all(isinstance(s,str) and len(s)<=3500 for s in texts),"YOFU_REQUEST_TEXT")
                    diag=x.get("diag",{});check(isinstance(diag,dict),"YOFU_DIAG")
                    catalog.renderer={k:v for k,v in diag.items() if k in ("visible","applied","pending","hooks","errors") and type(v) is int and 0<=v<1000000}
                    catalog.visible(texts);b=jbytes(catalog.snapshot(texts));self.send_response(200);self.cors();self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
                except (ValueError,KeyError,TypeError,OSError):
                    try:self.send_error(400)
                    except OSError:pass
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler);self.server.daemon_threads=True
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url=f"http://127.0.0.1:{self.server.server_port}"+path
    def close(self):self.server.shutdown();self.server.server_close();self.thread.join(2)
def prepare(cat):
    import tkinter as tk
    root=tk.Tk();root.title("IA Traductora | JAVASCRIPT");root.configure(bg="#21172d");root.geometry("525x205");root.resizable(False,False)
    label=tk.Label(root,bg="#21172d",fg="#eadcf5",justify="left",anchor="w",font=("Segoe UI",11),padx=14,pady=12);label.pack(fill="both",expand=True)
    result=[False,False]
    def play():result[0]=True
    def cancel():result[:]=[True,True]
    tk.Button(root,text="Jugar ahora",command=play,bg="#773b9b",fg="white",relief="flat",font=("Segoe UI",10,"bold")).pack(pady=8)
    root.protocol("WM_DELETE_WINDOW",cancel)
    end=time.monotonic()+15
    try:
        while not result[0] and time.monotonic()<end:
            s=cat.work.count()
            label.configure(text=f"Perfil YOFU · React / Electron\nOPUS: {s['opus']} · Listas: {s['ready']}/{s['indexed']}\nPendientes: {s['pending']} · Memoria: {s['cached']}\nInicio automático en {max(0,int(end-time.monotonic()+.999))} s.\nLa traducción continuará durante la partida.")
            root.update();time.sleep(.12)
    finally:root.destroy()
    return not result[1]
def main():
    self=Path(sys.executable).absolute();root=self.parent;side=root/"IA Traductora"/".local"/"YOFU"
    check(all(safe(p,"dir") for p in (root,side,side.parent,side.parent.parent,side/"engine")),"YOFU_INSTALL_PATH")
    h=lock(root);cat=None;bridge=None;tx=None;proc=None
    try:
        exe,worker=verify(root,side,self);guard=lambda:closed(exe.name);guard()
        game=Game(root);tx=Session(game.patch,side,guard);tx.recover()
        if os.name=="nt" and ctypes.windll.user32.GetAsyncKeyState(0x11)&0x8000:
            subprocess.Popen([str(exe)],cwd=root);return
        bundle=adapt(game.bundle)
        rows,names,counts=inventory(game);token=secrets.token_hex(16)
        cat=Catalog(side,worker,rows,names,counts,token);cat.work.start()
        try:bridge=Bridge(cat,token)
        except OSError:bridge=None
        if not prepare(cat):return
        initial=cat.snapshot();cfg={"session":token,"initial":initial,"memoryUrl":f"app://game/ia-yofu-{token}/memory.json","endpoint":bridge.url if bridge else "","names":sorted(names)}
        runtime=(Path(getattr(sys,"_MEIPASS",Path(__file__).parent))/"runtime.js").read_bytes()
        config=b"globalThis.__iaYofuConfig="+json.dumps(cfg,ensure_ascii=True,separators=(",",":")).encode()+b";\n"
        tx.apply(game,token,bundle,config+runtime,initial)
        guard();proc=subprocess.Popen([str(exe)],cwd=root)
        while proc.poll() is None:
            try:
                data=cat.snapshot();tx.write(data)
                jwrite(side/"diagnostico.json",{"schema":"ia-yofu-live-v1","revision":REV,"profile":"YOFU","language":game.language,"resources":counts,"stats":data["stats"],"renderer":cat.renderer,"overlay":True,"bridge":bool(bridge)})
            except OSError:pass
            time.sleep(1.5)
        jwrite(side/"diagnostico.json",{"schema":"ia-yofu-live-v1","revision":REV,"profile":"YOFU","language":game.language,"resources":counts,"stats":cat.snapshot([])["stats"],"renderer":cat.renderer,"game_exit":proc.returncode})
    finally:
        if bridge:bridge.close()
        if cat:cat.work.close()
        if tx:
            try:
                # Electron children may exit a few moments after the main process.
                until=time.monotonic()+5
                while True:
                    try:tx.recover();break
                    except ValueError as e:
                        if str(e)!="YOFU_CLOSE_GAME" or time.monotonic()>=until:raise
                        time.sleep(.2)
            except Exception:
                if proc is None or proc.poll() is not None:raise
        if h:
            k=ctypes.WinDLL("kernel32");k.ReleaseMutex.argtypes=[ctypes.c_void_p];k.CloseHandle.argtypes=[ctypes.c_void_p];k.ReleaseMutex(h);k.CloseHandle(h)
def selftest():
    runtime=Path(getattr(sys,"_MEIPASS",Path(__file__).parent))/"runtime.js"
    check(runtime.is_file() and b"__iaYofu" in runtime.read_bytes() and b"IA Traductora | JAVASCRIPT | F10" in runtime.read_bytes(),"YOFU_SELF_TEST_RUNTIME")
    check(list(fragments("A {b:word} {c:red:phrase}"))==["A","word","phrase"],"YOFU_MARKUP")
if __name__=="__main__":
    if "--self-test" in sys.argv:selftest();sys.exit(0)
    try:main()
    except Exception as e:
        code=str(e) if isinstance(e,ValueError) and re.fullmatch(r"YOFU_[A-Z0-9_]+",str(e)) else type(e).__name__
        if os.name=="nt":ctypes.windll.user32.MessageBoxW(None,"No se pudo iniciar YOFU. "+code+"\nSe conservaron los archivos originales. Cierra el juego y revisa la instalación.","IA Traductora | JAVASCRIPT",0x10)
        sys.exit(1)
