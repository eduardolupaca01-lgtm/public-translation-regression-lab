"""Standalone R3 direct rendering. Only the subtitle region is composited."""
from __future__ import annotations
import bisect, hashlib, json, math, os, shutil, subprocess, tempfile, time
from fractions import Fraction
from pathlib import Path
from functools import lru_cache
import cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
from natural import decode_crop,glyph_core,grow,white_core,consensus,repair as r3_repair
from prepare import sha,metadata
cv2.setNumThreads(2)

def probe(p,ffprobe):
    return json.loads(subprocess.check_output([ffprobe,"-v","error","-show_streams","-show_format","-of","json",str(p)],timeout=90))
def video_stream(info):
    return [s for s in info["streams"] if s.get("codec_type")=="video" and not s.get("disposition",{}).get("attached_pic")]
def fraction(value):
    if value in (None,"N/A","0:1","0/0","0:0"):return Fraction(1)
    return Fraction(str(value).replace(":","/"))
def ticks(p,ffprobe):
    data=json.loads(subprocess.check_output([ffprobe,"-v","error","-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time","-of","json",str(p)],timeout=180))
    return [float(x["best_effort_timestamp_time"]) for x in data["frames"]]
def geometry(info):
    v=video_stream(info)
    if len(v)!=1:raise ValueError("Se requiere una pista de video")
    v=v[0]
    if v.get("pix_fmt")!="yuv420p" or v["width"]%2 or v["height"]%2:raise ValueError("Formato de pixeles no verificado: "+str(v.get("pix_fmt")))
    if v.get("tags",{}).get("rotate","0")!="0" or any(abs(float(s.get("rotation",0)))>.01 for s in v.get("side_data_list",[])):raise ValueError("Video rotado: revision")
    if not 32<=v["width"]<=4096 or not 32<=v["height"]<=2160:raise ValueError("Resolucion no compatible")
    fps=Fraction(v["avg_frame_rate"])
    if not 1<=fps<=120:raise ValueError("FPS no compatible")
    return v["width"],v["height"],fps,fraction(v.get("sample_aspect_ratio")),v
def check_cfr(ts,fps):
    if not ts or len(ts)>10800 or not all(math.isfinite(t) for t in ts):raise ValueError("PTS no validos")
    # WebM has millisecond rounding. Reject VFR rather than change cadence.
    if any(abs((t-ts[0])-i/float(fps))>.0016 for i,t in enumerate(ts)):raise ValueError("FPS variable o PTS discontinuos: revision")
    if abs(ts[0])>.030:raise ValueError("Desfase inicial no compatible")
def packet_audio(p,ffmpeg,info):
    streams=[s for s in info["streams"] if s.get("codec_type")=="audio"]
    if not streams:return ""
    return subprocess.check_output([ffmpeg,"-nostdin","-v","error","-i",str(p),"-map","0:a","-c","copy","-f","streamhash","-hash","sha256","-"],timeout=180).decode().strip()
def above_hash(p,y,ffmpeg):
    if y<2:return None
    return subprocess.check_output([ffmpeg,"-nostdin","-v","error","-threads","2","-i",str(p),"-map","0:v:0","-an","-vf",f"crop=iw:{y}:0:0","-c:v","rawvideo","-pix_fmt","yuv420p","-f","hash","-hash","sha256","-"],timeout=600).decode().strip()
