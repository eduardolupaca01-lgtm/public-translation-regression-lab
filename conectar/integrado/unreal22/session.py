"""Owned-only session files, crash recovery, runtime messages and Win32 HUD."""
from pathlib import Path
from hashlib import sha256
from threading import Thread,Event
import json,os,time,sys,ctypes,zipfile,subprocess,tempfile
from translate import atomic,visible,fragments
from resources import digest

PATCH_NAME="pakchunk99-Windows_IA_P.pak"
OWNED_RUNTIME=("dwmapi.dll","UE4SS.dll","UE4SS-settings.ini","Mods/mods.txt","Mods/IATraductoraUnreal/Scripts/main.lua")
def regular(path):
    return path.is_file() and not path.is_symlink()
def clean_path(p):
    p=Path(p)
    return not p.is_symlink() and not (getattr(p.lstat(),"st_file_attributes",0)&0x400) if p.exists() else True

class Owned:
    def __init__(self,side,exe,paks):
        self.side=Path(side);self.exe=Path(exe);self.paks=Path(paks)
        self.path=side/"session-owned.json";self.files={}
        if self.path.exists():
            if not regular(self.path) or self.path.stat().st_size>65536:raise ValueError("SESSION_RECEIPT_INVALID")
            x=json.loads(self.path.read_text("utf8"))
            if x.get("schema")!="ia-unreal-owned-v1":raise ValueError("SESSION_RECEIPT_INVALID")
            self.files=x["files"]
            if not isinstance(self.files,dict) or not set(self.files)<=set(OWNED_RUNTIME)|{PATCH_NAME} or any(not isinstance(h,str) or len(h)!=64 for h in self.files.values()):raise ValueError("SESSION_RECEIPT_INVALID")
    def target(self,n):
        return self.paks/n if n==PATCH_NAME else self.exe.parent/n
    def save(self):atomic(self.path,json.dumps({"schema":"ia-unreal-owned-v1","files":self.files}).encode())
    def create(self,n,raw):
        p=self.target(n)
        if p.exists() or p.is_symlink():raise ValueError("FOREIGN_FILE:"+n)
        if not all(clean_path(q) for q in (p.parent,*p.parents)):raise ValueError("REPARSE_PATH")
        p.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=".ia-unreal-",suffix=".tmp",dir=p.parent)
        try:
            with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
            self.files[n]=sha256(raw).hexdigest();self.save()
            try:os.link(tmp,p)
            except Exception:
                self.files.pop(n,None);self.save();raise
            if digest(p)!=self.files[n]:raise ValueError("OWNED_FILE_VERIFY")
        finally:os.unlink(tmp)
    def cleanup(self):
        blocked=[]
        owned_mods=any(n.startswith("Mods/") for n in self.files)
        for n,h in list(self.files.items()):
            p=self.target(n)
            if p.exists() or p.is_symlink():
                if not regular(p) or not all(clean_path(q) for q in (p,*p.parents)) or digest(p)!=h:blocked.append(n);continue
                p.unlink()
            self.files.pop(n);self.save()
        for d in (("Mods/IATraductoraUnreal/Scripts","Mods/IATraductoraUnreal","Mods") if owned_mods else ()):
            try:(self.exe.parent/d).rmdir()
            except OSError:pass
        if blocked:raise ValueError("FOREIGN_MODIFIED_OWNED:"+",".join(blocked))
        if not self.files and self.path.exists():self.path.unlink()
    def runtime(self,bundle):
        # Never replace another mod installation. The proxy is deployed last.
        foreign=[n for n in ("dwmapi.dll","UE4SS.dll","UE4SS-settings.ini","Mods","ue4ss","override.txt") if (self.exe.parent/n).exists()]
        if foreign:return "foreign-loader-preserved:"+",".join(foreign)
        with zipfile.ZipFile(bundle/"ue4ss_payload.zip") as z:
            data={n:z.read(n) for n in ("UE4SS.dll","dwmapi.dll","UE4SS-settings.ini")}
        data["Mods/mods.txt"]=b"IATraductoraUnreal : 1\n"
        data["Mods/IATraductoraUnreal/Scripts/main.lua"]=(bundle/"bridge.lua").read_bytes()
        for n in ("UE4SS.dll","UE4SS-settings.ini","Mods/mods.txt","Mods/IATraductoraUnreal/Scripts/main.lua","dwmapi.dll"):
            self.create(n,data[n])
        return "candidate-installed"

