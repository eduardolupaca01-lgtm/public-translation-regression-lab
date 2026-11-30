"""R16 actual published-player startup visual acceptance, no editor.
Run only on disposable hosted CI with no account secrets. Three fresh launches:
original, translated, restored. Capture the real native client pixels, not a
synthetic screen. Record only narrow changed-label crops (no folder browser).
"""
import argparse,base64,ctypes,hashlib,io,json,os,re,shutil,stat,subprocess,sys,tempfile,time,urllib.request,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageGrab
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r8"))
from player import relative_parts,digest,ordinary
from menu_table import apply,read_menu,KEYS,MENU_SUFFIX
SAMPLES={
 "windows":("dfu_windows_64bit-v1.1.1.zip",50240819,"b4eb2620cdf31f973ed1105d06be8a31f21796915d65c253a93eeb02cb1d64bd","DaggerfallUnity.exe"),
 "linux":("dfu_linux_64bit-v1.1.1.zip",58809717,"be3c476ae92972f42448757719266ad82c04868eb7b6f3a3c90fcfcf1490849a","DaggerfallUnity.x86_64")}
URL="https://github.com/Interkarma/daggerfall-unity/releases/download/v1.1.1-cve-2025/"
ROIS={"exit":(.35,.84,.65,1.0),"hiddenFolders":(.08,.60,.80,.84)}

def acquire(platform,root):
    name,size,pin,exe=SAMPLES[platform];path=root/"publisher.zip";h=hashlib.sha256();total=0
    with urllib.request.urlopen(urllib.request.Request(URL+name,headers={"User-Agent":"Servidor-R16-Visual-QA/1"}),timeout=120) as src,path.open("xb") as out:
        for block in iter(lambda:src.read(1024*1024),b""):
            total+=len(block)
            if total>size:raise ValueError("archive-size")
            h.update(block);out.write(block)
    if total!=size or h.hexdigest()!=pin:raise ValueError("publisher-sha")
    dest=root/"player";dest.mkdir()
    with zipfile.ZipFile(path) as z:
        infos=z.infolist();seen=set()
        if len(infos)>20000 or sum(i.file_size for i in infos)>800*1024*1024:raise ValueError("archive-limit")
        for i in infos:
            rel=i.filename.rstrip("/");parts=relative_parts(rel)
            if rel.casefold() in seen or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError("archive-path")
            seen.add(rel.casefold())
            target=dest.joinpath(*parts)
            if i.is_dir():target.mkdir(parents=True,exist_ok=True);continue
            target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(i) as src,target.open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
            if target.stat().st_size!=i.file_size:raise ValueError("file-size")
    players=[p for p in dest.rglob(exe) if ordinary(p) and (p.parent/"DaggerfallUnity_Data").is_dir()]
    if len(players)!=1:raise ValueError("player-identity")
    player=players[0]
    if platform=="linux":player.chmod(0o700)
    menu=player.parent.joinpath(*MENU_SUFFIX.split("/"))
    if not ordinary(menu):raise ValueError("menu-identity")
    return player,menu

def clean_environment(platform,root):
    # Never pass GitHub credentials, action tokens, archive password or model data
    # into a third-party runtime. This job has read-only GitHub permissions.
    allow={"PATH","SYSTEMROOT","WINDIR","COMSPEC","TEMP","TMP","PROGRAMDATA","LOCALAPPDATA","USERPROFILE","APPDATA",
        "DISPLAY","XAUTHORITY","LANG","LC_ALL","LD_LIBRARY_PATH"}
    env={k:v for k,v in os.environ.items() if k.upper() in allow}
    if platform=="linux":
        home=root/"home";home.mkdir(exist_ok=True)
        env.update({"HOME":str(home),"XDG_CONFIG_HOME":str(home/".config"),"XDG_DATA_HOME":str(home/".local/share"),
                    "XDG_CACHE_HOME":str(home/".cache"),"LIBGL_ALWAYS_SOFTWARE":"1"})
    return env

