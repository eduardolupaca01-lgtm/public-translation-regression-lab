"""R28 QA-only bounded TSV reader. Reuse R25's process isolation.

Coordinates always refer to the original captured client frame. Nothing
here provides a translation or substitutes a failed OCR reading.
"""
import csv
import io
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter,deque
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps,ImageChops,ImageFilter
from evidence import locate_all

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r25_win"))
from windows_ocr import reader_paths,reader_environment

MAX_PIXELS=1_000_000
MAX_TSV=512*1024
LANGUAGE="eng+spa"
HEADER={"level","page_num","block_num","par_num","line_num","word_num",
        "left","top","width","height","conf","text"}

def frame_variants(img):
    if not 0<img.width*img.height<=MAX_PIXELS:
        raise ValueError("ocr-frame-bounds")
    grey=ImageOps.autocontrast(img.convert("L"))
    # Avoid doubling a textured 3D screen (four times the work).
    # Photometric transforms preserve the original client coordinates.
    bright=grey.point(lambda x:0 if x>=220 else 255)
    return [("grey-sparse",grey,11),("bright-ink",bright,11),
            ("grey-block",grey,6)]

def valid_tsv(text):
    if not text:
        return False
    reader=csv.DictReader(io.StringIO(text),delimiter="\t")
    if not reader.fieldnames or not HEADER.issubset(reader.fieldnames):
        return False
    return all(None not in row and all(row.get(k) is not None for k in HEADER)
               for row in reader)

def assess(tsv,expected,opposite,width,height,scale=1):
    hits,wrong,ambiguous={},set(),set()
    for key,phrase in expected.items():
        matches=locate_all(tsv,phrase,width,height,scale)
        if len(matches)==1:
            hits[key]=matches[0]
        elif len(matches)>1:
            ambiguous.add(key)
    for phrase in opposite:
        if locate_all(tsv,phrase,width,height,scale):
            wrong.add(phrase)
    return hits,wrong,ambiguous

