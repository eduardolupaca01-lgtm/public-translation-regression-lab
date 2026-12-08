"""Fresh preview: local color-aware masks anywhere in a frame, no black band.

Conservative experimental segmentation; reject uncertain regions instead of
painting a rectangle over them. Output is checked against original YUV pixels.
"""
from __future__ import annotations
import bisect,math,subprocess,contextlib
from functools import lru_cache
from pathlib import Path
import cv2,numpy as np
from direct_core import grow,local_repair,combine_patch,text_layer
from recovery_export import fill_small_outline_holes

def bright_color(im):
    hi=im.max(axis=2);lo=im.min(axis=2)
    return ((lo>=185)|((hi>=170)&((hi-lo)>=55))).astype(np.uint8)

def color_core(im,box):
    x0,y0,x1,y1=box
    region=im[y0:y1,x0:x1]
    out=np.zeros(im.shape[:2],np.uint8)
    if not region.size:return out
    m=bright_color(region)
    count,labels,stats,_=cv2.connectedComponentsWithStats(m,connectivity=8)
    selected=np.zeros(m.shape,np.uint8)
    max_h=region.shape[0];max_w=region.shape[1]
    for i in range(1,count):
        _,_,cw,ch,area=map(int,stats[i])
        # Keep character-shaped contrast, not broad flat bright background.
        if not (3<=area<=max(80,max_h*max_h*2) and 2<=ch<=max_h and cw<=max(12,ch*6) and area<.30*max_h*max_w):continue
        selected[labels==i]=1
    out[y0:y1,x0:x1]=selected
    return out

def candidate_geometry(c,w,h):
    r=list(map(float,c["rect"]))
    if len(r)!=4 or not 0<=r[0]<r[2]<=1 or not 0<=r[1]<r[3]<=1:
        raise ValueError("Caja OCR invalida")
    # A merged OCR box spanning multiple unrelated screen areas is not safe.
    if r[3]-r[1]>.32 or (r[2]-r[0])*(r[3]-r[1])>.26:
        raise ValueError("Caja OCR demasiado amplia; separar lineas antes de editar")
    margin=max(14,round(h*.045));x0=max(0,math.floor(r[0]*w)-margin)
    y0=max(0,math.floor(r[1]*h)-margin);x1=min(w,math.ceil(r[2]*w)+margin)
    y1=min(h,math.ceil(r[3]*h)+margin)
    box=(max(0,math.floor(r[0]*w)-4-x0),max(0,math.floor(r[1]*h)-4-y0),
         min(x1-x0,math.ceil(r[2]*w)+4-x0),min(y1-y0,math.ceil(r[3]*h)+4-y0))
    if min(x1-x0,y1-y0)<12:raise ValueError("Caja pequena")
    rc={**c,"rect":[(r[0]*w-x0)/(x1-x0),r[1],(r[2]*w-x0)/(x1-x0),r[3]]}
    layer=text_layer(rc,x1-x0,y1-y0,y0,h)
    return (x0,y0,x1,y1),box,layer

