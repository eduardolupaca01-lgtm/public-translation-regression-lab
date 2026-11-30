"""R24: drive the stock Linux player, not a recreated tutorial UI.

R21 OPUS output is replayed verbatim with the same quest contracts. The
publisher's native character creation, quest prompt and choices are used.
Only a temporary player and profile are modified; never ship test assets.
"""
import argparse,base64,contextlib,difflib,hashlib,io,json,os,re,struct,subprocess,sys,tempfile,time,unicodedata
from pathlib import Path

HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r16","r21","r21_data","r23"):
    sys.path.insert(0,str(HERE.parent/part))
import native_start as native
import quest_locale as quest
from qa_audio import isolated_audio
from native_dialogue import BRISIEN_REL,centered_message,tile_references,find_parchment,text_crop,readings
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

# CreateCharReflexSelect adds the parchment panel at y=15 and a
# ReflexPicker at (127,148) with five 66x9 rows. The default Average row
# (index 2) is replaced by CHAR05I1.IMG. Only the unaffected rows and
# stock OK button are stable on the actual game screen.
REFLEX_ROWS=(0,1,3,4)
REFLEX_OK=(263,172,302,194)

def region_score(screen,reference,box):
    """Match a specific static control, allowing one native pixel rounding."""
    import numpy as np
    from PIL import Image
    if reference.size!=(320,200):raise ValueError("region-reference-size")
    x0,y0,x1,y1=box
    if not (0<=x0<x1<=320 and 0<=y0<y1<=200):raise ValueError("region-bounds")
    src=np.asarray(reference.crop(box).convert("L"),dtype=np.float64)
    canvas=screen.resize((320,200),Image.Resampling.NEAREST).convert("L")
    scores=[]
    for dx in (-1,0,1):
        for dy in (-1,0,1):
            q=(x0+dx,y0+dy,x1+dx,y1+dy)
            if q[0]<0 or q[1]<0 or q[2]>320 or q[3]>200:continue
            scores.append(correlation(src,np.asarray(canvas.crop(q),dtype=np.float64)))
    return max(scores,default=-1.0)

def reflex_evidence(screen,reference):
    # Four separate row labels remain outside the central overlay. Ignore the
    # dynamically selected row; require at least three matching unselected
    # rows, and the button at the exact coordinates in the publisher source.
    rows={str(i):region_score(screen,reference,(127,148+9*i,193,157+9*i)) for i in REFLEX_ROWS}
    ok=region_score(screen,reference,REFLEX_OK)
    score=min(sorted(rows.values(),reverse=True)[2],ok)
    return score,{"row_scores":{k:round(v,4) for k,v in rows.items()},"ok_score":round(ok,4),
                  "matching_rows":sum(x>=.84 for x in rows.values())}

def stage_evidence(name,screen,reference):
    if name=="reflex":
        score,details=reflex_evidence(screen,reference)
        return score,.84,details
    return template_score(screen,reference),.66,{}

def button_templates(arena):
    """The stock CifRciFile reader defines BUTTONS.RCI as 32x16 records.
    MessageBoxButtons uses record indices 3/4 (Yes/No) and 6/7 (Male/Female).
    """
    from PIL import Image
    raw=inside(arena,"BUTTONS.RCI").read_bytes()
    if len(raw)%512 or not 8<=len(raw)//512<=128:raise ValueError("native-buttons-layout")
    palette=inside(arena,"ART_PAL.COL").read_bytes()
    if len(palette) not in (768,776):raise ValueError("native-buttons-palette")
    result={}
    for name,index in (("yes",3),("no",4),("male",6),("female",7)):
        image=Image.frombytes("P",(32,16),raw[index*512:(index+1)*512])
        image.putpalette(palette[-768:])
        result[name]=image.convert("RGB")
    return result

def correlation(a,b):
    import numpy as np
    a=a-a.mean();b=b-b.mean()
    den=np.sqrt(np.sum(a*a)*np.sum(b*b))
    return float(np.sum(a*b)/den) if den else -1.0

