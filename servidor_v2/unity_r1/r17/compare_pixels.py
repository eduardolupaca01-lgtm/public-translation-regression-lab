"""Causal screen comparison. Each changed label is tested separately.
A missing, unstable, or unrelated screen change never certifies rendering.
"""
import base64,hashlib,json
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
    print("UNITY_R17_OBSERVED_REGION "+json.dumps({"key":key,"frame":[w,h],
        "region":[x0,y0,x1,y1],"changed_pixels":int(len(xs))}),flush=True)
    # A single selected native label must change inside a small text band.
    # Keep the size and lower-screen constraints. Desktop-specific absolute
    # percentage assumptions do not establish which native control changed.
    if key not in ("exit","hiddenFolders"):raise ValueError("label-key")
    # Measured Linux 960x720: the folder label starts at y=337 (.468h),
    # whereas the Windows sample begins much farther down. The paired native
    # control relationship, not a fixed screen fraction, is decisive.
    minimum_y=.48 if key=="exit" else .40
    if (y1-y0)>.09*h or (x1-x0)>.70*w or y0<minimum_y*h:
        raise RuntimeError("UNITY_R17_UNRELATED_PIXEL_CHANGE:"+key)
    if key=="exit" and ((x1-x0)>.20*w or not .15*w<=(x0+x1)/2<=.85*w):
        raise RuntimeError("UNITY_R17_EXIT_REGION")
    # Retain the narrow causal band, include nearby unchanged glyphs, and
    # independently require relative layout between both isolated changes.
    pad=8
    crop=(max(0,x0-24),max(0,y0-pad),min(w,x1+24),min(h,y1+pad))
    crops=[f.crop(crop) for f in (a,b,c)]
    panel=Image.new("RGB",(crops[0].width,crops[0].height*3))
    for i,im in enumerate(crops):panel.paste(im,(0,i*im.height))
    return panel,{"stable_changed_pixels":int(len(xs)),"restoration_fraction":round(float(np.mean(stable&restored_mask)),6),
        "native_region":[x0,y0,x1,y1],"frame_size":[w,h],"restored":True}

def validate_pair(evidence):
    if set(evidence)!={"exit","hiddenFolders"}:raise ValueError("label-pair")
    exit,folders=evidence["exit"],evidence["hiddenFolders"]
    if exit["frame_size"]!=folders["frame_size"]:raise ValueError("label-frame")
    w,h=exit["frame_size"]
    x0,y0,x1,y1=exit["native_region"]
    fx0,fy0,fx1,fy1=folders["native_region"]
    if not .08*h<=y0-fy1<=.30*h or x1-x0>=fx1-fx0 or fx0>=x0:
        raise RuntimeError("UNITY_R17_RELATIVE_NATIVE_LAYOUT")
    print("UNITY_R17_RELATIVE_LAYOUT_PASS",flush=True)

def save_evidence(output,key,panel,report):
    path=output/(key+".png");panel.save(path)
    raw=path.read_bytes()
    report["crop_sha256"]=hashlib.sha256(raw).hexdigest()
    if len(raw)<=150000:
        print("UNITY_R17_CROP_"+key+" "+base64.b64encode(raw).decode("ascii"),flush=True)
    return report
