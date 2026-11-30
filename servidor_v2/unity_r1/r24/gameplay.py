"""R24: drive the stock Linux player, not a recreated tutorial UI.

R21 OPUS output is replayed verbatim with the same quest contracts. The
publisher's native character creation, quest prompt and choices are used.
Only a temporary player and profile are modified; never ship test assets.
"""
import argparse,contextlib,difflib,hashlib,io,json,os,re,struct,subprocess,sys,tempfile,time,unicodedata
from pathlib import Path

HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r16","r21","r21_data","r23"):
    sys.path.insert(0,str(HERE.parent/part))
import native_start as native
import quest_locale as quest
from player import ordinary,digest,inside

TEMPLATES={
    "title":"PICK03I0.IMG","race":"TMAP00I0.IMG","class-route":"BUTN01I0.IMG",
    "class":"PICK00I0.IMG","bio":"BUTN02I0.IMG","name":"CHAR00I0.IMG",
    "face":"CHAR01I0.IMG","stats":"CHAR02I0.IMG","skills":"CHAR03I0.IMG",
    "reflex":"CHAR05I0.IMG","summary":"CHAR04I0.IMG",
}
HEADERLESS={44:(22,22),289:(17,17),441:(49,9),512:(32,16),720:(9,80),
    990:(45,22),1720:(43,40),2140:(107,20),2916:(81,36),3200:(40,80),
    3938:(179,22),4280:(107,40),4508:(322,14),20480:(320,64),
    26496:(184,144),64000:(320,200),64768:(320,200),68800:(320,215),
    112128:(512,219)}

def approved_plan(raw,record):
    if record.get("schema")!="r24-approved-neural-answers-v1" or record.get("run_id")!=46442899264 or record.get("job_id")!=141932425667:
        raise ValueError("neural-provenance")
    if record.get("publisher_git_blob")!="694829e0c881dc867b3d502b22abf2e839c45446":
        raise ValueError("source-pin")
    normalized=raw.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n",b"\n")
    variants=(raw,normalized,normalized.replace(b"\n",b"\r\n"))
    if not any(hashlib.sha1(b"blob "+str(len(v)).encode()+b"\0"+v).hexdigest()==record["publisher_git_blob"] for v in variants):
        raise ValueError("publisher-quest-mismatch")
    result={"schema":quest.SCHEMA,"source_sha256":quest.sha(raw),"messages":record["messages"]}
    quest.render(raw,result)
    return result

def indexed_image(raw):
    """Read bounded original IMG pixels using the same header layout as DFU."""
    if len(raw) in HEADERLESS:
        w,h=HEADERLESS[len(raw)];offset=0
    else:
        if len(raw)<12:raise ValueError("img-header")
        _,_,w,h,_,_=struct.unpack_from("<hhhhHH",raw)
        offset=12
    if not 1<=w<=640 or not 1<=h<=480 or len(raw)<offset+w*h:
        raise ValueError("img-bounds")
    return w,h,raw[offset:offset+w*h],raw[offset+w*h:]

def template(arena,name):
    from PIL import Image
    raw=inside(arena,name).read_bytes()
    w,h,pixels,tail=indexed_image(raw)
    if name=="PICK03I0.IMG":
        if len(tail)<768:raise ValueError("embedded-palette")
        palette=bytes((v*4)&255 for v in tail[:768])
    else:
        pal=inside(arena,"MAP.PAL" if name=="TMAP00I0.IMG" else "ART_PAL.COL").read_bytes()
        if len(pal) not in (768,776):raise ValueError("palette-size")
        palette=pal[-768:]
        if name=="TMAP00I0.IMG":palette=bytes((v*4)&255 for v in palette)
    image=Image.frombytes("P",(w,h),pixels)
    image.putpalette(palette)
    return image.convert("RGB")

def screen_geometry(bounds):
    x0,y0,x1,y1=bounds
    scale=min((x1-x0)/320,(y1-y0)/200)
    if scale<2:raise ValueError("client-too-small")
    return x0+((x1-x0)-320*scale)/2,y0+((y1-y0)-200*scale)/2,scale

def panel_geometry(size):
    w,h=size
    if not 1<=w<=320 or not 1<=h<=200:raise ValueError("native-panel")
    return (320-w)/2,(200-h)/2

