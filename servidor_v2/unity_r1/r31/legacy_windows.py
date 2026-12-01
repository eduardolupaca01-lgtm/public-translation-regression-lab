"""Read the actual PID-owned Windows startup windows, including old selectors.

No scanning or input in another process. The only permitted action is a
standard button activation on the exact public fixture's genuine Win32
configuration dialog, after its Play/Quit-or-resolution controls are seen.
A dialog can never satisfy the actual engine window acceptance predicate.
"""
import ctypes as c
import time
from ctypes import wintypes as w

PLAYER_CLASSES={"unitywndclass","unitycontainerwndclass"}
LEGACY_CASES={
    ("5.0.0f4","win-x86-mono-legacy"),
    ("5.6.2f1","win-x64-mono-legacy"),
    ("2017.1.0f1","win-x64-mono-bdwgc"),
    ("2018.1.0f1","win-x86-il2cpp-release"),
}

def legacy_case(row):
    return (row["version"],row["variant"]) in LEGACY_CASES

def caption(value):
    return value.replace("&","").strip().casefold().rstrip("!")

def config_title(value):
    value=value.strip().casefold()
    return value=="configuration" or value.endswith(" configuration")

def selector(window,pid):
    if (window.get("pid")!=pid or not window.get("visible") or window.get("minimized")
            or window.get("class","").casefold() not in PLAYER_CLASSES|{"#32770"}
            or not config_title(window.get("title",""))):
        return None
    buttons=[v for v in window.get("controls",[]) if v.get("pid")==pid
             and v.get("root")==window["hwnd"] and v.get("visible")
             and v.get("enabled") and v.get("class","").casefold()=="button"]
    play=[v for v in buttons if caption(v.get("title",""))=="play"]
    quit_button=any(caption(v.get("title","")) in ("quit","cancel","exit") for v in buttons)
    resolution=any(v.get("pid")==pid and v.get("root")==window["hwnd"] and v.get("visible")
        and v.get("class","").casefold()=="combobox" for v in window.get("controls",[]))
    if len(play)!=1 or not (quit_button or resolution):
        return None
    return play[0]

def player_windows(records,pid,legacy):
    found=[]
    for v in records:
        width,height=v.get("client",(0,0))
        if (v.get("pid")!=pid or not v.get("visible") or v.get("minimized")
                or width<640 or height<400 or config_title(v.get("title",""))
                or v.get("class","").casefold()=="#32770"):
            continue
        # Keep the previously proven modern predicate; for the older
        # selector-prone cases require a native Unity player window class.
        if legacy and v.get("class","").casefold() not in PLAYER_CLASSES:
            continue
        found.append(v)
    return sorted(found,key=lambda v:(v["client"][0]*v["client"][1],v["hwnd"]),reverse=True)

def summarize(records):
    return [{"class":v["class"],"title":v["title"],"client":list(v["client"]),
             "visible":v["visible"],"minimized":v["minimized"],
             "controls":[{"class":x["class"],"title":x["title"],
                           "visible":x["visible"],"enabled":x["enabled"]}
                          for x in v.get("controls",[])[:16]]}
            for v in records[:16]]

