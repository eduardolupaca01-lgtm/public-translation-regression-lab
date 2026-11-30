"""Native, whole-paragraph OCR proof, never a translation source.
A positive receipt requires all expected normalized words on one actual
PID-owned frame. Punctuation/diacritics may be misread by OCR; report that
limitation. Rectangles are hints only, never invented click coordinates.
"""
import csv,io,math,time
from PIL import Image,ImageOps,ImageChops,ImageFilter
from evidence import words
from visual_ocr import MAX_PIXELS,recognized_words
from popup_evidence import popup_regions
from pause_evidence import pause_regions

# Source-derived geometry for the exact publisher's 0.8-alpha prefab.
# The title is a child of BGTitle, not inside the centered panel.
PAUSE_SOURCE={
    "prefab_blob":"bd05b8849263c884154464e2fc46c77614e6a70a",
    "canvas_blob":"14da1017ffcea592cb91f5e80d0a2099a10dbbf7",
    "panel_rect_id":4003648912980319550,
    "title_parent_rect_id":4003648912619151311,
    "title_rect_id":4003648913024668240,
    "description_rect_id":4003648913338150096,
    "title_angle_degrees":2.79,
}
TITLE_ANGLE=PAUSE_SOURCE["title_angle_degrees"]

def title_corners(width,height):
    # Centered 1000x600 panel. BGTitle top-anchored at y=-65,
    # bottom-center pivot, size 1020x100. Its TMP child is 1000x100.
    # Unity positive y points up; actual client pixels point down.
    scale=height/1080
    angle=math.radians(TITLE_ANGLE)
    c,s=math.cos(angle),math.sin(angle)
    return [(width/2+scale*(c*x-s*y),height/2-scale*(235+s*x+c*y))
            for x in (-500,500) for y in (0,100)]

def bounded_box(width,height,points,padding):
    x=[p[0] for p in points];y=[p[1] for p in points]
    box=(max(0,math.floor(min(x)-padding)),max(0,math.floor(min(y)-padding)),
         min(width,math.ceil(max(x)+padding)),min(height,math.ceil(max(y)+padding)))
    if not (0<=box[0]<box[2]<=width and 0<=box[1]<box[3]<=height):
        raise ValueError("r30-region-geometry")
    return box

def title_affine(size):
    # Output-to-input mapping for a clockwise deskew of the captured title.
    # Used for OCR only. Keep the inverse mapping for actual client bounds.
    w,h=size;cx,cy=w/2,h/2
    angle=math.radians(TITLE_ANGLE)
    c,s=math.cos(angle),math.sin(angle)
    return (c,s,cx-c*cx-s*cy,-s,c,cy+s*cx-c*cy)