def template_score(screen,reference):
    """Compare publisher background pixels with a real screen, not OCR."""
    import numpy as np
    from PIL import Image
    screen=screen.resize((320,200),Image.Resampling.NEAREST)
    x,y=panel_geometry(reference.size);w,h=reference.size
    a=np.asarray(reference.convert("L"),dtype=np.float64)
    best=-1.0
    for dx in (-1,0,1):
        for dy in (-1,0,1):
            left=round(x)+dx;top=round(y)+dy
            if left<0 or top<0 or left+w>320 or top+h>200:continue
            z=np.asarray(screen.crop((left,top,left+w,top+h)).convert("L"),dtype=np.float64)
            # Native artwork remains recognizable when buttons/labels overlay it.
            av=a-a.mean();zv=z-z.mean()
            den=np.sqrt(np.sum(av*av)*np.sum(zv*zv))
            if den:best=max(best,float(np.sum(av*zv)/den))
    return best

def race_point(raw):
    import numpy as np
    w,h,pixels,_=indexed_image(raw)
    if (w,h)!=(320,200):raise ValueError("race-map")
    m=np.frombuffer(pixels,dtype=np.uint8).reshape(h,w)
    # Redguard is ID 2 in the pinned publisher's EntityEnums.cs.
    # Use a real interior pixel rather than guessing a province location.
    for radius in (6,3,1):
        for y in range(radius+28,h-radius-5):
            for x in range(radius+5,w-radius-5):
                if np.all(m[y-radius:y+radius+1,x-radius:x+radius+1]==2):
                    return x,y
    raise ValueError("race-map-no-interior")

def normalized(text):
    s=unicodedata.normalize("NFKD",text.lower())
    return re.findall(r"[a-z0-9]+","".join(c for c in s if not unicodedata.combining(c)))

def coverage(text,expected):
    """Ordered token recall; no acceptance based on a single common word."""
    a=normalized(text);b=normalized(expected)
    if not a or not b:return 0.0
    return sum(m.size for m in difflib.SequenceMatcher(None,b,a,autojunk=False).get_matching_blocks())/len(b)

def evidence_text(text,expected,other,anchors,threshold=.76):
    words=" ".join(normalized(text))
    return (coverage(text,expected)>=threshold and coverage(text,expected)>coverage(text,other)+.12
            and all(re.search(r"\b"+re.escape(" ".join(normalized(anchor)))+r"\b",words) for anchor in anchors))

def ocr(image,language):
    # This is limited to the actual native message area. OCR is a QA proxy
    # for visible text, not a replacement for a visual font/line-fit review.
    from PIL import ImageOps
    grey=ImageOps.autocontrast(image.convert("L"))
    results=[]
    for variant in (grey,ImageOps.invert(grey)):
        buf=io.BytesIO();variant.save(buf,format="PNG")
        r=subprocess.run(["tesseract","stdin","stdout","-l",language,"--psm","6"],input=buf.getvalue(),
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=15,check=False)
        if r.returncode==0:results.append(r.stdout.decode("utf8","replace")[:4000])
    return results