class Windows:
    def __init__(self,pid):
        self.pid=pid;self.u=c.WinDLL("user32",use_last_error=True)
        self.cb=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
        def api(name,args,result):
            f=getattr(self.u,name);f.argtypes=args;f.restype=result;return f
        self.enum=api("EnumWindows",[self.cb,w.LPARAM],w.BOOL)
        self.children=api("EnumChildWindows",[w.HWND,self.cb,w.LPARAM],w.BOOL)
        self.owner=api("GetWindowThreadProcessId",[w.HWND,c.POINTER(w.DWORD)],w.DWORD)
        self.visible=api("IsWindowVisible",[w.HWND],w.BOOL)
        self.iconic=api("IsIconic",[w.HWND],w.BOOL)
        self.enabled=api("IsWindowEnabled",[w.HWND],w.BOOL)
        self.rect=api("GetClientRect",[w.HWND,c.POINTER(w.RECT)],w.BOOL)
        self.klass=api("GetClassNameW",[w.HWND,w.LPWSTR,c.c_int],c.c_int)
        self.title=api("GetWindowTextW",[w.HWND,w.LPWSTR,c.c_int],c.c_int)
        self.ancestor=api("GetAncestor",[w.HWND,w.UINT],w.HWND)
        self.foreground=api("GetForegroundWindow",[],w.HWND)
        self.set_foreground=api("SetForegroundWindow",[w.HWND],w.BOOL)
        self.send_timeout=api("SendMessageTimeoutW",[w.HWND,w.UINT,w.WPARAM,w.LPARAM,
            w.UINT,w.UINT,c.POINTER(c.c_size_t)],c.c_ssize_t)

    def owns(self,hwnd):
        n=w.DWORD();self.owner(hwnd,c.byref(n));return n.value==self.pid

    def text(self,hwnd,child=False):
        buf=c.create_unicode_buffer(128)
        if child:
            if not self.owns(hwnd):return ""
            result=c.c_size_t()
            if not self.send_timeout(hwnd,0x000D,len(buf),c.addressof(buf),3,250,c.byref(result)):
                return ""
        else:self.title(hwnd,buf,len(buf))
        return buf.value[:127]

    def class_name(self,hwnd):
        buf=c.create_unicode_buffer(128);self.klass(hwnd,buf,len(buf));return buf.value

    def describe_children(self,root):
        result=[]
        @self.cb
        def visit(hwnd,unused):
            if len(result)>=48:return False
            if not self.owns(hwnd) or self.ancestor(hwnd,2)!=root:return True
            cls=self.class_name(hwnd)
            if cls.casefold() not in ("button","combobox"):return True
            result.append({"hwnd":int(hwnd),"root":int(root),"pid":self.pid,"class":cls,
                 "title":self.text(hwnd,True) if cls.casefold()=="button" else "",
                 "visible":bool(self.visible(hwnd)),"enabled":bool(self.enabled(hwnd))})
            return True
        self.children(root,visit,0)
        return result

    def inspect(self):
        rows=[]
        @self.cb
        def visit(hwnd,unused):
            if len(rows)>=32:return False
            if not self.owns(hwnd):return True
            box=w.RECT()
            ok=self.rect(hwnd,c.byref(box))
            row={"hwnd":int(hwnd),"pid":self.pid,"class":self.class_name(hwnd),
                 "title":self.text(hwnd),"visible":bool(self.visible(hwnd)),
                 "minimized":bool(self.iconic(hwnd)),
                 "client":(max(0,box.right-box.left),max(0,box.bottom-box.top)) if ok else (0,0)}
            if row["visible"] and config_title(row["title"]):
                row["controls"]=self.describe_children(hwnd)
            rows.append(row)
            return True
        self.enum(visit,0)
        return rows

    def activate(self,window,button):
        hwnd=window["hwnd"];child=button["hwnd"]
        # Re-read identity and controls, so an old handle or another process
        # cannot receive input. The original label is not a click guess.
        def checked():
            for row in self.inspect():
                if row["hwnd"]!=hwnd:continue
                candidate=selector(row,self.pid)
                if candidate and candidate["hwnd"]==child:
                    return True
            return False
        if not checked():raise RuntimeError("r31-selector-identity-changed")
        self.set_foreground(hwnd)
        for _ in range(12):
            if self.foreground()==hwnd:break
            time.sleep(.1)
        if self.foreground()!=hwnd or not checked() or not self.owns(child) or self.ancestor(child,2)!=hwnd:
            raise RuntimeError("r31-selector-focus-held")
        result=c.c_size_t()
        if not self.send_timeout(child,0x00F5,0,0,3,2000,c.byref(result)):
            raise RuntimeError("r31-selector-activation-held")
        return {"dialog_class":window["class"],"dialog_title":window["title"],
                "button":button["title"],"same_pid":True,"foreground":True,
                "standard_button_activation":True,"game_start_proven":False}
