"""Native-frame translation tracking, with rejection of incomplete tracks."""
from __future__ import annotations
import base64,bisect,math
from functools import lru_cache
import cv2,numpy as np
from direct_core import grow,local_repair,combine_patch,text_layer
from fresh_render import bright_color
from recovery_export import fill_small_outline_holes

@lru_cache(maxsize=96)
def decode_template(encoded):
    b=base64.b64decode(encoded,validate=True)
    m=cv2.imdecode(np.frombuffer(b,np.uint8),cv2.IMREAD_GRAYSCALE)
    if m is None or m.size>4096*2160 or int((m>0).sum())<8:raise ValueError("Plantilla de glifos insuficiente")
    return (m>0).astype(np.uint8)

def expected(c,t):
    anchors=c["anchors"];times=[a["t"] for a in anchors];i=bisect.bisect_left(times,t)
    if i==0:return anchors[0]["rect"],anchors[0]
    if i==len(times):return anchors[-1]["rect"],anchors[-1]
    a,b=anchors[i-1],anchors[i];f=(t-a["t"])/(b["t"]-a["t"])
    return [(1-f)*x+f*y for x,y in zip(a["rect"],b["rect"])],a if f<=.5 else b

def locate(frame,c,t):
    h,w=frame.shape[:2];r,ref=expected(c,t)
    x0,y0,x1,y1=[round(v*k) for v,k in zip(r,(w,h,w,h))]
    tw,th=x1-x0,y1-y0
    if tw<8 or th<8 or tw*th>.26*w*h or th>.32*h:raise ValueError("Caja de texto no verificable")
    m=cv2.resize(decode_template(ref["mask"]),(tw,th),interpolation=cv2.INTER_NEAREST)
    if m.sum()<8 or m.sum()>.65*m.size:raise ValueError("Plantilla poco especifica")
    dx=max(6,min(round(w*.045),round(th*.65)));dy=max(6,min(round(h*.045),round(th*.65)))
    sx,sy=max(0,x0-dx),max(0,y0-dy);ex,ey=min(w,x1+dx),min(h,y1+dy)
    search=bright_color(frame[sy:ey,sx:ex])
    if search.shape[0]<th or search.shape[1]<tw:raise ValueError("Texto fuera de imagen")
    score=cv2.matchTemplate(search.astype(np.float32),m.astype(np.float32),cv2.TM_CCOEFF_NORMED)
    yy,xx=np.mgrid[:score.shape[0],:score.shape[1]]
    penalty=.06*((xx+sx-x0)**2/max(1,dx*dx)+(yy+sy-y0)**2/max(1,dy*dy))
    _,_,_,(px,py)=cv2.minMaxLoc(score-penalty.astype(np.float32))
    score_value=float(score[py,px]);x,y=sx+px,sy+py
    current=bright_color(frame[y:y+th,x:x+tw])
    coverage=float((m&current).sum()/max(1,m.sum()))
    if not math.isfinite(score_value) or score_value<.53 or coverage<.79:
        raise ValueError("Seguimiento no confirmado en fotograma")
    # Include antialiased edges and whole connected glyphs that meet the matched template.
    n,labels,stats,_=cv2.connectedComponentsWithStats(current,connectivity=8)
    support=grow(m,2);core=m.copy()
    for i in range(1,n):
        comp=labels==i
        if (support&comp).sum()>=max(1,.12*stats[i,cv2.CC_STAT_AREA]):
            if stats[i,cv2.CC_STAT_AREA]>.35*m.size:raise ValueError("Fondo brillante confundido con letras")
            core[comp]=1
    radius=max(3,min(9,round(th*.14)))
    # Local context for removal and Spanish text (not a solid rectangle).
    margin=max(12,round(h*.045),radius*3)
    a,b=max(0,x-margin),max(0,y-margin);d,e=min(w,x+tw+margin),min(h,y+th+margin)
    roi=np.zeros((e-b,d-a),np.uint8);roi[y-b:y-b+th,x-a:x-a+tw]=core
    roi=grow(fill_small_outline_holes(roi,radius),radius)
    if roi.sum()>.42*roi.size or roi.sum()>.08*w*h:raise ValueError("Mascara excesiva")
    return (a,b,d,e),(x,y,tw,th),roi,m,score_value