class VisualReader:
    def __init__(self,root,source_env,timeout=24):
        self.exe,self.data=reader_paths(source_env["R25_TESSERACT_EXE"],
                                         source_env["R25_TESSDATA_DIR"])
        self.root=Path(root).resolve(strict=True)
        if not self.root.is_dir() or not 1<=timeout<=45:
            raise ValueError("ocr-reader-config")
        self.env=reader_environment(source_env,self.exe,self.data)
        self.timeout=timeout
        self.counts=Counter()
        self.recent=deque(maxlen=24)

    def record(self,name,status,start):
        self.counts[status]+=1
        self.recent.append({"variant":name,"status":status,
                            "seconds":round(time.monotonic()-start,3)})

    def metrics(self):
        return {"transport":"file-tsv-no-pipes","language":LANGUAGE,
                "threads":1,"timeout":self.timeout,
                "counts":dict(self.counts),"recent":list(self.recent)}

    def read(self,img,psm,deadline,name):
        if not 0<img.width*img.height<=MAX_PIXELS or psm not in (6,7,11):
            raise ValueError("ocr-variant-bounds")
        remaining=deadline-time.monotonic()
        if remaining<1:
            return None
        with tempfile.TemporaryDirectory(prefix="ocr-",dir=self.root) as d:
            base=Path(d)
            source=base/"frame.png"
            output=base/"reading"
            img.save(source,format="PNG")
            args=[str(self.exe),str(source),str(output),"--tessdata-dir",str(self.data),
                  "-l",LANGUAGE,"--oem","1","--psm",str(psm),"tsv"]
            start=time.monotonic()
            try:
                with (base/"diagnostic.txt").open("xb") as stderr:
                    r=subprocess.run(args,env=self.env,stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,stderr=stderr,check=False,
                        timeout=min(self.timeout,max(.1,deadline-start)),
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            except subprocess.TimeoutExpired:
                self.record(name,"timeout",start)
                return None
            tsv=output.with_suffix(".tsv")
            if r.returncode:
                self.record(name,"process-error",start)
                return None
            if not tsv.is_file() or tsv.stat().st_size>MAX_TSV:
                self.record(name,"invalid-output",start)
                return None
            try:
                value=tsv.read_text(encoding="utf-8-sig")
                if not valid_tsv(value):
                    raise ValueError("invalid-tsv")
            except (UnicodeError,ValueError,csv.Error):
                self.record(name,"invalid-output",start)
                return None
            self.record(name,"completed",start)
            return value

def preflight(reader):
    # Synthetic transport check only. Never a native-game certification.
    img=Image.new("L",(800,240),255)
    font=ImageFont.truetype(str(Path(os.environ["SystemRoot"])/"Fonts"/"arial.ttf"),42)
    draw=ImageDraw.Draw(img)
    draw.text((40,32),"New Game",font=font,fill=0)
    draw.text((40,118),"Configuración",font=font,fill=0)
    expected={"english":"New Game","spanish":"Configuración"}
    deadline=time.monotonic()+60
    tsv=reader.read(img,6,deadline,"bilingual-preflight")
    hits,wrong,ambiguous=assess(tsv or "",expected,[],img.width,img.height)
    if tsv is None or set(hits)!=set(expected) or wrong or ambiguous:
        raise RuntimeError("ocr-bilingual-preflight-failed")
    return {"pass":True,"synthetic_only":True,"metrics":reader.metrics()}


# Fix1 native English receipt: these are search hints only, never proof or
# click coordinates. Subsequent sessions use the current run's actual boxes.
BASELINE_MENU={"client_size":[960,720],"labels":{
    "new game":{"bounds":[134,332,294,353]},
    "settings":{"bounds":[133,364,320,393]}}}

def label_region(observation,width,height):
    w,h=observation["client_size"]
    boxes=[x["bounds"] for x in observation["labels"].values()]
    if not boxes or not (0<w<=4000 and 0<h<=4000 and width>0 and height>0):
        raise ValueError("ocr-region-source")
    if any(len(b)!=4 or not (0<=b[0]<b[2]<=w and 0<=b[1]<b[3]<=h) for b in boxes):
        raise ValueError("ocr-region-source")
    # Give longer Spanish labels and wrapping room, on both sides.
    x0=max(0,int((min(b[0] for b in boxes)/w-.09)*width))
    y0=max(0,int((min(b[1] for b in boxes)/h-.12)*height))
    x1=min(width,int((max(b[2] for b in boxes)/w+.28)*width)+1)
    y1=min(height,int((max(b[3] for b in boxes)/h+.12)*height)+1)
    return (x0,y0,x1,y1)

def search_variants(img,stage,hint=None):
    w,h=img.size
    if not 0<w*h<=MAX_PIXELS:
        raise ValueError("ocr-frame-bounds")
    full=(0,0,w,h)
    region=label_region(hint or BASELINE_MENU,w,h) if stage=="main-menu" else (
        label_region(hint,w,h) if hint else (w//8,h//8,w-w//8,h-h//8))
    cropped=img.crop(region)
    grey=ImageOps.autocontrast(cropped.convert("L"))
    bright=grey.point(lambda v:0 if v>=210 else 255)
    local=ImageChops.subtract(grey,grey.filter(ImageFilter.GaussianBlur(5)),offset=128)
    local=local.point(lambda v:0 if v>=150 else 255)
    yield "region-bright",bright,11,region,1
    yield "region-grey",grey,6,region,1
    scale=2 if 4*local.width*local.height<=MAX_PIXELS else 1
    if scale==2:
        local=local.resize((2*local.width,2*local.height),Image.Resampling.NEAREST)
    yield "region-local-contrast",local,11,region,scale
    variants=frame_variants(img)
    for i in (1,0):
        name,image,psm=variants[i]
        yield "fallback-"+name,image,psm,full,1

def assess_region(tsv,expected,opposite,region,scale):
    x0,y0,x1,y1=region
    hits,wrong,ambiguous=assess(tsv,expected,opposite,x1-x0,y1-y0,scale)
    for hit in hits.values():
        a,b,c,d=hit["bounds"]
        hit["bounds"]=[a+x0,b+y0,c+x0,d+y0]
    return hits,wrong,ambiguous

def recognized_words(tsv,limit=24):
    """Bounded actual OCR output for diagnostics, not guessed game text."""
    rows=csv.DictReader(io.StringIO(tsv),delimiter="\t")
    out=[]
    for row in rows:
        if row.get("level")=="5" and row.get("text","").strip():
            out.append(row["text"][:60])
            if len(out)>=limit:
                break
    return out


def menu_bands(hint,width,height,keys):
    """Disjoint native line search regions from an earlier observed menu.

    Only crop hints: no assumed text and no guessed click positions.
    """
    if set(keys)!=set(hint["labels"]):
        return []
    w,h=hint["client_size"]
    common=label_region(hint,width,height)
    rows=sorted((key,[b[0]*width/w,b[1]*height/h,b[2]*width/w,b[3]*height/h])
                for key,b in ((k,v["bounds"]) for k,v in hint["labels"].items()))
    rows.sort(key=lambda item:(item[1][1]+item[1][3])/2)
    centers=[(v[1]+v[3])/2 for _,v in rows]
    bands=[]
    for i,(key,b) in enumerate(rows):
        lo=0 if i==0 else int((centers[i-1]+centers[i])/2)
        hi=height if i==len(rows)-1 else int((centers[i]+centers[i+1])/2)
        pad=max(8,int(.014*height))
        y0=max(lo,int(b[1])-pad)
        y1=min(hi,int(b[3])+pad+1)
        if y0>=y1 or y1-y0<12:
            return []
        bands.append((key,(common[0],y0,common[2],y1)))
    return bands


def read_menu_bands(reader,img,hint,expected,opposite,deadline):
    """Read exact whole labels from the SAME captured client frame."""
    hits={}
    diagnostics=[]
    bands=menu_bands(hint,img.width,img.height,expected)
    if len(bands)!=len(expected):
        return hits,False,diagnostics
    for key,region in bands:
        crop=ImageOps.autocontrast(img.crop(region).convert("L"))
        masks=[("grey",crop),
               ("bright",crop.point(lambda v:0 if v>=200 else 255)),
               ("local",ImageChops.subtract(crop,crop.filter(ImageFilter.GaussianBlur(4)),
                           offset=128).point(lambda v:0 if v>=150 else 255))]
        for name,variant in masks:
            scale=2 if 4*variant.width*variant.height<=MAX_PIXELS else 1
            if scale==2:
                variant=variant.resize((2*variant.width,2*variant.height),
                                       Image.Resampling.BICUBIC)
            variant_name="line-"+key+"-"+name
            tsv=reader.read(variant,7,min(deadline,time.monotonic()+6),variant_name)
            if tsv is None:
                continue
            found,wrong,ambiguous=assess_region(tsv,{key:expected[key]},opposite,region,scale)
            diagnostics.append({"variant":variant_name,"region":list(region),
                                "recognized":list(found),"opposite":sorted(wrong),
                                "ambiguous":sorted(ambiguous),"actual_words":recognized_words(tsv)})
            if wrong or ambiguous:
                return {},True,diagnostics
            if key in found:
                hits.update(found)
                break
    return hits,False,diagnostics