def processes():
    if os.name!="nt":return []
    from ctypes import wintypes as w
    class PE(ctypes.Structure):
        _fields_=[("dwSize",w.DWORD),("cntUsage",w.DWORD),("pid",w.DWORD),("heap",ctypes.c_size_t),("module",w.DWORD),("threads",w.DWORD),("parent",w.DWORD),("pri",w.LONG),("flags",w.DWORD),("exe",w.WCHAR*260)]
    k=ctypes.WinDLL("kernel32",use_last_error=True);k.CreateToolhelp32Snapshot.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE]
    h=k.CreateToolhelp32Snapshot(2,0)
    if h in (0,ctypes.c_void_p(-1).value):raise OSError("PROCESS_SNAPSHOT")
    k.Process32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(PE)];k.Process32NextW.argtypes=k.Process32FirstW.argtypes
    out=[];e=PE();e.dwSize=ctypes.sizeof(e)
    try:
        ok=k.Process32FirstW(h,ctypes.byref(e))
        if not ok:raise OSError("PROCESS_FIRST")
        while ok:out.append((e.pid,e.exe.lower()));ok=k.Process32NextW(h,ctypes.byref(e))
        return out
    finally:k.CloseHandle(h)
def game_closed():
    if any(n=="goblinslayernf.exe" for _,n in processes()):raise ValueError("CLOSE_GAME_FIRST")

def runtime_mode(previous,static=False,ui_only=False,retry=False):
    """Escalate only after a failure of this revision, not of the old V0.2."""
    if static:return "static"
    if ui_only:return "umg-only"
    if retry:return "adv"
    if previous.get("revision")!="unreal-v0.4":return "adv"
    last=previous.get("runtime_mode")
    if previous.get("state")=="game-error":
        if last=="umg-only" or previous.get("runtime")!="boot-observed":return "static"
        if last=="adv":return "umg-only"
        return "static"
    if last=="umg-only":return "umg-only"
    if last=="static" and previous.get("runtime")=="static-crash-recovery":return "static"
    return "adv"

def previous_status(side):
    p=Path(side)/"diagnostico.json"
    try:
        if regular(p) and p.stat().st_size<65536:
            data=json.loads(p.read_text("utf8"))
            if isinstance(data,dict):return data
    except (OSError,ValueError):pass
    return {}

def runtime_failure(log,activity):
    if "data pointer is nullptr" in log and "LoadMessageData" in log:
        return "UE4SS_NULL_OUT_PARAM_LOADMESSAGEDATA"
    if "data pointer is nullptr" in log:return "UE4SS_NULL_REFLECTED_PARAMETER"
    if activity.startswith(("talk:","row:")) and not activity.endswith(":complete"):
        return "ADV_NATIVE_OPERATION_INTERRUPTED"
    return "NATIVE_EXIT_REQUIRES_TRACE"

