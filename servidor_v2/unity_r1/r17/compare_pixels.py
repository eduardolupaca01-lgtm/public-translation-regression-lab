"""Causal screen comparison. Each changed label is tested separately.
A missing, unstable, or unrelated screen change never certifies rendering.
"""
import base64,hashlib,io
import numpy as np
from PIL import Image

def diff(a,b):
    if a.size!=b.size:raise ValueError("frame-size")
    return np.max(np.abs(np.asarray(a,dtype=np.int16)-np.asarray(b,dtype=np.int16)),axis=2)

def comparison(original,changed,restored,key):
    frames=list(original)+list(changed)+list(restored)
    if len(frames)!=6 or len({f.size for f in frames})!=1:raise ValueError("frame-shape")
    a,a2,b,b2,c,c2=frames
    w,h=a.size
    # Independent temporal stability and restoration are required; a large
    # moving scene cannot be accepted just because its pixels differ.
    stable=(diff(a,a2)<=10)&(diff(b,b2)<=10)&(diff(c,c2)<=10)
    restored_mask=(diff(a,c)<=10)&(diff(a2,c2)<=10)
    if float(np.mean(stable&restored_mask))<.95:raise RuntimeError("UNITY_R17_UNSTABLE_RESTORE")
    mask=(diff(a,b)>35)&(diff(a2,b2)>35)&stable&restored_mask
    ys,xs=np.nonzero(mask)
    if len(xs)<35:raise RuntimeError("UNITY_R17_LABEL_NOT_CHANGED:"+key)
    x0,y0,x1,y1=int(xs.min()),int(ys.min()),int(xs.max())+1,int(ys.max())+1
    # A single selected native label must change inside a small text band.
    # This does not assert glyph identity: the crop is independently reviewed.
    if (y1-y0)>.09*h or (x1-x0)>.70*w or y0<.48*h:
        raise RuntimeError("UNITY_R17_UNRELATED_PIXEL_CHANGE:"+key)
    if key=="exit" and (y0<.80*h or x0<.25*w or x1>.75*w):
        raise RuntimeError("UNITY_R17_EXIT_REGION")
    if key=="hiddenFolders" and y1>.88*h:raise RuntimeError("UNITY_R17_FOLDER_LABEL_REGION")
    pad=8
    crop=(max(0,x0-pad),max(0,y0-pad),min(w,x1+pad),min(h,y1+pad))
    # Include extra horizontal room for unchanged glyphs shared by languages.
    # Never include a full screen or directory listing.
    if key=="exit":crop=(max(0,int(.35*w)),crop[1],min(w,int(.65*w)),crop[3])
    else:crop=(max(0,x0-24),crop[1],min(w,x1+24),crop[3])
    crops=[f.crop(crop) for f in (a,b,c)]
    panel=Image.new("RGB",(crops[0].width,crops[0].height*3))
    for i,im in enumerate(crops):panel.paste(im,(0,i*im.height))
    return panel,{"stable_changed_pixels":int(len(xs)),"restoration_fraction":round(float(np.mean(stable&restored_mask)),6),
        "native_region":[x0,y0,x1,y1],"restored":True}

def save_evidence(output,key,panel,report):
    path=output/(key+".png");panel.save(path)
    raw=path.read_bytes()
    report["crop_sha256"]=hashlib.sha256(raw).hexdigest()
    if len(raw)<=150000:
        print("UNITY_R17_CROP_"+key+" "+base64.b64encode(raw).decode("ascii"),flush=True)
    return report