def find_button_pair(screen,left,right):
    """Require both actual button images and the source's centered geometry.
    DaggerfallMessageBox has 32px spacing between 32px-wide buttons.
    Search only the two centered button columns; allow raster rounding.
    """
    import numpy as np
    from PIL import Image
    if left.size!=(32,16) or right.size!=(32,16):raise ValueError("button-size")
    a=np.asarray(screen.resize((320,200),Image.Resampling.NEAREST).convert("L"),dtype=np.float32)
    refs=[np.asarray(r.convert("L"),dtype=np.float32) for r in (left,right)]
    best=(-1.0,None)
    for y in range(28,185):
        for x in range(109,116):
            v=correlation(refs[0],a[y:y+16,x:x+32])
            if v<.77:continue
            for gap in (63,64,65):
                z=correlation(refs[1],a[y:y+16,x+gap:x+gap+32])
                score=min(v,z)
                if score>best[0]:best=(score,(x+16,y+8))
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

def repair_word_spacing(observed,reference):
    """Repair only exact, unambiguous whitespace errors in the OCR.
    The concatenated normalized letters/digits must stay identical.
    No fuzzy spelling, arbitrary substring, or target word substitution.
    """
    vocab=set(reference)
    candidates={}
    for i in range(len(reference)):
        for n in (2,3):
            group=tuple(reference[i:i+n])
            if len(group)==n:
                candidates.setdefault("".join(group),set()).add(group)
    split=[];edits=[]
    for word in observed:
        choices=candidates.get(word,set())
        if word not in vocab and len(choices)==1:
            group=next(iter(choices));split.extend(group)
            edits.append({"kind":"split","observed":word,"words":list(group)})
        else:split.append(word)
    out=[];i=0
    while i<len(split):
        # Recover a broken word/control like F 6 only when the exact
        # concatenation is known and the components are not all valid words.
        joins=[]
        for n in (2,3):
            parts=split[i:i+n]
            if len(parts)==n and not all(p in vocab for p in parts) and "".join(parts) in vocab:
                joins.append(parts)
        if len(joins)==1:
            parts=joins[0];word="".join(parts)
            out.append(word);edits.append({"kind":"join","observed":parts,"word":word});i+=len(parts)
        else:out.append(split[i]);i+=1
    if "".join(out)!="".join(observed):raise ValueError("ocr-character-drift")
    return out,edits

def spacing_alignment(text,expected,anchors=()):
    observed=normalized(text);reference=normalized(expected)
    repaired,edits=repair_word_spacing(observed,reference)
    matches=difflib.SequenceMatcher(None,reference,repaired,autojunk=False).get_matching_blocks()
    score=sum(m.size for m in matches)/len(reference) if reference else 0.0
    # Required anchors must occur in exact aligned reference/reading blocks.
    # A word merely embedded in an unrelated token or elsewhere does not pass.
    missing=[]
    for anchor in anchors:
        target=normalized(anchor)
        if not target or not any(reference[i:i+len(target)]==target
            for m in matches for i in range(m.a,m.a+m.size-len(target)+1)):
            missing.append(anchor)
    return score,missing,edits

def text_evidence(text,expected,other,anchors,threshold=.76):
    adjusted,missing,edits=spacing_alignment(text,expected,anchors)
    opposite,_,_=spacing_alignment(text,other)
    return {"raw_ordered_token_recall":round(coverage(text,expected),4),
        "ordered_token_recall":round(adjusted,4),"opposite_language_recall":round(opposite,4),
        "missing_anchors":missing,"spacing_repairs":edits[:32],
        "accepted":adjusted>=threshold and adjusted>opposite+.12 and not missing}

def evidence_text(text,expected,other,anchors,threshold=.76):
    return text_evidence(text,expected,other,anchors,threshold)["accepted"]