def make_wide_block(frames,times,cues,w,h,y,work,neural,fps,aggressive=False):
    if y!=0:raise ValueError("Perfil amplio requiere coordenadas de pantalla completa")
    count=len(times);shape=(count,h,w,4);raw=work/"rgba.raw"
    with raw.open("wb") as f:f.truncate(math.prod(shape))
    patches=np.memmap(raw,dtype=np.uint8,mode="r+",shape=shape)
    occupied=np.zeros(count,np.bool_);failures=[];rendered=[]
    stats={"fragments":0,"patched_frames":0,"temporal_pixels":0,"local_or_neural_pixels":0}
    radius=max(2,min(5,round(h*.0045)))
    try:
        for c in cues:
            j=c["id"];lo=bisect.bisect_left(times,c["start"]);hi=bisect.bisect_left(times,c["end"])
            if hi<=lo:continue
            first=end=None
            try:
                (x0,y0,x1,y1),box,layer=candidate_geometry(c,w,h)
                ims=frames[:,y0:y1,x0:x1]
                picks=np.unique(np.linspace(lo,hi-1,min(7,hi-lo),dtype=int))
                st=(np.stack([color_core(ims[i],box) for i in picks]).mean(axis=0)>=.55).astype(np.uint8)
                support=int(st.sum())
                if support<8:raise ValueError("Glifos de color no confirmados")
                allowed=grow(st,2)
                ids=[i for i in range(lo,hi) if int((color_core(ims[i],box)&st).sum())>=max(5,.55*support)]
                if not ids or len(ids)!=ids[-1]-ids[0]+1 or len(ids)<.55*(hi-lo):raise ValueError("Glifos/timing inestables")
                first,end=ids[0],ids[-1]+1
                if occupied[first:end].any():raise ValueError("Dialogos superpuestos")
                # Keep rollback local; another cue is never overwritten.
                yy,xx=np.mgrid[:y1-y0,:x1-x0].astype(np.float32);grid=(xx,yy)
                @lru_cache(maxsize=8)
                def context(i):
                    im=ims[i];g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
                    if first<=i<end:
                        m=grow(fill_small_outline_holes((color_core(im,box)&allowed)|st,radius),radius)
                    else:m=np.zeros(g.shape,np.uint8)
                    donor=grow(bright_color(im),radius+1)|m
                    clean=cv2.inpaint(g,m,3,cv2.INPAINT_TELEA) if m.any() else g
                    return g,m,donor,clean
                ct=cs=0
                try:
                    for i in range(first,end):
                        g,m,_,clean=context(i)
                        if m.sum()>.34*m.size or m.sum()>.065*w*h:raise ValueError("Mascara de color demasiado amplia")
                        candidates=sorted({k for k in (first-1,first-3,end,end+2,0,count-1)
                                           if 0<=k<count and not first<=k<end},key=lambda k:abs(k-i))[:4]
                        donors=[]
                        for k in candidates:
                            og,_,dm,oc=context(k);donors.append((ims[k],dm,og,oc,abs(times[k]-times[i])>.85))
                        restored,a,b=local_repair(ims[i],m,donors,g,clean,grid,neural,aggressive)
                        patches[i,y0:y1,x0:x1]=combine_patch(restored,m,layer);ct+=a;cs+=b
                    occupied[first:end]=True
                    stats["fragments"]+=1;stats["patched_frames"]+=end-first
                    stats["temporal_pixels"]+=ct;stats["local_or_neural_pixels"]+=cs
                    rendered.append({"id":j,"frames":end-first,"rect_px":[x0,y0,x1,y1]})
                    if first!=lo or end!=hi:failures.append({"id":j,"reason":"Intervalo recortado por seguridad"})
                except (ValueError,RuntimeError,OSError,cv2.error):
                    patches[first:end,y0:y1,x0:x1]=0
                    raise
                finally:context.cache_clear()
            except (ValueError,RuntimeError,OSError,cv2.error,TypeError) as e:
                failures.append({"id":j,"start":c["start"],"end":c["end"],"reason":str(e)[:160]})
        patches.flush()
    finally:patches._mmap.close()
    return raw,{**stats,"rendered":rendered,"review":failures}

def read_exact(stream,n):
    buf=bytearray(n);view=memoryview(buf);offset=0
    while offset<n:
        got=stream.readinto(view[offset:])
        if not got:raise ValueError("Fotograma incompleto en la verificacion")
        offset+=got
    return np.frombuffer(buf,dtype=np.uint8)

def verify_locality(source,dest,concat,w,h,count,ffmpeg):
    """Decode actual output, verify all pixels outside alpha+2px chroma margin.
    Compare native 8-bit YUV420 samples, not screenshots or JPEG approximations.
    """
    base=[ffmpeg,"-nostdin","-v","error","-threads","2"]
    def cmd(p):return base+["-i",str(p),"-map","0:v:0","-an","-sn","-dn","-frames:v",str(count),"-c:v","rawvideo","-threads","1","-pix_fmt","yuv420p","-f","rawvideo","pipe:1"]
    acmd=base+["-f","concat","-safe","1","-i",str(concat),"-map","0:v:0","-an","-vf","alphaextract","-frames:v",str(count),"-c:v","rawvideo","-threads","1","-pix_fmt","gray","-f","rawvideo","pipe:1"]
    procs=[];changed=0;outside_count=0;size=w*h
    try:
        for argv in (cmd(source),cmd(dest),acmd):
            procs.append(subprocess.Popen(argv,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL))
        for i in range(count):
            a,b=(read_exact(p.stdout,size*3//2) for p in procs[:2])
            alpha=read_exact(procs[2].stdout,size).reshape(h,w)
            # The chroma subsampling/interpolation footprint is bounded by 2px.
            allowed=grow((alpha>0).astype(np.uint8),2)>0
            chroma=allowed.reshape(h//2,2,w//2,2).any(axis=(1,3)).reshape(-1)
            permitted=np.concatenate((allowed.reshape(-1),chroma,chroma))
            diff=a!=b
            if np.any(diff&~permitted):raise ValueError(f"Pixeles fuera de mascara alfa cambiaron en fotograma {i+1}")
            changed+=int(np.count_nonzero(diff));outside_count+=int(np.count_nonzero(~permitted))
        for p in procs:
            if p.stdout.read(1) or p.wait(timeout=60)!=0:raise ValueError("Error de verificacion de fotogramas")
    finally:
        for p in procs:
            p.stdout.close()
            if p.poll() is None:p.kill();p.wait()
    if not changed:raise ValueError("La salida no contiene cambios visibles")
    return {"outside_alpha_margin_identical":True,"alpha_margin_pixels":2,
            "outside_samples_verified":outside_count,"changed_yuv_samples":changed}