def find_font():
    names=[Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/"arial.ttf",Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")]
    for p in names:
        if p.is_file():return str(p)
    raise ValueError("No se encontro Arial ni DejaVu Sans")
def wrap(text,font,width,stroke):
    lines=[];line=""
    for word in text.split():
        s=(line+" "+word).strip()
        if font.getlength(s)+2*stroke>width and line:lines.append(line);line=word
        else:line=s
    if line:lines.append(line)
    return lines
def text_layer(c,w,rh,y,h):
    rect=c["rect"];target=c["target"]
    if not isinstance(target,str) or not target.strip() or len(target)>1000:raise ValueError("Traduccion vacia/invalida")
    center_x=round((rect[0]+rect[2])*w/2);center_y=round((rect[1]+rect[3])*h/2)-y
    size=min(round(h*.048),max(13,round((rect[3]-rect[1])*h*.95)))
    fontpath=find_font();pad=max(4,round(h*.004))
    for size in range(size,12,-1):
        font=ImageFont.truetype(fontpath,size);stroke=max(1,round(size*.075));spacing=max(1,round(size*.14))
        lines=wrap(target,font,w-2*pad,stroke)
        if not 1<=len(lines)<=2:continue
        layer=Image.new("RGBA",(w,rh));draw=ImageDraw.Draw(layer)
        text="\n".join(lines);bb=draw.multiline_textbbox((0,0),text,font=font,stroke_width=stroke,spacing=spacing,align="center")
        tw,th=bb[2]-bb[0],bb[3]-bb[1]
        if tw>w-2*pad or th>rh-2*pad:continue
        x=max(pad,min(w-pad-tw,center_x-tw//2));t=max(pad,min(rh-pad-th,center_y-th//2))
        draw.multiline_text((x-bb[0],t-bb[1]),text,font=font,fill=(255,255,255,255),stroke_width=stroke,stroke_fill=(0,0,0,255),spacing=spacing,align="center")
        return np.array(layer)
    raise ValueError("Texto espanol no cabe sin ocultar mas imagen")
def local_repair(im,mask,donors,gray,clean,grid,neural=None,aggressive=False):
    """Adapt the tested direct sample: local static evidence first, then bidirectional flow."""
    out=im.copy();left=mask.astype(bool);total=int(left.sum());recovered=0
    xx,yy=grid;h,w=gray.shape
    for other,omask,og,oc,static_only in donors:
        if not left.any():break
        both=(mask==0)&(omask==0)
        if both.sum()<.55*mask.size:continue
        delta=np.abs(gray.astype(np.int16)-og.astype(np.int16))
        den=cv2.blur(both.astype(np.float32),(41,41))
        loc=cv2.blur(delta.astype(np.float32)*both,(41,41))/np.maximum(den,.01)
        take=left&(omask==0)&(den>.10)&(loc<=3)
        out[take]=other[take];recovered+=int(take.sum());left[take]=False
        if not left.any() or static_only or np.median(delta[both])>35:continue
        def flow(a,b):
            sw,sh=max(16,w//2),max(16,h//2)
            f=cv2.calcOpticalFlowFarneback(cv2.resize(a,(sw,sh)),cv2.resize(b,(sw,sh)),None,.5,3,15,3,5,1.2,0)
            f=cv2.resize(f,(w,h));f[:,:,0]*=w/sw;f[:,:,1]*=h/sh
            return f
        f=flow(clean,oc);backflow=flow(oc,clean);mx=xx+f[:,:,0];my=yy+f[:,:,1]
        warped=cv2.remap(other,mx,my,cv2.INTER_LINEAR);back=cv2.remap(backflow,mx,my,cv2.INTER_LINEAR)
        consistent=np.linalg.norm(f+back,axis=2)<1.25
        exposed=cv2.remap(grow(omask,2),mx,my,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT,borderValue=1)==0
        known=(mask==0)&exposed&consistent
        if known.sum()<.45*mask.size:continue
        err=np.abs(gray.astype(np.float32)-cv2.cvtColor(warped,cv2.COLOR_BGR2GRAY).astype(np.float32))
        if np.median(err[known])>9 or np.quantile(err[known],.90)>30:continue
        den=cv2.blur(known.astype(np.float32),(25,25));loc=cv2.blur(err*known,(25,25))/np.maximum(den,.01)
        valid=exposed&consistent&(den>.12)&(loc<9)&(mx>=1)&(mx<w-2)&(my>=1)&(my<h-2)
        take=left&valid;out[take]=warped[take];recovered+=int(take.sum());left[take]=False
    remaining=int(left.sum())
    if remaining:
        lm=left.astype(np.uint8);dist=cv2.distanceTransform(lm,cv2.DIST_L2,5).max()
        hard=dist>15 or remaining>.20*mask.size
        # Fast/automatic mode keeps the old conservative Telea threshold.
        # Only an otherwise rejected hole escalates to the real neural model.
        needs_neural=hard or (aggressive and (dist>5 or remaining>.20*total))
        if needs_neural:
            if neural is None:raise ValueError("Zona oculta grande: requiere revision o LaMa")
            if getattr(neural,"calls",0)==0:
                print("  Zona dificil: activando LaMa solo para los pixeles no recuperados.",flush=True)
            filled=neural.fill(out,lm)
            if filled.shape!=out.shape or filled.dtype!=out.dtype or not np.array_equal(filled[lm==0],out[lm==0]):
                raise ValueError("LaMa devolvio una reconstruccion invalida")
        else:
            filled=cv2.inpaint(out,lm,4,cv2.INPAINT_TELEA)
        out[left]=filled[left]
    if not np.array_equal(out[mask==0],im[mask==0]):raise ValueError("Edicion fuera de mascara")
    return out,recovered,remaining
def combine_patch(restored,mask,text):
    rgba=np.zeros((*mask.shape,4),np.uint8)
    rgba[:,:,:3][mask>0]=restored[mask>0][:,::-1];rgba[:,:,3]=mask*255
    return np.array(Image.alpha_composite(Image.fromarray(rgba),Image.fromarray(text)))
def verify(source,out,info,ts,w,h,fps,sar,y,ffmpeg,ffprobe):
    final=probe(out,ffprobe);ow,oh,of,osar,_=geometry(final);ots=ticks(out,ffprobe)
    if (ow,oh,of,osar)!=(w,h,fps,sar):raise ValueError("Salida cambio resolucion, FPS o proporcion")
    if len(ts)!=len(ots):raise ValueError(f"Salida cambio numero de frames: {len(ts)} -> {len(ots)}")
    max_drift=max(abs(a-b) for a,b in zip(ts,ots))
    if max_drift>.002:raise ValueError(f"Salida cambio PTS: {max_drift*1000:.3f} ms")
    if packet_audio(source,ffmpeg,info)!=packet_audio(out,ffmpeg,final):raise ValueError("Pista de audio modificada")
    if above_hash(source,y,ffmpeg)!=above_hash(out,y,ffmpeg):raise ValueError("Pixeles sobre la region editada cambiaron")
    a=float(info["format"]["duration"]);b=float(final["format"]["duration"])
    if abs(a-b)>max(.030,1/float(fps)):raise ValueError("Duracion modificada")
    return {"width":w,"height":h,"fps":str(fps),"sar":str(sar),"frames":len(ts),"audio_packets_identical":True,"above_roi_identical":True,"edit_region":[0,y,w,h-y],"duration":b,"max_pts_drift_ms":round(max_drift*1000,4)}
def render(source,dest,cues,ffmpeg,ffprobe,work,neural=None,sample_fps=6,aggressive=False):
    """CFR 8-bit yuv420p, WebM/MKV/MP4/MOV. Never overwrite a source."""
    info=probe(source,ffprobe);w,h,fps,sar,v=geometry(info);ts=ticks(source,ffprobe);check_cfr(ts,fps)
    if any(s["codec_type"] not in ("video","audio") for s in info["streams"]):raise ValueError("Pistas adicionales: revision para no perder datos")
    if not cues:raise ValueError("Sin dialogos")
    boxes=[]
    for c in cues:
        r=c["rect"]
        if len(r)!=4 or not 0<=r[0]<r[2]<=1 or not 0<=r[1]<r[3]<=1:raise ValueError("Caja OCR invalida")
        boxes.append((max(0,math.floor(r[0]*w)-8),max(0,math.floor(r[1]*h)-8),min(w,math.ceil(r[2]*w)+8),min(h,math.ceil(r[3]*h)+8)))
    # Full width, but restrict the vertical region. Reserve space for a longer translation.
    y=max(0,(min(b[1] for b in boxes)-max(18,round(h*.055)))//2*2);rh=h-y
    if rh>h*.45:raise ValueError("Texto fuera de la zona inferior: necesita revision")
    if len(ts)*w*rh*7>4*1024**3 or shutil.disk_usage(work).free<len(ts)*w*rh*7+512*1024**2:raise ValueError("Espacio temporal insuficiente o clip demasiado largo")
    times,frames=decode_crop(source,[0,y,w,rh],work,ffmpeg,ffprobe,float(info["format"]["duration"]))
    if len(times)!=len(ts):raise ValueError("PTS de recorte no coinciden")
    spans=np.full(len(times),-1,np.int32);stable=[];layers=[];local_boxes=[]
    for j,(c,b) in enumerate(zip(cues,boxes)):
        box=(b[0],b[1]-y,b[2],b[3]-y);local_boxes.append(box)
        lo=bisect.bisect_left(times,c["start"]);hi=bisect.bisect_left(times,c["end"])
        if hi<=lo:raise ValueError("Dialogo sin fotogramas")
        # Sample stable letter shape and recover exact boundaries near OCR timestamps.
        st=consensus(frames,list(range(lo,hi)),box)
        if st.sum()<8:raise ValueError("No se confirmaron glifos del dialogo "+str(j+1))
        allowed=grow(st,2);support=int(st.sum())
        lower=bisect.bisect_left(times,max(0,c["start"]-1/sample_fps))
        upper=bisect.bisect_left(times,c["end"]+1/sample_fps)
        ids=[]
        for i in range(lower,upper):
            core=glyph_core(frames[i],box)&allowed
            if (core&st).sum()>=max(5,.55*support):ids.append(i)
        if not ids or len(ids)!=ids[-1]-ids[0]+1 or len(ids)<.55*(hi-lo):raise ValueError("Glifos/timing inestables en dialogo "+str(j+1))
        first,last=ids[0],ids[-1]+1
        if np.any(spans[first:last]>=0):raise ValueError("Dialogos superpuestos: revision")
        spans[first:last]=j;stable.append(st);layers.append(text_layer(c,w,rh,y,h))
    radius=max(3,min(6,round(h*.0055)))
    @lru_cache(maxsize=24)
    def gray_mask(i):
        im=frames[i];g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY);j=spans[i]
        if j>=0:
            st=stable[j];m=grow((glyph_core(im,local_boxes[j])&grow(st,2))|st,radius)
        else:m=np.zeros((rh,w),np.uint8)
        # Protect any bright donor lettering, even if OCR missed it.
        donor=grow(white_core(im),radius+1)|m
        clean=cv2.inpaint(g,m,3,cv2.INPAINT_TELEA) if m.any() else g
        return g,m,donor,clean
    yy,xx=np.mgrid[:rh,:w].astype(np.float32);grid=(xx,yy)
    totals={"temporal_pixels":0,"local_or_neural_pixels":0,"patched_frames":0,"dialogs":len(cues),"neural_calls":0,"neural_frames":0}
    start_calls=getattr(neural,"calls",0);raw=work/"overlay.rgba"
    empty=np.zeros((rh,w,4),np.uint8).tobytes()
    try:
        with raw.open("wb") as f:
            for i,t in enumerate(times):
                j=spans[i]
                if j<0:f.write(empty)
                else:
                    g,m,_,clean=gray_mask(i)
                    if m.sum()>.25*m.size:raise ValueError("Mascara demasiado grande")
                    candidates=[];free=np.flatnonzero(spans!=j);idx=np.searchsorted(free,i)
                    for k in list(free[max(0,idx-2):idx])+list(free[idx:idx+2]):
                        if k not in candidates:candidates.append(int(k))
                    clear=np.flatnonzero(spans<0);idx=np.searchsorted(clear,i)
                    for k in list(clear[max(0,idx-1):idx])+list(clear[idx:idx+1]):
                        if k not in candidates:candidates.append(int(k))
                    candidates.sort(key=lambda k:abs(k-i))
                    donors=[]
                    for k in candidates[:4]:
                        og,om,donor,oc=gray_mask(k)
                        donors.append((frames[k],donor,og,oc,abs(times[k]-t)>.85))
                    before=getattr(neural,"calls",0)
                    restored,a,b=local_repair(frames[i],m,donors,g,clean,grid,neural,aggressive)
                    if getattr(neural,"calls",0)>before:
                        totals["neural_frames"]+=1
                        if totals["neural_frames"]==1 or totals["neural_frames"]%8==0:
                            print(f"  LaMa: {totals['neural_frames']} fotogramas dificiles completados (actual {i+1}/{len(times)})",flush=True)
                    f.write(combine_patch(restored,m,layers[j]).tobytes())
                    totals["temporal_pixels"]+=a;totals["local_or_neural_pixels"]+=b;totals["patched_frames"]+=1
                if (i+1)%max(1,round(float(fps)))==0 or i==len(times)-1:
                    print(f"  Fotogramas {i+1}/{len(times)} ({100*(i+1)/len(times):.1f}%)",flush=True)
    finally:
        gray_mask.cache_clear()
        # Close Windows file mapping before removing temporary directory.
        frames._mmap.close()
    totals["neural_calls"]=getattr(neural,"calls",0)-start_calls
    fmt=dest.suffix.lower()
    if fmt==".webm":enc=["-c:v","libvpx-vp9","-lossless","1","-row-mt","1","-deadline","good","-cpu-used","6"]
    elif fmt in (".mp4",".mov",".mkv"):enc=["-c:v","libx264","-qp","0","-preset","fast"]
    else:raise ValueError("Exportacion no validada para "+fmt)
    # Align the raw patch clock to the native first video timestamp.
    # CFR quantization checked to +/-1.6 ms; a 2 ms lead makes framesync
    # choose the matching patch even when WebM rounds its timestamp down.
    filt=f"[1:v]settb=AVTB,setpts=N*1000000*{fps.denominator}/{fps.numerator}+{round(ts[0]*1000000)}-2000[p];[0:v][p]overlay=0:{y}:format=yuv420:repeatlast=0,setsar={sar.numerator}/{sar.denominator}[v]"
    tb=Fraction(v["time_base"])
    if not 0<tb<=1:raise ValueError("Time base no compatible")
    encoder_tb=f"{tb.numerator}:{tb.denominator}"
    cmd=[ffmpeg,"-nostdin","-v","error","-copyts","-threads","2","-i",str(source),"-f","rawvideo","-pixel_format","rgba","-video_size",f"{w}x{rh}","-framerate",str(fps),"-i",str(raw),"-filter_complex_threads","1","-filter_complex",filt,"-map","[v]","-map","0:a?","-fps_mode","passthrough","-enc_time_base",encoder_tb,"-avoid_negative_ts","disabled",*enc,"-threads","4","-pix_fmt","yuv420p","-c:a","copy","-map_metadata","0"]
    for key,opt in (("color_range","-color_range"),("color_space","-colorspace"),("color_transfer","-color_trc"),("color_primaries","-color_primaries")):
        if v.get(key) and v[key] not in ("unknown","unspecified","reserved"):cmd.extend([opt,v[key]])
    print("  Exportando sin perdida; comprobando audio y geometria...",flush=True)
    subprocess.run(cmd+[str(dest)],check=True,timeout=1800)
    totals.update(verify(source,dest,info,ts,w,h,fps,sar,y,ffmpeg,ffprobe))
    return totals