def ocr(image,language):
    # CI-only reading of an independently identified native parchment.
    results=[]
    for variant in readings(image):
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
        self.buttons=button_templates(arena)
        self.parchment=tile_references(inside(arena,"SPOP.RCI").read_bytes(),inside(arena,"ART_PAL.COL").read_bytes())
        self.window=None;self.bounds=None;self.last_frame=None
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
        self.last_frame=ImageGrab.grab(bbox=(round(x),round(y),round(x+320*s),round(y+200*s))).convert("RGB")
        return self.last_frame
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
    def wait_native_ready(self,timeout=120):
        """Never send cinematic-skip keys before the native setup is complete."""
        deadline=time.monotonic()+timeout;ready_since=None
        while time.monotonic()<deadline:
            sig=self.check()
            if native.ready(sig):
                if ready_since is None:ready_since=time.monotonic()
                try:
                    self.capture()
                    if time.monotonic()-ready_since>=2:
                        self.report["startup_ready_before_input"]=True
                        print("UNITY_R24_READY_BEFORE_INPUT",flush=True)
                        return
                except RuntimeError as e:
                    if str(e)!="owned-window-unavailable":raise
            else:ready_since=None
            time.sleep(.5)
        raise RuntimeError("native-ready-before-input-timeout")
    def wait(self,name,timeout=30,skip_video=False):
        ref=self.templates[name];deadline=time.monotonic()+timeout;best=-1;best_details={};last_skip=time.monotonic()
        while time.monotonic()<deadline:
            try:image=self.capture()
            except RuntimeError as e:
                if str(e)!="owned-window-unavailable":raise
                time.sleep(.5);continue
            score,threshold,details=stage_evidence(name,image,ref)
            if score>best:best=score;best_details=details
            if score>=threshold:
                self.report["wizard"].append({"stage":name,"score":round(score,4),**details})
                print("UNITY_R24_WIZARD "+json.dumps(self.report["wizard"][-1]),flush=True)
                return image
            if skip_video and self.report.get("startup_ready_before_input") and time.monotonic()-last_skip>5:
                self.key("space");last_skip=time.monotonic()
            time.sleep(.5)
        self.report["last_template"]={"name":name,"best":round(best,4),**best_details}
        raise RuntimeError("wizard-template:"+name)
    def choose_pair(self,left,right,label,timeout=25):
        deadline=time.monotonic()+timeout;best=-1
        while time.monotonic()<deadline:
            image=self.capture()
            score,point=find_button_pair(image,self.buttons[left],self.buttons[right])
            best=max(score,best)
            if point is not None and score>=.84:
                entry={"stage":label,"score":round(score,4),"input":"mouse","button":left}
                self.report["wizard"].append(entry)
                print("UNITY_R24_WIZARD "+json.dumps(entry),flush=True)
                self.click(*point)
                return
            time.sleep(.4)
        self.report["last_button_pair"]={"stage":label,"best":round(best,4)}
        raise RuntimeError("native-button-pair:"+label)
    def failure_diagnostics(self):
        # One bounded image of the PID-owned game client; never the desktop,
        # profile, model, source file, or any account information.
        from PIL import Image
        self.report["native_failure_signals"]={k:v for k,v in native.signals(self.paths,self.root).items()
            if k in ("arena2_validated","content_reader","hud_initialized","exceptions","fatal",
                     "exception_stacks","log_hints","native_stack_symbols","texture_read_error")}
        if self.last_frame is None:return
        self.report["last_screen_matches"]={k:round(template_score(self.last_frame,v),4) for k,v in self.templates.items()}
        self.report["last_screen_sha256"]=hashlib.sha256(self.last_frame.tobytes()).hexdigest()
        buf=io.BytesIO()
        self.last_frame.resize((320,200),Image.Resampling.LANCZOS).save(buf,format="JPEG",quality=78)
        if len(buf.getvalue())<=48000:
            print("UNITY_R24_FAILURE_CLIENT_JPEG "+base64.b64encode(buf.getvalue()).decode("ascii"),flush=True)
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
        self.wait_native_ready()
        self.wait("title",120,skip_video=True);self.click(145,106)
        self.wait("race");self.click(*self.race)
        self.choose_pair("yes","no","race-confirmed")
        self.choose_pair("male","female","gender-confirmed")
        self.wait("class-route");self.panel_click("class-route",90,62)
        self.wait("class");self.panel_click("class",75,32,2)
        self.choose_pair("yes","no","class-confirmed")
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
        self.report["character_summary_confirmed"]=True
    def dialogue(self,label,expected,other,anchors,timeout=60,before=()):
        deadline=time.monotonic()+timeout;best=0.0;best_text="";best_panel=-1.0;best_details={};seen=set()
        dismissed=self.report.setdefault("dismissed_native_messages",[])
        while time.monotonic()<deadline:
            image=self.capture()
            panel_score,box,corners=find_parchment(image,self.parchment)
            best_panel=max(best_panel,panel_score)
            if box is None or panel_score<.80:
                time.sleep(.65);continue
            pair_score,point=find_button_pair(image,self.buttons["yes"],self.buttons["no"])
            has_choices=point is not None and pair_score>=.84
            if has_choices and not (box[0]<=point[0]<box[2] and box[1]<=point[1]<box[3]):
                time.sleep(.65);continue
            crop=text_crop(image,box,point if has_choices else None)
            key=hashlib.sha256(crop.tobytes()).hexdigest()
            if key in seen or len(seen)>=128:
                time.sleep(.7);continue
            seen.add(key)
            candidates=ocr(crop,"eng+spa")
            for text in candidates:
                details=text_evidence(text,expected,other,anchors)
                score=details["ordered_token_recall"]
                if score>best:
                    best=score;best_text=text[:1200]
                    best_details={**details,"native_choice_pair_score":round(pair_score,4),"native_choices_present":has_choices}
                # A prompt is never accepted from an unbuttoned story window.
                if has_choices and details["accepted"]:
                    entry={"message":label,**details,
                           "expected_tokens":len(normalized(expected)),"ocr_text":text.strip(),
                           "frame_sha256":key,"visible_text":True,
                           "native_parchment_score":round(panel_score,4),
                           "native_choice_pair_score":round(pair_score,4)}
                    self.report["dialogues"].append(entry)
                    print("UNITY_R24_NATIVE_DIALOGUE "+json.dumps(entry,ensure_ascii=True),flush=True)
                    return image
            # The narrative and page 1 use the real Say action without buttons.
            # Dismiss only a known source message, after independent UI and
            # content proof. Never send Return to an unknown/default-No prompt.
            if not has_choices:
                accepted=None
                for previous,authored,keys in before:
                    if any(v["message"]==previous for v in dismissed):continue
                    for text in candidates:
                        if evidence_text(text,authored,expected,keys,threshold=.62):
                            accepted=(previous,text,coverage(text,authored));break
                    if accepted is not None:break
                if accepted is not None:
                    previous,text,score=accepted
                    entry={"message":previous,"ordered_token_recall":round(score,4),
                           "ocr_text":text.strip(),"native_parchment_score":round(panel_score,4),
                           "frame_sha256":key,"choice_pair_absent":True}
                    # Source Quest.ShowMessagePopup sets ClickAnywhereToClose.
                    self.click((box[0]+box[2])/2,(box[1]+box[3])/2)
                    dismissed.append(entry)
                    print("UNITY_R24_DISMISSED_NATIVE_MESSAGE "+json.dumps(entry,ensure_ascii=True),flush=True)
            time.sleep(.65)
        self.report["last_dialogue"]={"message":label,"best_ordered_token_recall":round(best,4),
            "best_native_reading":best_text,"best_native_parchment_score":round(best_panel,4),
            "unique_native_text_frames":len(seen),"best_text_evidence":best_details}
        raise RuntimeError("dialogue-not-verified:"+str(label))

