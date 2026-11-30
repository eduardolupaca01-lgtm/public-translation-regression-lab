"""Native pause search regions from the actual 0.8-alpha UI prefab.

The centered 1000x600 panel uses a 1920x1080 reference canvas, height
matching; its 300x80 Resume/Settings/BackToMenu controls are vertical
with 10 units spacing and center offset -93.62293. Search regions are
only hints. All acceptance/click bounds come from actual captured text.
"""
import time
from PIL import Image, ImageOps, ImageChops, ImageFilter
from visual_ocr import MAX_PIXELS, assess_region, recognized_words

SOURCE_PROOF={"pause_prefab_blob":"bd05b8849263c884154464e2fc46c77614e6a70a",
              "canvas_prefab_blob":"14da1017ffcea592cb91f5e80d0a2099a10dbbf7"}

def pause_regions(width,height):
    if not (0<width*height<=MAX_PIXELS and width>=height*.9):
        raise ValueError("pause-client-size")
    scale=height/1080
    cx,cy=width/2,height/2
    regions={}
    for i,key in enumerate(("resume","settings","back")):
        center=cy+(93.62293+(i-1)*90)*scale
        regions[key]=(max(0,int(cx-210*scale)),max(0,int(center-43*scale)),
                      min(width,int(cx+210*scale)+1),min(height,int(center+43*scale)+1))
    if any(r[0]>=r[2] or r[1]>=r[3] for r in regions.values()):
        raise ValueError("pause-region")
    return regions

def read_pause(reader,img,expected,opposite,deadline):
    if set(expected)!={"resume","settings"} or set(opposite)!=set(expected):
        raise ValueError("pause-label-scope")
    regions=pause_regions(*img.size)
    wanted=dict(expected,back="Back to Menu")
    hits,wrong,ambiguous,diagnostics={},set(),set(),[]
    complete=True
    for key,region in regions.items():
        grey=ImageOps.autocontrast(img.crop(region).convert("L"))
        variants=[("grey",grey),("bright",grey.point(lambda v:0 if v>=200 else 255)),
                  ("local",ImageChops.subtract(grey,grey.filter(ImageFilter.GaussianBlur(4)),
                       offset=128).point(lambda v:0 if v>=150 else 255))]
        count=0
        for name,variant in variants:
            scale=2 if 4*variant.width*variant.height<=MAX_PIXELS else 1
            if scale==2:
                variant=variant.resize((2*variant.width,2*variant.height),Image.Resampling.BICUBIC)
            variant_name="pause-"+key+"-"+name
            tsv=reader.read(variant,7,min(deadline,time.monotonic()+6),variant_name)
            if tsv is None:
                continue
            count+=1
            other=[] if key=="back" else [opposite[key]]
            found,foreign,ambig=assess_region(tsv,{key:wanted[key]},other,region,scale)
            diagnostics.append({"variant":variant_name,"region":list(region),
                    "recognized":list(found),"opposite":sorted(foreign),
                    "ambiguous":sorted(ambig),"actual_words":recognized_words(tsv)})
            wrong.update(foreign);ambiguous.update(ambig)
            if foreign or ambig:
                break
            if key in found:
                hits.update(found)
                break
        if key not in hits and count<2:
            complete=False
    marker=hits.pop("back",None)
    return {"hits":hits,"opposite":sorted(wrong),"ambiguous":sorted(ambiguous),
            "marker":marker,"complete":complete,"diagnostics":diagnostics}

def has_pause_signal(result):
    return bool(result["hits"] or result["opposite"] or result["ambiguous"] or result["marker"])

def accepted(result,expected):
    return (set(result["hits"])==set(expected) and
            not result["opposite"] and not result["ambiguous"])
