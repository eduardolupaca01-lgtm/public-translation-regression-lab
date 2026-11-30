"""Native, whole-paragraph OCR proof, never a translation source.
A positive receipt requires all expected normalized words on one actual
PID-owned frame. Punctuation/diacritics may be misread by OCR; report that
limitation. Rectangles are hints only, never invented click coordinates.
"""
import csv,io,time
from PIL import Image,ImageOps,ImageChops,ImageFilter
from evidence import words
from visual_ocr import MAX_PIXELS,recognized_words
from popup_evidence import popup_regions
from pause_evidence import pause_regions

def locate_sequence(tsv,phrase,region,scale):
    tokens=[];rects=[]
    x0,y0,x1,y1=region
    wanted=words(phrase)
    if not wanted:return []
    for row in csv.DictReader(io.StringIO(tsv),delimiter="\t"):
        try:
            if row.get("level")!="5" or float(row["conf"])<30:continue
            x,y,w,h=(int(row[k]) for k in ("left","top","width","height"))
            if not (w>0 and h>0 and x>=0 and y>=0 and x+w<=(x1-x0)*scale and y+h<=(y1-y0)*scale):continue
            for word in words(row["text"]):
                tokens.append(word)
                rects.append((x0+x//scale,y0+y//scale,x0+(x+w+scale-1)//scale,y0+(y+h+scale-1)//scale,row["text"]))
        except (ValueError,KeyError,TypeError):continue
    matches=[]
    for i in range(len(tokens)-len(wanted)+1):
        if tokens[i:i+len(wanted)]!=wanted:continue
        group=rects[i:i+len(wanted)]
        matches.append({"text":" ".join(p[4] for p in group),"word_count":len(wanted),
                        "bounds":[min(p[0] for p in group),min(p[1] for p in group),max(p[2] for p in group),max(p[3] for p in group)]})
    return matches

def pause_details(width,height):
    regions=pause_regions(width,height)
    scale=height/1080
    top=max(0,int(height/2-300*scale))
    titlebottom=regions["resume"][1]
    upper=(max(0,int(width/2-490*scale)),top,min(width,int(width/2+490*scale)+1),titlebottom)
    return dict(regions,**{"pause-title":upper,"pause-message":upper})

def read_frame(reader,img,regions,expected,opposite,deadline):
    if set(regions)!=set(expected) or set(expected)!=set(opposite):raise ValueError("r30-visual-scope")
    hits={};diagnostics=[];complete=True;conflict=False
    for key,box in regions.items():
        crop=ImageOps.autocontrast(img.crop(box).convert("L"))
        if crop.width<1 or crop.height<1:raise ValueError("r30-empty-crop")
        masks=[("grey",crop),("dark",crop.point(lambda v:0 if v<115 else 255)),
               ("bright",crop.point(lambda v:0 if v>=205 else 255))]
        completed=0
        for name,variant in masks:
            scale=2 if 4*variant.width*variant.height<=MAX_PIXELS else 1
            if scale==2:variant=variant.resize((2*variant.width,2*variant.height),Image.Resampling.BICUBIC)
            # PSM 6 reads a whole paragraph in reading order, PSM 7 a button.
            psm=6 if key in ("warning","back-warning","pause-title","pause-message") else 7
            tsv=reader.read(variant,psm,min(deadline,time.monotonic()+8),"r30-"+key+"-"+name)
            if tsv is None:continue
            completed+=1
            matches=locate_sequence(tsv,expected[key],box,scale)
            other=[] if words(expected[key])==words(opposite[key]) else locate_sequence(tsv,opposite[key],box,scale)
            diagnostics.append({"role":key,"region":list(box),"variant":name,
                                "recognized":len(matches),"opposite":len(other),"words":recognized_words(tsv,limit=60)})
            if other or len(matches)>1:conflict=True;break
            if len(matches)==1:
                hits[key]=matches[0];break
        if key not in hits and completed<2:complete=False
        if conflict:break
    return {"hits":hits,"conflict":conflict,"complete":complete,"diagnostics":diagnostics}