class RuntimeBridge:
    def __init__(self,directory,work,stop,dialogues=None):
        self.path=Path(directory);self.path.mkdir(exist_ok=False);self.work=work;self.stop=stop
        self.dialogues=dialogues;self.seen={};self.sent={};self.published_scenes=set();self.pos=0
        self.applied=0;self.captured=0;self.errors=0;self.dialogue_captures=0;self.dialogue_applied=0
        self.hooks=0;self.loads=0;self.talks=0;self.parses=0;self.rows=0;self.active_scene="";self.bridge_errors=0;self.activity=""
        self.sweeps=self.scanned=self.array_rows=self.array_ready=self.array_missing=self.anchors=0;self.reported_row=-1;self.scene_changes=0
    def activate(self,path,offset=0):
        if path and self.dialogues and path!=self.active_scene:
            prior=self.dialogues.prioritize_active(self.work,path,offset)
            if prior:
                self.active_scene=prior;self.scene_changes+=1
    def _requests(self):
        request=self.path/"requests.tsv"
        if not request.exists() or request.stat().st_size>=64*1024*1024:return
        urgent=[]
        with request.open("rb") as f:
            f.seek(self.pos)
            for _ in range(1000):
                line=f.readline(60000)
                if not line.endswith(b"\n"):break
                self.pos=f.tell()
                try:
                    raw=line.strip().decode("ascii")
                    kind,h=raw.split("\t",1) if "\t" in raw else ("U",raw)
                    s=bytes.fromhex(h).decode("utf8")
                except (ValueError,UnicodeError):continue
                if kind=="S" and self.dialogues:
                    from dialogues import scene_name
                    name=scene_name(s)
                    if name and s.lower().endswith(".sc"):
                        name=name[:-4]+"_en.tab" if name[:-4]+"_en.tab" in self.dialogues.scenes else name
                    pair=self.dialogues.scenes.get(name)
                    if pair:self.activate(pair[0])
                    continue
                if kind=="A" and self.dialogues:
                    loc=self.dialogues.locate(s)
                    if loc:self.activate(*loc)
                    continue
                if kind not in ("D","U") or not s or len(s)>14000:continue
                old=self.seen.get(s)
                if old=="D" or old==kind or len(self.seen)>=30000:continue
                self.seen[s]=kind
                if kind=="D" and self.dialogues:
                    loc=self.dialogues.locate(s)
                    if loc:self.activate(*loc)
                urgent.append((kind,s))
        # appendleft is LIFO; reverse the received order so the current
        # row, rather than the final requested row, is translated first.
        for kind,s in reversed(urgent):
            self.work.add(s,"runtime/ADV" if kind=="D" else "runtime/UMG",True,urgent=True)
    def publish(self):
        from dialogues import variants
        answer=self.path/"answers.tsv";records={};completed=set()
        def add(s,t):
            if s!=t and s not in self.sent and s not in records and len(s.encode("utf8"))<=28000 and len(t.encode("utf8"))<=28000:
                records[s]=t
        # The visible message is first. An entire source slot is published
        # only when all of its translatable fragments are available.
        for s in list(self.seen):
            if s in self.sent:continue
            t=self.work.complete(s)
            if t!=s:
                for a,b in variants(s,t).items():add(a,b)
        if self.dialogues:
            with self.work.lock:
                ready=set(self.work.mem)
            for s in self.dialogues.surfaces:
                if s in self.published_scenes or not all(k in ready for k in self.dialogues.dependencies[s]):continue
                t=self.work.complete(s)
                completed.add(s)
                if t!=s:
                    for a,b in variants(s,t).items():add(a,b)
        with self.work.lock:sources=list(self.work.tasks.values())
        for s in sources:
            if s in self.sent:continue
            t=self.work.lookup(s)
            if t is not None:add(s,t)
        if records:
            rows=[s.encode().hex()+"\t"+t.encode().hex()+"\tEND\n" for s,t in records.items()]
            with answer.open("ab") as f:f.write("".join(rows).encode("ascii"));f.flush()
            self.sent.update(records)
        self.published_scenes.update(completed)
        return len(records)
    def run(self):
        while not self.stop.is_set():
            try:
                self._requests()
                self.publish()
                self.read_activity()
                stat=self.path/"runtime-state.txt"
                if stat.exists():
                    try:
                        nums=list(map(int,stat.read_text().strip().split(",")))
                        if len(nums) in (10,17):
                            (self.captured,self.applied,self.errors,self.dialogue_captures,self.dialogue_applied,
                             self.hooks,self.loads,self.talks,self.parses,self.rows)=nums[:10]
                            if len(nums)==17:
                                (self.sweeps,self.scanned,self.array_rows,self.reported_row,self.array_ready,self.array_missing,self.anchors)=nums[10:]
                        elif len(nums)==3:self.captured,self.applied,self.errors=nums
                    except ValueError:pass
            except Exception:self.bridge_errors+=1
            self.stop.wait(.35)
    def read_activity(self):
        f=self.path/"runtime-activity.txt"
        if f.exists():
            try:
                s=f.read_text("ascii").strip()
                if len(s)<100 and s.startswith(("talk:","row:","register:")):self.activity=s
            except (OSError,UnicodeError):pass
    def ready(self):return (self.path/"runtime-boot.txt").exists()
    def metrics(self):
        ready,total=self.dialogues.scene_status(self.work,self.active_scene) if self.dialogues else (0,0)
        return {"scene_ready":ready,"scene_total":total,"scene_changes":self.scene_changes,
                "adv_sweeps":self.sweeps,"adv_rows_scanned":self.scanned,
                "adv_array_rows":self.array_rows,"adv_reported_row":self.reported_row,
                "adv_array_ready":self.array_ready,"adv_array_missing":self.array_missing,"adv_anchors":self.anchors,
                "dialogue_captures":self.dialogue_captures,"dialogue_applied":self.dialogue_applied,
                "dialogue_hooks":self.hooks,"load_calls":self.loads,"talk_calls":self.talks,
                "parse_calls":self.parses,"row_calls":self.rows,"active_scene":self.active_scene,
                "dialogue_maps":len(self.published_scenes),"runtime_maps":len(self.sent),"bridge_errors":self.bridge_errors,"last_native_activity":self.activity}