class Driver:
    def __init__(self,proc,arena,paths,root,report):
        self.proc=proc;self.paths=paths;self.root=root;self.report=report
        self.templates={k:template(arena,v) for k,v in TEMPLATES.items()}
        self.race=race_point(inside(arena,"TAMRIEL2.IMG").read_bytes())
        self.window=None;self.bounds=None
    def check(self):
        if self.proc.poll() is not None:raise RuntimeError("player-exited:"+str(self.proc.poll()))
        sig=native.signals(self.paths,self.root)
        if sig["fatal"] or sig["exceptions"]:raise RuntimeError("native-exception")
        return sig
    def capture(self):
        from visual_probe import linux_window
        from PIL import ImageGrab
        self.check()
        win=linux_window(self.proc.pid)
        if not win:raise RuntimeError("owned-window-unavailable")
        self.window,self.bounds=win
        x,y,s=screen_geometry(self.bounds)
        return ImageGrab.grab(bbox=(round(x),round(y),round(x+320*s),round(y+200*s))).convert("RGB")
    def command(self,*args):
        subprocess.run(["xdotool",*map(str,args)],check=True,timeout=8,stdout=subprocess.DEVNULL)
    def focus(self):
        self.capture()
        self.command("windowfocus","--sync",self.window)
        focused=subprocess.check_output(["xdotool","getwindowfocus"],text=True,timeout=5).strip()
        if int(focused)!=int(self.window):raise RuntimeError("wrong-input-window")
    def key(self,key):
        self.focus();self.command("key","--clearmodifiers","--delay","100",key)
        time.sleep(.55)
    def click(self,x,y,count=1):
        self.focus();left,top,scale=screen_geometry(self.bounds)
        if not 0<=x<320 or not 0<=y<200:raise ValueError("native-click")
        self.command("mousemove",round(left+x*scale),round(top+y*scale))
        self.command("click","--repeat",count,"--delay","150",1)
        time.sleep(.6)
    def wait(self,name,timeout=30,skip_video=False):
        ref=self.templates[name];deadline=time.monotonic()+timeout;best=-1;last_skip=0
        while time.monotonic()<deadline:
            try:image=self.capture()
            except RuntimeError as e:
                if str(e)!="owned-window-unavailable":raise
                time.sleep(.5);continue
            score=template_score(image,ref);best=max(best,score)
            if score>=.66:
                self.report["wizard"].append({"stage":name,"score":round(score,4)})
                print("UNITY_R24_WIZARD "+json.dumps(self.report["wizard"][-1]),flush=True)
                return image
            if skip_video and time.monotonic()-last_skip>4:
                self.key("space");last_skip=time.monotonic()
            time.sleep(.5)
        self.report["last_template"]={"name":name,"best":round(best,4)}
        raise RuntimeError("wizard-template:"+name)
    def panel_click(self,name,x,y,count=1):
        ox,oy=panel_geometry(self.templates[name].size)
        self.click(ox+x,oy+y,count)
    def changed(self,previous,timeout=8):
        import numpy as np
        from PIL import Image
        a=np.asarray(previous.resize((320,200),Image.Resampling.BOX),dtype=np.int16)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            b=self.capture()
            arr=np.asarray(b.resize((320,200),Image.Resampling.BOX),dtype=np.int16)
            if np.mean(np.max(abs(a-arr),axis=2)>30)>.025:return b
            time.sleep(.3)
        raise RuntimeError("native-screen-did-not-change")
    def create_character(self):
        self.wait("title",90,skip_video=True);self.click(145,106)
        old=self.wait("race");self.click(*self.race);popup=self.changed(old)
        self.key("y");self.changed(popup);self.key("m")
        self.wait("class-route");self.panel_click("class-route",90,62)
        old=self.wait("class");self.panel_click("class",75,32,2)
        self.changed(old);self.key("y")
        old=self.wait("bio");self.panel_click("bio",90,68)
        self.changed(old);self.click(160,100)
        self.wait("name");self.click(120,9)
        self.focus();self.command("type","--clearmodifiers","--delay","90","Unity QA")
        self.click(282,183)
        self.wait("face");self.click(282,183)
        self.wait("stats");self.click(51,24,16);self.click(23,49);self.click(51,46,16)
        self.click(282,183)
        self.wait("skills")
        for y in (35,84,133):self.click(234,y,8)
        self.click(282,183)
        self.wait("reflex");self.click(282,183)
        self.wait("summary");self.click(282,183)
    def dialogue(self,label,expected,other,anchors,timeout=60,skip_video=False):
        deadline=time.monotonic()+timeout;best=0.0;skips=0
        while time.monotonic()<deadline:
            image=self.capture()
            # Native dialogs are centered; crop within the actual client.
            w,h=image.size;crop=image.crop((round(w*.06),round(h*.12),round(w*.94),round(h*.88)))
            for text in ocr(crop,"eng+spa"):
                best=max(best,coverage(text,expected))
                if evidence_text(text,expected,other,anchors):
                    entry={"message":label,"ordered_token_recall":round(coverage(text,expected),4),
                           "expected_tokens":len(normalized(expected)),"ocr_text":text.strip(),
                           "frame_sha256":hashlib.sha256(crop.tobytes()).hexdigest(),"visible_text":True}
                    self.report["dialogues"].append(entry)
                    print("UNITY_R24_NATIVE_DIALOGUE "+json.dumps(entry,ensure_ascii=True),flush=True)
                    return image
            if skip_video and skips<3:
                # Native cinematic windows respond to Escape; the actual
                # yes/no prompt does not permit Escape cancellation.
                self.key("Escape");skips+=1
            time.sleep(1)
        self.report["last_dialogue"]={"message":label,"best_ordered_token_recall":round(best,4)}
        raise RuntimeError("dialogue-not-verified:"+str(label))

