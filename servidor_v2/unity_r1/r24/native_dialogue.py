"""Recognize real native parchment and its authored message before any input.

The original release uses SPOP.RCI nine 22x22 indexed tiles. Match the
four masked corner tiles, not the game world behind them. Only OCR the
verified parchment interior. This is evidence for the QA, not a game
translation mechanism.
"""
import re
import numpy as np
from PIL import Image,ImageOps

BRISIEN_REL="DaggerfallUnity_Data/StreamingAssets/Quests/_BRISIEN.txt"

def centered_message(raw,quest_name,message_id):
    if not isinstance(raw,bytes) or not 0<len(raw)<=256*1024:
        raise ValueError("message-source-size")
    lines=raw.decode("utf-8-sig").splitlines()
    if lines.count("Quest: "+quest_name)!=1 or lines.count("QRC:")!=1 or lines.count("QBN:")!=1:
        raise ValueError("message-source-identity")
    qrc,qbn=lines.index("QRC:"),lines.index("QBN:")
    if qrc>=qbn:raise ValueError("message-source-sections")
    hits=[i for i in range(qrc+1,qbn) if re.fullmatch(r"Message:\s*"+str(message_id),lines[i].strip())]
    if len(hits)!=1:raise ValueError("message-source-id")
    out=[]
    for line in lines[hits[0]+1:qbn]:
        line=line.strip()
        if not line or line.startswith("--"):break
        if not line.startswith("<ce>"):raise ValueError("message-source-body")
        out.append(line[4:].strip())
    if not out or len(out)>24:raise ValueError("message-source-length")
    if not any(re.fullmatch(r"say\s+"+str(message_id),x.strip()) for x in lines[qbn+1:]):
        raise ValueError("message-source-not-say")
    result=" ".join(" ".join(out).split())
    if not result or any(c in result for c in "<>{}%"):raise ValueError("message-source-controls")
    return result

def tile_references(raw,palette):
    if len(raw)!=9*22*22 or len(palette) not in (768,776):
        raise ValueError("parchment-layout")
    pal=np.frombuffer(palette[-768:],dtype=np.uint8).reshape(256,3)
    refs=[]
    # Source Panel.SetBorderTextures: TL, T, TR, L, fill, R, BL, B, BR.
    # Exclude transparent index zero and the area inside the 10px text margin.
    yy,xx=np.indices((22,22))
    for i,right,bottom in ((0,False,False),(2,True,False),(6,False,True),(8,True,True)):
        p=np.frombuffer(raw[i*484:(i+1)*484],dtype=np.uint8).reshape(22,22)
        edge=((xx>=12) if right else (xx<10))|((yy>=12) if bottom else (yy<10))
        mask=(p!=0)&edge
        if int(mask.sum())<80:raise ValueError("parchment-corner-mask")
        refs.append((pal[p].astype(np.float32),mask))
    return refs

def corner_score(actual,reference,mask):
    # Independent comparison of visible original palette pixels, not a
    # learned screen or target text. Ignore transparent areas.
    a=actual[mask].astype(np.float32);b=reference[mask]
    error=float(np.mean(np.abs(a-b)))
    ag=a.mean(axis=1);bg=b.mean(axis=1)
    ag-=ag.mean();bg-=bg.mean()
    den=float(np.sqrt(np.sum(ag*ag)*np.sum(bg*bg)))
    corr=float(np.sum(ag*bg)/den) if den>1e-6 else 0.0
    # Exact flat colors also count, but disallow unrelated correlated patterns.
    return max(0.0,1.0-error/70.0) if error<8.0 else min(corr, max(0.0,1.0-error/90.0))

def find_parchment(image,refs):
    """Only centered native 22px-multiple panels; require all four corners."""
    screen=np.asarray(image.resize((320,200),Image.Resampling.NEAREST).convert("RGB"),dtype=np.uint8)
    cache={}
    def at(x,y,i):
        key=(x,y,i)
        if key not in cache:
            if x<0 or y<0 or x+22>320 or y+22>200:cache[key]=-1.0
            else:cache[key]=corner_score(screen[y:y+22,x:x+22],*refs[i])
        return cache[key]
    best=(-1.0,None,[])
    for width in range(132,309,22):
        for height in range(44,199,22):
            for dx in (-1,0,1):
                for dy in (-1,0,1):
                    x=(320-width)//2+dx;y=(200-height)//2+dy
                    x1=x+width;y1=y+height
                    if x<0 or y<0 or x1>320 or y1>200:continue
                    scores=[at(x,y,0),at(x1-22,y,1),at(x,y1-22,2),at(x1-22,y1-22,3)]
                    score=min(scores)
                    if score>best[0]:best=(score,(x,y,x1,y1),scores)
    # The runtime display should reproduce all four original corners.
    return best

def text_crop(image,box,pair_point=None):
    x0,y0,x1,y1=box
    x0+=9;y0+=9;x1-=9;y1-=9
    if pair_point is not None:y1=min(y1,pair_point[1]-9)
    if x1<=x0 or y1<=y0:raise ValueError("parchment-text-bounds")
    w,h=image.size
    return image.crop((round(x0*w/320),round(y0*h/200),round(x1*w/320),round(y1*h/200)))

def yellow_ink(image):
    """Default native text is RGB(243,239,44); parchment is brown.
    Preserve antialiased yellow glyph cores and remove textured background.
    """
    arr=np.asarray(image.convert("RGB"),dtype=np.int16)
    r,g,b=arr[:,:,0],arr[:,:,1],arr[:,:,2]
    ink=(r>=145)&(g>=138)&(g-b>=52)&(np.abs(r-g)<=55)
    if int(ink.sum())<35:return None
    out=Image.fromarray(np.where(ink,0,255).astype(np.uint8))
    bounds=ImageOps.invert(out).getbbox()
    if bounds is None:return None
    out=out.crop(bounds)
    return ImageOps.expand(out.resize((out.width*2,out.height*2),Image.Resampling.NEAREST),border=24,fill=255)

def readings(image):
    variants=[]
    ink=yellow_ink(image)
    if ink is not None:variants.append(ink)
    grey=ImageOps.autocontrast(image.convert("L"))
    variants.append(ImageOps.expand(ImageOps.invert(grey).resize((grey.width*2,grey.height*2),Image.Resampling.BICUBIC),border=24,fill=255))
    return variants