def run_player(player,root,profiles,arena,plan,raw,intro_raw,mode,report,env):
    log=root/"unity-engine.log";paths=native.log_paths(player,root,profiles)
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
          "-popupwindow","-force-glcore","-logFile",str(log)]
    with (root/"stdout.log").open("wb") as stdout:
        proc=subprocess.Popen(args,cwd=player.parent,env=env,stdout=stdout,stderr=subprocess.STDOUT)
        try:
            driver=Driver(proc,arena,paths,root,report)
            driver.create_character()
            source=quest.parse(raw)
            english=" ".join(source[1010][1]);spanish=" ".join(plan["messages"]["1010"])
            intro=centered_message(intro_raw,"_BRISIEN",1025)
            page1=centered_message(raw,"_TUTOR__",1012)
            known_intro=("_BRISIEN.1025",intro,("daggerfall","storm","cave"))
            known_page1=("_TUTOR__.1012",page1,("keybinds","controls","weapon"))
            if mode=="translated":
                driver.dialogue(1010,spanish,english,("tutorial actualizado","jugabilidad","quieres usar"),
                    timeout=360,before=(known_intro,))
                report["first_native_translation"]=True
                driver.choose_pair("yes","no","tutorial-accepted")
                first=" ".join(source[1013][1]);second=" ".join(plan["messages"]["1013"])
                driver.dialogue(1013,second,first,("inventario","armadura","F6"),
                    timeout=100,before=(known_intro,known_page1))
                report["native_choice_advanced"]=True
            else:
                driver.dialogue(1010,english,spanish,("updated tutorial","basics of gameplay","want to use"),
                    timeout=360,before=(known_intro,))
                report["original_native_dialogue"]=True
            report["native_ready"]=native.ready(driver.check())
            if not report["native_ready"]:raise RuntimeError("native-readiness-lost")
        except Exception:
            if "driver" in locals():
                try:driver.failure_diagnostics()
                except Exception as diagnostic_error:
                    report["diagnostic_error"]=type(diagnostic_error).__name__+":"+str(diagnostic_error)[:120]
            raise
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
    report={"schema":"unity-r24-native-gameplay-fix6-v1","mode":a.mode,"pass":False,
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
            intro_source=inside(game,BRISIEN_REL);intro_raw=intro_source.read_bytes()
            centered_message(intro_raw,"_BRISIEN",1025);centered_message(raw,"_TUTOR__",1012)
            plan=approved_plan(raw,record)
            target=game/quest.DEST
            if target.exists() or target.is_symlink():raise RuntimeError("preexisting-localization")
            target.parent.mkdir(parents=True,exist_ok=True)
            tracked={p:digest(p) for p in (player,menu,source,intro_source,inside(game,"DaggerfallUnity_Data/Managed/Assembly-CSharp.dll"))}
            tracked.update({p:digest(p) for p in arena.iterdir() if ordinary(p)})
            report.update({"data_files":inventory["data_files"],"data_archive_sha256":data["archive_sha256"],
                           "world_assets_verified":data["world_assets_verified"],
                           "excluded_flat_extension_counts":data["excluded_flat_extension_counts"],
                           "model_provenance_run":record["run_id"],"model_provenance_job":record["job_id"],
                           "prepared_messages":len(plan["messages"]),"new_neural_inferences":0})
            print("UNITY_R24_WORLD_DATA "+json.dumps(data["world_assets_verified"],sort_keys=True),flush=True)
            print("UNITY_R24_EXCLUDED_EXTENSIONS "+json.dumps(data["excluded_flat_extension_counts"],sort_keys=True),flush=True)
            profiles=native.settings(player,gamefiles,root,"linux-copy")
            installed=False
            try:
                if a.mode=="translated":
                    if quest.publish(game,raw,plan)!="installed":raise RuntimeError("native-quest-publish")
                    installed=True
                    if target.read_bytes()!=quest.render(raw,plan):raise RuntimeError("native-sidecar-bytes")
                from visual_probe import clean_environment
                with isolated_audio(root,clean_environment("linux",root),report) as env:
                    run_player(player,root,profiles,arena,plan,raw,intro_raw,a.mode,report,env)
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
