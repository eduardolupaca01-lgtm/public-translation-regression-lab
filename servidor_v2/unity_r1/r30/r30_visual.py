"""Native, whole-paragraph OCR proof, never a translation source.
A positive receipt requires all expected normalized words on one actual
PID-owned frame. Punctuation/diacritics may be misread by OCR; report that
limitation. Rectangles are hints only, never invented click coordinates.
"""
import csv,io,math,time
from PIL import Image,ImageOps,ImageChops,ImageFilter,ImageStat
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

def locate_sequence(tsv,phrase,region,scale,affine=None,input_size=None):
    tokens=[];rects=[]
    x0,y0,x1,y1=region
    wanted=words(phrase)
    if not wanted:return []
    max_w,max_h=input_size or ((x1-x0)*scale,(y1-y0)*scale)
    for row in csv.DictReader(io.StringIO(tsv),delimiter="\t"):
        try:
            if row.get("level")!="5" or float(row["conf"])<30:continue
            x,y,w,h=(int(row[k]) for k in ("left","top","width","height"))
            if not (w>0 and h>0 and x>=0 and y>=0 and x+w<=max_w and y+h<=max_h):continue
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


# The publisher's selected generic button swaps its sprite, and its centered
# white TMP child is smaller than the 300x80 button. Do not OCR decorations
# as though they were glyphs. The source child has sizeDelta(-55.076233,
# -38.966194) and anchoredPosition(2.3599854,-0.009994507).
CHOICE_SOURCE={
    "button_prefab_blob":"a2c6875b7a56cdba66f51d61ad74e35ee2196377",
    "popup_prefab_blob":"e2ced1cdfd50ccf7ad8ee873225ccd22569795b4",
    "button_setter_blob":"705f5e87cb1f0a252a1dac28ee9d41abd21ecd49",
    "multi_input_blob":"52b126ddb431d62b51282808cb9964b797e0f539",
    "shared_data_blob":"a5f9bade2978fa5d47debdab7a37d30c3cc70241",
    "text_rect_id":297632142728442598,
    "confirm_back_id":1402618692755456,
    "cancel_back_id":1402740012998656,
    "selection_uses_sprite_swap":True,
}
SHORT_CHOICES={("yes",),("si",),("no",)}

def choice_box(width,height,key,outer,center_only=False):
    if key not in ("confirm","continue") or outer!=popup_regions(width,height)[key]:
        raise ValueError("r30-choice-region")
    scale=height/1080
    cx=width/2+scale*((-165 if key=="confirm" else 165)+2.3599854)
    cy=height/2+scale*(230.41243+.009994507)
    half_x=72 if center_only else (300-55.076233)/2
    half_y=(80-38.966194)/2
    box=bounded_box(width,height,
        [(cx+scale*x,cy+scale*y) for x in (-half_x,half_x) for y in (-half_y,half_y)],
        6*scale)
    if not (outer[0]<=box[0]<box[2]<=outer[2] and outer[1]<=box[1]<box[3]<=outer[3]):
        raise ValueError("r30-choice-text-outside-button")
    return box

def choice_masks(crop):
    r,g,b=crop.convert("RGB").split()
    lo=ImageChops.darker(ImageChops.darker(r,g),b)
    hi=ImageChops.lighter(ImageChops.lighter(r,g),b)
    chroma=ImageChops.subtract(hi,lo)
    white=ImageChops.multiply(lo.point(lambda v:255 if v>=155 else 0),
                              chroma.point(lambda v:255 if v<=45 else 0))
    grey=ImageOps.autocontrast(crop.convert("L"))
    # Determine polarity from captured border pixels, not from the answer.
    border=ImageChops.add(
        grey.crop((0,0,grey.width,1)),
        grey.crop((0,grey.height-1,grey.width,grey.height)),scale=2)
    dark_ink=ImageOps.invert(grey) if ImageStat.Stat(border).mean[0]<127 else grey
    local=ImageChops.subtract(grey,grey.filter(ImageFilter.GaussianBlur(3)),offset=128)
    return [("neutral",ImageOps.invert(white),8),
            ("word-grey",dark_ink,8),
            ("local-light",local.point(lambda v:0 if v>=144 else 255),7),
            ("raw-line",dark_ink,13)]

def short_variants(img,key,outer):
    # All operations derive exclusively from one real captured frame.
    # Padded OCR coordinates map back into the original crop and must
    # not intersect the artificial white margin.
    for center in (True,False):
        box=choice_box(img.width,img.height,key,outer,center)
        crop=img.crop(box)
        for name,mask,psm in choice_masks(crop):
            pad=8
            padded=ImageOps.expand(mask,border=pad,fill=255)
            scale=next(s for s in (4,3,2,1) if padded.width*padded.height*s*s<=MAX_PIXELS)
            yield ("choice-"+("center-" if center else "text-")+name,
                   padded,psm,(1,0,-pad,0,1,-pad),box,scale)

def scan_variants(key,img,box,expected,opposite):
    # Keep the successful original read first; use native text subregions
    # only for the exact short choices in the stock confirmation popup.
    is_short=(key in ("confirm","continue")
        and tuple(words(expected)) in SHORT_CHOICES
        and tuple(words(opposite)) in SHORT_CHOICES
        and box==popup_regions(*img.size)[key])
    for i,(name,variant,psm,affine) in enumerate(variants_for(key,img,box)):
        scale=2 if 4*variant.width*variant.height<=MAX_PIXELS else 1
        yield name,variant,psm,affine,box,scale
        if i==0 and is_short:
            yield from short_variants(img,key,box)

def read_frame(reader,img,regions,expected,opposite,deadline):
    if set(regions)!=set(expected) or set(expected)!=set(opposite):raise ValueError("r30-visual-scope")
    hits={};diagnostics=[];complete=True;conflict=False
    for key,box in regions.items():
        if not (0<=box[0]<box[2]<=img.width and 0<=box[1]<box[3]<=img.height):
            raise ValueError("r30-region-outside-client")
        completed=0
        for name,variant,psm,affine,search_box,scale in scan_variants(
                key,img,box,expected[key],opposite[key]):
            if scale>1:variant=variant.resize((scale*variant.width,scale*variant.height),Image.Resampling.BICUBIC)
            tsv=reader.read(variant,psm,min(deadline,time.monotonic()+8),"r30-"+key+"-"+name)
            if tsv is None:continue
            completed+=1
            matches=locate_sequence(tsv,expected[key],search_box,scale,affine,variant.size)
            other=[] if words(expected[key])==words(opposite[key]) else locate_sequence(tsv,opposite[key],search_box,scale,affine,variant.size)
            diagnostics.append({"role":key,"region":list(box),"search_region":list(search_box),"variant":name,
                                "recognized":len(matches),"opposite":len(other),"psm":psm,"scale":scale,"words":recognized_words(tsv,limit=60)})
            if other or len(matches)>1:conflict=True;break
            if len(matches)==1:
                hits[key]=matches[0];break
        if key not in hits and completed<2:complete=False
        if conflict:break
    return {"hits":hits,"conflict":conflict,"complete":complete,"diagnostics":diagnostics}