def message(t):
    if os.name=="nt":ctypes.windll.user32.MessageBoxW(None,str(t),"IA Traductora | UNREAL",0x40)

def hwnd_for(pid):
    from ctypes import wintypes as w
    u=ctypes.windll.user32
    u.GetForegroundWindow.restype=w.HWND;u.GetWindowThreadProcessId.argtypes=[w.HWND,ctypes.POINTER(w.DWORD)]
    h=u.GetForegroundWindow()
    p=w.DWORD();u.GetWindowThreadProcessId(h,ctypes.byref(p))
    return h if p.value==pid else None

class HUD:
    def __init__(self,root):
        import tkinter as tk
        self.tk=tk;self.root=root;self.root.withdraw();self.badge=tk.Toplevel(root);self.badge.withdraw();self.badge.overrideredirect(True);self.badge.attributes("-topmost",True)
        self.label=tk.Label(self.badge,text="IA Traductora | UNREAL | F10",font=("Segoe UI",10),fg="#e2c8f7",bg="#30203e",padx=9,pady=4);self.label.pack()
        self.details=tk.Label(self.badge,text="",font=("Segoe UI",10),fg="#e8dcef",bg="#21172d",padx=9,pady=6,justify="left",anchor="w")
        self.expanded=False;self.held=False;self.shown=False
        self.badge.update_idletasks()
        u=ctypes.windll.user32;u.GetParent.restype=ctypes.c_void_p;u.GetParent.argtypes=[ctypes.c_void_p]
        frame=u.GetParent(self.badge.winfo_id()) or self.badge.winfo_id();self.frame=frame
        u.GetWindowLongW.argtypes=[ctypes.c_void_p,ctypes.c_int];u.SetWindowLongW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_long]
        old=u.GetWindowLongW(frame,-20);u.SetWindowLongW(frame,-20,old|0x08000000|0x20|0x80)
    def tick(self,pid,info):
        from ctypes import wintypes as w
        u=ctypes.windll.user32
        h=hwnd_for(pid);pressed=bool(u.GetAsyncKeyState(0x79)&0x8000)
        if h and pressed and not self.held:
            self.expanded=not self.expanded
            if self.expanded:self.details.pack(fill="both")
            else:self.details.pack_forget()
        self.held=pressed
        if not h:
            if self.shown:self.badge.withdraw();self.shown=False
            return
        self.details.config(text=info);self.badge.update_idletasks()
        r=w.RECT();u.GetClientRect.argtypes=[w.HWND,ctypes.POINTER(w.RECT)];u.GetClientRect(h,ctypes.byref(r))
        p=w.POINT(r.right,r.top);u.ClientToScreen.argtypes=[w.HWND,ctypes.POINTER(w.POINT)];u.ClientToScreen(h,ctypes.byref(p))
        width=self.badge.winfo_reqwidth();height=self.badge.winfo_reqheight()
        u.SetWindowPos.argtypes=[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
        if not self.shown:
            self.badge.geometry(f"{width}x{height}+{max(0,p.x-width-6)}+{max(0,p.y+6)}")
            self.badge.deiconify();self.badge.update_idletasks()
        u.SetWindowPos(self.frame,w.HWND(-1),p.x-width-6,p.y+6,width,height,0x10|0x40)
        self.shown=True
    def close(self):self.badge.destroy()