def make_tracked_block(frames,times,cues,w,h,y,work,neural,fps,aggressive=False):
    if y!=0:raise ValueError("Tracking requiere pantalla completa")
    count=len(times);shape=(count,h,w,4);raw=work/"rgba.raw"
    with raw.open("wb") as f:f.truncate(math.prod(shape))
    patches=np.memmap(raw,dtype=np.uint8,mode="r+",shape=shape)
    failures=[];rendered=[];stats={"fragments":0,"patched_frames":0,"temporal_pixels":0,"local_or_neural_pixels":0}
    touched=set()
    try:
        for c in cues:
            j=c["id"];lo=bisect.bisect_left(times,c["start"]);hi=bisect.bisect_left(times,c["end"])
            if hi<=lo:continue
            pending=[];ct=cs=0;positions=[]
            try:
                for i in range(lo,hi):
                    bounds,loc,mask,core,conf=locate(frames[i],c,times[i])
                    a,b,d,e=bounds;x,y0,tw,th=loc;im=frames[i,b:e,a:d]
                    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
                    clean=cv2.inpaint(gray,mask,3,cv2.INPAINT_TELEA)
                    yy,xx=np.mgrid[:e-b,:d-a].astype(np.float32)
                    donors=[]
                    for k in sorted({k for k in (lo-1,lo-3,hi,hi+2,0,count-1) if 0<=k<count and not lo<=k<hi},key=lambda k:abs(k-i))[:3]:
                        other=frames[k,b:e,a:d];og=cv2.cvtColor(other,cv2.COLOR_BGR2GRAY)
                        dm=grow(bright_color(other),4)
                        donors.append((other,dm,og,cv2.inpaint(og,dm,3,cv2.INPAINT_TELEA),abs(times[k]-times[i])>.85))
                    repaired,u,v=local_repair(im,mask,donors,gray,clean,(xx,yy),neural,aggressive)
                    # Reject if the old bright glyph pattern is still present.
                    old_region=im[y0-b:y0-b+th,x-a:x-a+tw]
                    new_region=repaired[y0-b:y0-b+th,x-a:x-a+tw]
                    retained=(bright_color(new_region)&core).sum()/max(1,core.sum())
                    change=float(np.abs(new_region.astype(np.int16)-old_region.astype(np.int16))[core>0].mean())
                    if retained>.45 and change<45:raise ValueError("Restos del texto original")
                    local={**c,"rect":[(x-a)/(d-a),y0/h,(x-a+tw)/(d-a),(y0+th)/h]}
                    layer=text_layer(local,d-a,e-b,b,h);patch=combine_patch(repaired,mask,layer)
                    # Distinct lines can coexist, but never overwrite another patch.
                    if np.any((patch[:,:,3]>0)&(patches[i,b:e,a:d,3]>0)):raise ValueError("Textos solapados")
                    pending.append((i,a,b,d,e,patch));ct+=u;cs+=v
                    positions.append([x,y0,tw,th])
                for i,a,b,d,e,patch in pending:
                    region=patches[i,b:e,a:d];sel=patch[:,:,3]>0;region[sel]=patch[sel];touched.add(i)
                stats["fragments"]+=1;stats["temporal_pixels"]+=ct;stats["local_or_neural_pixels"]+=cs
                rendered.append({"id":j,"frames":hi-lo,"positions":positions})
            except (ValueError,RuntimeError,OSError,TypeError,cv2.error) as exc:
                failures.append({"id":j,"start":c["start"],"end":c["end"],"reason":str(exc)[:180]})
        patches.flush()
    finally:patches._mmap.close()
    stats["patched_frames"]=len(touched)
    return raw,{**stats,"rendered":rendered,"review":failures}

def complete_tracks(cues,times,rows):
    counts={c["id"]:0 for c in cues};bad=set()
    for row in rows:
        for item in row.get("review",[]):bad.add(item["id"])
        for item in row.get("rendered",[]):counts[item["id"]]=counts.get(item["id"],0)+item["frames"]
    for c in cues:
        n=bisect.bisect_left(times,c["end"])-bisect.bisect_left(times,c["start"])
        if n<=0 or counts[c["id"]]!=n:bad.add(c["id"])
    return [c for c in cues if c["id"] not in bad],sorted(bad)