def win_window(pid):
    from ctypes import wintypes as w
    u=ctypes.WinDLL("user32",use_last_error=True)
    def api(n,args,ret):
        f=getattr(u,n);f.argtypes=args;f.restype=ret;return f
    cb=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    enum=api("EnumWindows",[cb,w.LPARAM],w.BOOL)
    getpid=api("GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD)
    visible=api("IsWindowVisible",[w.HWND],w.BOOL)
    rect=api("GetClientRect",[w.HWND,ctypes.POINTER(w.RECT)],w.BOOL)
    to_screen=api("ClientToScreen",[w.HWND,ctypes.POINTER(w.POINT)],w.BOOL)
    foreground=api("SetForegroundWindow",[w.HWND],w.BOOL)
    setpos=api("SetWindowPos",[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT],w.BOOL)
    found=[]
    @cb
    def visit(h,_):
        actual=w.DWORD();getpid(h,ctypes.byref(actual))
        if actual.value==pid and visible(h):
            box=w.RECT()
            if rect(h,ctypes.byref(box)) and box.right>=640 and box.bottom>=400:
                found.append((box.right*box.bottom,h,box.right,box.bottom))
        return True
    enum(visit,0)
    if not found:return None
    _,h,width,height=max(found)
    # Move only our owned window into the visible desktop.
    setpos(h,ctypes.c_void_p(-1),0,0,0,0,0x0001|0x0010)
    foreground(h)
    pt=w.POINT(0,0)
    if not to_screen(h,ctypes.byref(pt)):return None
    return h,(pt.x,pt.y,pt.x+width,pt.y+height)

def linux_window(pid):
    try:
        ids=subprocess.check_output(["xdotool","search","--onlyvisible","--pid",str(pid)],text=True,timeout=5,stderr=subprocess.DEVNULL).split()
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired):return None
    results=[]
    for id in ids:
        try:
            raw=subprocess.check_output(["xdotool","getwindowgeometry","--shell",id],text=True,timeout=5)
            d=dict(line.split("=",1) for line in raw.splitlines() if "=" in line)
            x,y,w,h=(int(d[k]) for k in ("X","Y","WIDTH","HEIGHT"))
            if w>=640 and h>=400:results.append((w*h,id,(x,y,x+w,y+h)))
        except (ValueError,KeyError,subprocess.CalledProcessError,subprocess.TimeoutExpired):continue
    if not results:return None
    _,id,bounds=max(results);return id,bounds

def frame(bounds,platform):
    img=ImageGrab.grab(bbox=bounds,xdisplay=os.environ.get("DISPLAY") if platform=="linux" else None).convert("RGB")
    a=np.asarray(img)
    if img.width<640 or img.height<400 or a.std()<10 or np.unique(a.reshape(-1,3),axis=0).shape[0]<100:
        raise RuntimeError("UNITY_R16_NO_REAL_GRAPHICS")
    return img