def run_player(player,root,profiles,arena,plan,raw,mode,report):
    from visual_probe import clean_environment
    log=root/"unity-engine.log";paths=native.log_paths(player,root,profiles)
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
          "-popupwindow","-force-glcore","-logFile",str(log)]
    env=clean_environment("linux",root)
    with (root/"stdout.log").open("wb") as stdout:
        proc=subprocess.Popen(args,cwd=player.parent,env=env,stdout=stdout,stderr=subprocess.STDOUT)
        try:
            driver=Driver(proc,arena,paths,root,report)
            driver.create_character()
            source=quest.parse(raw)
            english=" ".join(source[1010][1]);spanish=" ".join(plan["messages"]["1010"])
            if mode=="translated":
                driver.dialogue(1010,spanish,english,("tutorial actualizado","jugabilidad","quieres usar"),120,True)
                report["first_native_translation"]=True
                # The publisher's actual Yes key triggers message 1012, then
                # the game clock triggers 1013; neither is simulated.
                driver.key("y")
                first=" ".join(source[1013][1])
                second=" ".join(plan["messages"]["1013"])
                # 1012 is outside the existing six-message translation plan.
                # It has no Yes/No buttons, so dismiss it with Return after
                # allowing the native message to become visible.
                time.sleep(2);driver.key("Return")
                driver.dialogue(1013,second,first,("inventario","armadura","F6"),80)
                report["native_choice_advanced"]=True
            else:
                driver.dialogue(1010,english,spanish,("updated tutorial","basics of gameplay","want to use"),120,True)
                report["original_native_dialogue"]=True
            report["native_ready"]=native.ready(driver.check())
            if not report["native_ready"]:raise RuntimeError("native-readiness-lost")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("original","translated"),required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    if sys.platform!="linux":raise RuntimeError("linux-visual-runner-only")
    record=json.loads((HERE/"approved_answers.json").read_text(encoding="utf8"))
    report={"schema":"unity-r24-native-gameplay-v1","mode":a.mode,"pass":False,
        "wizard":[],"dialogues":[],"first_native_translation":False,
        "native_choice_advanced":False,"original_native_dialogue":False,
        "full_game_certified":False,"all_unity_versions_certified":False}
    try:
        with tempfile.TemporaryDirectory(prefix="unity-r24-") as tmp:
            root=Path(tmp);archive=root/"classic.zip";assets=root/"classic"
            native.acquire_data(archive);data=native.extract(archive,assets)
            player,menu=native.acquire_mode("linux-copy",root)
            game=player.parent;gamefiles,inventory=native.stage_data(player,assets)
            arena=gamefiles/"ARENA2"
            source=inside(game,quest.SUFFIX);raw=source.read_bytes()
            plan=approved_plan(raw,record)
            target=game/quest.DEST
            if target.exists() or target.is_symlink():raise RuntimeError("preexisting-localization")
            target.parent.mkdir(parents=True,exist_ok=True)
            tracked={p:digest(p) for p in (player,menu,source,inside(game,"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll"))}
            tracked.update({p:digest(p) for p in arena.iterdir() if ordinary(p)})
            report.update({"data_files":inventory["data_files"],"data_archive_sha256":data["archive_sha256"],
                           "model_provenance_run":record["run_id"],"model_provenance_job":record["job_id"],
                           "prepared_messages":len(plan["messages"]),"new_neural_inferences":0})
            profiles=native.settings(player,gamefiles,root,"linux-copy")
            installed=False
            try:
                if a.mode=="translated":
                    if quest.publish(game,raw,plan)!="installed":raise RuntimeError("native-quest-publish")
                    installed=True
                    if target.read_bytes()!=quest.render(raw,plan):raise RuntimeError("native-sidecar-bytes")
                run_player(player,root,profiles,arena,plan,raw,a.mode,report)
            finally:
                if installed:
                    report["restored"]=quest.restore(game,raw,plan)=="restored" and not target.exists()
                else:report["restored"]=not target.exists()
                report["originals_unchanged"]=all(ordinary(p) and digest(p)==h for p,h in tracked.items())
            report["pass"]=report["restored"] and report["originals_unchanged"] and report["native_ready"] and (
                report["first_native_translation"] and report["native_choice_advanced"] if a.mode=="translated"
                else report["original_native_dialogue"])
            if not report["pass"]:raise RuntimeError("gameplay-gate")
    except Exception as e:
        report["failure"]=type(e).__name__+":"+str(e)[:220]
        raise
    finally:
        a.out.write_text(json.dumps(report,ensure_ascii=True,indent=2),encoding="utf8")
        print("UNITY_R24_NATIVE_GAMEPLAY "+json.dumps(report,ensure_ascii=True),flush=True)

if __name__=="__main__":main()