def mapped_bounds(x,y,w,h,region,scale,affine=None):
    x0,y0,x1,y1=region
    if affine is None:
        return (x0+x//scale,y0+y//scale,x0+(x+w+scale-1)//scale,y0+(y+h+scale-1)//scale)
    a,b,c,d,e,f=affine
    pts=[(a*u+b*v+c,d*u+e*v+f)
         for u in (x/scale,(x+w)/scale) for v in (y/scale,(y+h)/scale)]
    # The rotated OCR box is a hint about captured pixels; reject a
    # detection whose inverse geometry leaves the captured crop.
    if any(px<0 or py<0 or px>x1-x0 or py>y1-y0 for px,py in pts):
        return None
    return (x0+math.floor(min(p[0] for p in pts)),y0+math.floor(min(p[1] for p in pts)),
            x0+math.ceil(max(p[0] for p in pts)),y0+math.ceil(max(p[1] for p in pts)))

def locate_sequence(tsv,phrase,region,scale,affine=None):
    tokens=[];rects=[]
    x0,y0,x1,y1=region
    wanted=words(phrase)
    if not wanted:return []
    for row in csv.DictReader(io.StringIO(tsv),delimiter="\t"):
        try:
            if row.get("level")!="5" or float(row["conf"])<30:continue
            x,y,w,h=(int(row[k]) for k in ("left","top","width","height"))
            if not (w>0 and h>0 and x>=0 and y>=0 and x+w<=(x1-x0)*scale and y+h<=(y1-y0)*scale):continue
            bounds=mapped_bounds(x,y,w,h,region,scale,affine)
            if bounds is None:continue
            for word in words(row["text"]):
                tokens.append(word)
                rects.append((*bounds,row["text"]))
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
    title=bounded_box(width,height,title_corners(width,height),10*scale)
    # Description: centered at Unity y=138.63992, 930x82.7203.
    message=bounded_box(width,height,
        [(width/2+x*scale,height/2-y*scale)
         for x in (-465,465) for y in (138.63992-41.36015,138.63992+41.36015)],
        8*scale)
    if title[3]>message[1] or message[3]>regions["resume"][1]:
        raise ValueError("r30-pause-regions-overlap")
    return dict(regions,**{"pause-title":title,"pause-message":message})

def variants_for(key,img,box):
    grey=ImageOps.autocontrast(img.crop(box).convert("L"))
    if grey.width<1 or grey.height<1:raise ValueError("r30-empty-crop")
    paragraph=key in ("warning","back-warning")
    psm=6 if paragraph else 7
    # Keep the proven paragraph OCR path. For short native text use a
    # single-line reader, then independent contrast and block alternatives.
    yield "grey",grey,psm,None
    yield "dark",grey.point(lambda v:0 if v<115 else 255),psm,None
    yield "bright",grey.point(lambda v:0 if v>=205 else 255),psm,None
    if not paragraph:
        local=ImageChops.subtract(grey,grey.filter(ImageFilter.GaussianBlur(4)),offset=128)
        yield "local",local.point(lambda v:0 if v>=150 else 255),7,None
    if key=="pause-title":
        # Only this rotated source title is deskewed; all clickable controls
        # keep original crop coordinates. Preserve original screenshot hash.
        matrix=title_affine(grey.size)
        straight=grey.transform(grey.size,Image.Transform.AFFINE,matrix,
                                resample=Image.Resampling.BICUBIC,fillcolor=0)
        yield "deskew-grey",straight,7,matrix
        yield "deskew-bright",straight.point(lambda v:0 if v>=205 else 255),7,matrix
        yield "deskew-block",straight,6,matrix
    if key in ("pause-title","pause-message"):
        yield "block",grey,6,None

def read_frame(reader,img,regions,expected,opposite,deadline):
    if set(regions)!=set(expected) or set(expected)!=set(opposite):raise ValueError("r30-visual-scope")
    hits={};diagnostics=[];complete=True;conflict=False
    for key,box in regions.items():
        if not (0<=box[0]<box[2]<=img.width and 0<=box[1]<box[3]<=img.height):
            raise ValueError("r30-region-outside-client")
        completed=0
        for name,variant,psm,affine in variants_for(key,img,box):
            scale=2 if 4*variant.width*variant.height<=MAX_PIXELS else 1
            if scale==2:variant=variant.resize((2*variant.width,2*variant.height),Image.Resampling.BICUBIC)
            tsv=reader.read(variant,psm,min(deadline,time.monotonic()+8),"r30-"+key+"-"+name)
            if tsv is None:continue
            completed+=1
            matches=locate_sequence(tsv,expected[key],box,scale,affine)
            other=[] if words(expected[key])==words(opposite[key]) else locate_sequence(tsv,opposite[key],box,scale,affine)
            diagnostics.append({"role":key,"region":list(box),"variant":name,
                                "recognized":len(matches),"opposite":len(other),"psm":psm,"scale":scale,"words":recognized_words(tsv,limit=60)})
            if other or len(matches)>1:conflict=True;break
            if len(matches)==1:
                hits[key]=matches[0];break
        if key not in hits and completed<2:complete=False
        if conflict:break
    return {"hits":hits,"conflict":conflict,"complete":complete,"diagnostics":diagnostics}
