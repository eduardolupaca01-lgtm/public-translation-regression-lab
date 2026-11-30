"""Native dialog evidence and positive game-start proof for the public 0.8-alpha fixture.

Publisher Confirmation_Popup: centered 1000x600, two 300x80 controls,
spacing 30, in horizontal order. Canvas-MainMenu matches 1080 height.
Regions derived from these source assets are search hints, not clicks.
"""
import hashlib
import re
import time
from PIL import Image, ImageOps, ImageChops, ImageFilter, ImageStat
from visual_ocr import MAX_PIXELS, assess_region, recognized_words
from evidence import words

SOURCE_PROOF={
    "popup_prefab_blob":"e2ced1cdfd50ccf7ad8ee873225ccd22569795b4",
    "canvas_prefab_blob":"e845997498b3f68402fcc69e307732885f2ac06f",
    "button_prefab_blob":"a2c6875b7a56cdba66f51d61ad74e35ee2196377",
}
EMPTY_SHA=hashlib.sha256(b"").hexdigest()
MAX_LOG=4*1024*1024

def popup_regions(width,height):
    if not (0<width*height<=MAX_PIXELS and width>=height*.9):
        raise ValueError("popup-client-size")
    scale=height/1080
    cx,cy=width/2,height/2
    def box(x0,y0,x1,y1):
        return (max(0,int(cx+x0*scale)),max(0,int(cy+y0*scale)),
                min(width,int(cx+x1*scale)+1),min(height,int(cy+y1*scale)+1))
    # Description center +15 in Unity coordinates, 930x330.
    # Horizontal button row offset -230.41243; 300x80, spacing 30.
    regions={"warning":box(-485,-195,485,170),
             "confirm":box(-325,185,-5,280),
             "continue":box(5,185,325,280)}
    if any(r[0]>=r[2] or r[1]>=r[3] for r in regions.values()):
        raise ValueError("popup-region")
    return regions

def frame_change(original,current):
    if original.size!=current.size:
        return 0.0
    bounds=popup_regions(*current.size)
    box=(min(r[0] for r in bounds.values()),min(r[1] for r in bounds.values()),
         max(r[2] for r in bounds.values()),max(r[3] for r in bounds.values()))
    a=original.crop(box).convert("L")
    b=current.crop(box).convert("L")
    return float(ImageStat.Stat(ImageChops.difference(a,b)).mean[0])

def read_popup(reader,img,confirm,continue_text,deadline,other_confirm='New game',other_continue='Continue'):
    """Read warning and both actual buttons on the SAME captured frame."""
    regions=popup_regions(*img.size)
    expected={"warning":"erased","confirm":confirm,"continue":continue_text}
    hits,diagnostics={},[]
    complete=True
    for key,region in regions.items():
        grey=ImageOps.autocontrast(img.crop(region).convert("L"))
        variants=[("grey",grey,11 if key=="warning" else 7),
                  ("bright",grey.point(lambda v:0 if v>=200 else 255),6 if key=="warning" else 7),
                  ("local",ImageChops.subtract(grey,grey.filter(ImageFilter.GaussianBlur(4)),
                       offset=128).point(lambda v:0 if v>=150 else 255),11 if key=="warning" else 7)]
        completed=0
        for variant_name,variant,psm in variants:
            factor=2 if key!="warning" and 4*variant.width*variant.height<=MAX_PIXELS else 1
            if factor==2:
                variant=variant.resize((2*variant.width,2*variant.height),Image.Resampling.BICUBIC)
            name="popup-"+key+"-"+variant_name
            tsv=reader.read(variant,psm,min(deadline,time.monotonic()+8),name)
            if tsv is None:
                continue
            completed+=1
            opposite=[] if key=="warning" else (
                [other_confirm,continue_text,other_continue] if key=="confirm"
                else [other_continue,confirm,other_confirm])
            # English control baseline must not reject its own expected text.
            opposite=[p for p in opposite if words(p)!=words(expected[key])]
            found,wrong,ambiguous=assess_region(tsv,{key:expected[key]},opposite,region,factor)
            diagnostics.append({"variant":name,"region":list(region),"recognized":list(found),
                                "opposite":sorted(wrong),"ambiguous":sorted(ambiguous),
                                "actual_words":recognized_words(tsv)})
            if wrong or ambiguous:
                return {"hits":hits,"conflict":True,"complete":False,"diagnostics":diagnostics}
            if key in found:
                hits[key]=found[key]
                break
        # Negative evidence requires two real completed reads per region.
        if key not in hits and completed<2:
            complete=False
    return {"hits":hits,"conflict":False,"complete":complete,"diagnostics":diagnostics}

def fresh_save_marker(log,offset):
    if not log.is_file():
        return False
    end=log.stat().st_size
    if not 0<=offset<=end or end-offset>MAX_LOG:
        raise ValueError("native-save-log-range")
    with log.open("rb") as f:
        f.seek(offset)
        raw=f.read(MAX_LOG+1)
    if len(raw)>MAX_LOG:
        raise ValueError("native-save-log-size")
    return bool(re.search(rb"(?m)^Save successful[ \t]*\r?$",raw))

def new_save_state(seed,state):
    # StartGame writes an empty file before SaveSystem moves it to backup
    # and writes valid location JSON. The initial synthetic seed cannot pass.
    return (set(seed)=={"save.chop"} and set(state)=={"save.chop","save.chop.bak"}
            and state["save.chop.bak"]==EMPTY_SHA
            and state["save.chop"]!=EMPTY_SHA and state!=seed)

def wait_native_start(proc,log,offset,seed,actual_save,timeout=180):
    deadline=time.monotonic()+timeout
    last=None
    while time.monotonic()<deadline:
        if proc.poll() is not None:
            raise RuntimeError("player-exited-before-native-save")
        if fresh_save_marker(log,offset):
            try:
                state=actual_save()
            except (OSError,ValueError,RuntimeError):
                state={}
            if new_save_state(seed,state):
                if state==last:
                    return state
                last=dict(state)
            else:
                last=None
        time.sleep(.8)
    raise RuntimeError("new-game-click-did-not-produce-native-save")