def launch_capture(platform,player,root,label):
    log=root/(label+".log")
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0","-popupwindow",
          "-logFile",str(log),"-force-d3d11" if platform=="windows" else "-force-glcore"]
    process=subprocess.Popen(args,cwd=player.parent,env=clean_environment(platform,root),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    hwnd=None
    try:
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError("UNITY_R16_PLAYER_EXITED")
            window=(win_window if platform=="windows" else linux_window)(process.pid)
            loaded=False
            if log.is_file():
                with log.open("rb") as f:
                    f.seek(max(0,log.stat().st_size-4*1024*1024))
                    loaded=b"TextManager read text database table MainMenu" in f.read()
            if window and loaded:
                hwnd,bounds=window;break
            time.sleep(.5)
        else:raise RuntimeError("UNITY_R16_NO_VISIBLE_STARTUP")
        time.sleep(5)
        images=[]
        for _ in range(2):
            if process.poll() is not None:raise RuntimeError("UNITY_R16_PLAYER_EXITED")
            window=(win_window if platform=="windows" else linux_window)(process.pid)
            if not window:raise RuntimeError("UNITY_R16_WINDOW_LOST")
            hwnd,bounds=window
            images.append(frame(bounds,platform));time.sleep(.8)
        return images
    finally:
        if process.poll() is None:
            if platform=="windows" and hwnd:
                from ctypes import wintypes as w
                u=ctypes.WinDLL("user32");u.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
                u.PostMessageW(hwnd,0x10,0,0)
            else:process.terminate()
            try:process.wait(timeout=15)
            except subprocess.TimeoutExpired:process.kill();process.wait(timeout=10)

def diff(a,b):
    return np.max(np.abs(np.asarray(a,dtype=np.int16)-np.asarray(b,dtype=np.int16)),axis=2)
def evaluate(groups,output):
    frames=[f for group in groups for f in group]
    if len(frames)!=6 or len({f.size for f in frames})!=1:raise ValueError("capture-shape")
    a,a2,b,b2,c,c2=frames
    w,h=a.size
    stable=(diff(a,a2)<=10)&(diff(b,b2)<=10)&(diff(c,c2)<=10)
    restored=diff(a,c)<=10
    if np.mean(stable&restored)<.85:raise RuntimeError("UNITY_R16_UNSTABLE_RESTORE_FRAME")
    changed=(diff(a,b)>35)&stable&restored
    evidence={}
    for key,roi in ROIS.items():
        x0,y0,x1,y1=(int(roi[0]*w),int(roi[1]*h),int(roi[2]*w),int(roi[3]*h))
        section=changed[y0:y1,x0:x1]
        ys,xs=np.nonzero(section)
        if len(xs)<35:raise RuntimeError("UNITY_R16_NATIVE_LABEL_NOT_CHANGED:"+key)
        # Changed pixels must be confined to a label-sized band, not a different
        # scene or moving folder list. No claim of all glyphs based on a diff.
        box=(x0+int(xs.min()),y0+int(ys.min()),x0+int(xs.max())+1,y0+int(ys.max())+1)
        if box[3]-box[1]>.085*h or box[2]-box[0]>.65*w:raise RuntimeError("UNITY_R16_UNRELATED_FRAME_CHANGE:"+key)
        pad=4
        crop=(max(x0,box[0]-pad),max(y0,box[1]-pad),min(x1,box[2]+pad),min(y1,box[3]+pad))
        if crop[3]-crop[1]<8:raise RuntimeError("UNITY_R16_LABEL_TOO_SMALL")
        crops=[f.crop(crop) for f in (a,b,c)]
        panel=Image.new("RGB",(crops[0].width,crops[0].height*3))
        for i,img in enumerate(crops):panel.paste(img,(0,i*img.height))
        panel.save(output/(key+".png"))
        bio=io.BytesIO();panel.save(bio,format="PNG")
        # Cropped label only, not a full screenshot or a directory listing.
        print("UNITY_R16_CROP_"+key+" "+base64.b64encode(bio.getvalue()).decode("ascii"),flush=True)
        evidence[key]={"stable_changed_pixels":int(len(xs)),"restored":True,"crop_sha256":digest(output/(key+".png"))}
    return evidence

def main():
    p=argparse.ArgumentParser();p.add_argument("--platform",choices=SAMPLES,required=True);p.add_argument("--plan",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
    if (os.name=="nt")!=(a.platform=="windows"):raise RuntimeError("platform")
    plan=json.loads(a.plan.read_text(encoding="utf8"))
    a.output.mkdir()
    with tempfile.TemporaryDirectory(prefix="unity-r16-native-") as d:
        root=Path(d);player,menu=acquire(a.platform,root)
        original=menu.read_bytes();translated=apply(original,plan)
        original_exe=digest(player);original_assembly=digest(player.parent/"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll")
        try:
            before=launch_capture(a.platform,player,root,"original")
            menu.write_bytes(translated)
            after=launch_capture(a.platform,player,root,"translated")
        finally:menu.write_bytes(original)
        restored=launch_capture(a.platform,player,root,"restored")
        if menu.read_bytes()!=original or digest(player)!=original_exe or digest(player.parent/"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll")!=original_assembly:
            raise RuntimeError("UNITY_R16_ORIGINAL_CHANGED")
        evidence=evaluate([before,after,restored],a.output)
        result={"schema":"ia-unity-r16-native-startup-diff-v1","platform":a.platform,"unity":"2019.4.40f1","backend":"mono","labels":evidence,
                "originals_restored":True,"actual_player_executed":True,"pixel_change_confirmed":True,"full_game_certified":False}
        (a.output/"result.json").write_text(json.dumps(result,indent=2),encoding="utf8")
        print("UNITY_R16_NATIVE_STARTUP_PIXELS_PASS "+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
