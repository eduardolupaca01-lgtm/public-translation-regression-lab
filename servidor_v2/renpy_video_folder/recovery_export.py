"""Fix 5.2: recover accepted, already translated cues without repeating OCR.

Generate bounded, independently verified lossless alpha blocks. Never publish a
partial result as Traducidos. No input media, OCR or translation memory is changed.
"""
from __future__ import annotations
import argparse,bisect,collections,hashlib,json,math,os,shutil,subprocess,tempfile,time
from fractions import Fraction
from pathlib import Path
import numpy as np,cv2
from folder_video import (HERE,configure_console,output_root,inventory,acquire_lock,
    directory,safe_dest,find_models)
from prepare import read_json,atomic,plain_file,sha,Translator
from device_backend import FolderLama
from direct_core import (probe,geometry,video_stream,text_layer,local_repair,
    combine_patch,glyph_core,consensus,white_core,grow,check_cfr)
SCHEMA="r3-fix5-recovery-v1"

def ticks(path,ffprobe,seconds=None):
    limit=[] if seconds is None else ["-read_intervals",f"%+{seconds+2:.6f}"]
    raw=subprocess.check_output([ffprobe,"-v","error",*limit,"-select_streams","v:0",
        "-show_frames","-show_entries","frame=best_effort_timestamp_time","-of","json",str(path)],timeout=3600)
    return [float(x["best_effort_timestamp_time"]) for x in json.loads(raw)["frames"]]

def validate_clock(ts,fps):
    if not ts or len(ts)>432000 or not all(math.isfinite(t) for t in ts):
        raise ValueError("Limite: 432000 fotogramas")
    if abs(ts[0])>.030 or any(abs(t-ts[0]-i/float(fps))>.0016 for i,t in enumerate(ts)):
        raise ValueError("PTS variables o inicio desplazado; no se altera la cadencia")

def normalized_cues(data,mem,valid):
    """Keep verified source intervals; merge only identical adjacent text+box."""
    result=[];rejected=0;total=0;last=0.
    duration=float(data["duration"])
    for c in data["cues"]:
        total+=1
        try:
            start=float(c["start"]);end=float(c["end"]);r=tuple(float(x) for x in c["rect"])
            source=c["source"];target=mem.get(source)
            if not (0<=start<end<=duration+.01 and start>=last-.0002 and len(r)==4
                and 0<=r[0]<r[2]<=1 and .50<=r[1]<r[3]<=1):
                raise ValueError("Invalid cue")
            last=end
            if not valid(source,target):raise ValueError("Unverified target")
        except (ValueError,TypeError,KeyError,OverflowError):
            rejected+=1;continue
        row={"start":start,"end":min(end,duration),"rect":list(r),
             "target":target,"source":source,"id":total}
        # Never fill a gap that may contain an unrecognized, different sentence.
        if result and start>=result[-1]["end"]-.0002 and abs(start-result[-1]["end"])<=.0002 and source==result[-1]["source"] and target==result[-1]["target"] and max(abs(x-y) for x,y in zip(r,result[-1]["rect"]))<=.006:
            result[-1]["end"]=row["end"]
        else:result.append(row)
    return result,{"recognized":total,"rejected":rejected,"uncertain_samples_or_runs":int(data.get("uncertain",0))}

def read_frame_block(stream,count,w,rh):
    frames=np.empty((count,rh,w,3),np.uint8)
    view=memoryview(frames).cast("B")
    off=0
    while off<len(view):
        n=stream.readinto(view[off:])
        if not n:raise ValueError("Decodificador termino antes del fotograma esperado")
        off+=n
    return frames

def fill_small_outline_holes(core,radius):
    """Fill only small enclosed interiors of confirmed white-outline glyphs."""
    m=core.copy()
    contours,hier=cv2.findContours(m.copy(),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:return m
    for i,c in enumerate(contours):
        if hier[0,i,3]<0:continue
        x,y,w,h=cv2.boundingRect(c)
        if w<=radius*8 and h<=radius*8 and cv2.contourArea(c)<=radius*radius*40:
            cv2.drawContours(m,[c],-1,1,cv2.FILLED)
    return m

def make_block(frames,times,cues,w,h,y,work,neural,fps,aggressive=False):
    rh=h-y;count=len(times);radius=max(3,min(6,round(h*.0055)))
    shape=(count,rh,w,4);raw=work/"rgba.raw"
    # File-backed buffer; rollback a whole cue fragment if any frame fails.
    with raw.open("wb") as f:f.truncate(math.prod(shape))
    patches=np.memmap(raw,dtype=np.uint8,mode="r+",shape=shape)
    spans=np.full(count,-1,np.int32);prepared={};failures=[]
    stats={"fragments":0,"patched_frames":0,"temporal_pixels":0,"local_or_neural_pixels":0}
    for c in cues:
        j=c["id"];r=c["rect"]
        lo=bisect.bisect_left(times,c["start"]);hi=bisect.bisect_left(times,c["end"])
        if hi<=lo:continue
        try:
            box=(max(0,math.floor(r[0]*w)-8),max(0,math.floor(r[1]*h)-8-y),
                 min(w,math.ceil(r[2]*w)+8),min(rh,math.ceil(r[3]*h)+8-y))
            if box[2]<=box[0] or box[3]<=box[1]:raise ValueError("Caja OCR vacia")
            st=consensus(frames,list(range(lo,hi)),box)
            if st.sum()<8:raise ValueError("Glifos no confirmados")
            allowed=grow(st,2);support=int(st.sum())
            ids=[i for i in range(lo,hi) if (glyph_core(frames[i],box)&allowed&st).sum()>=max(5,.55*support)]
            if not ids or len(ids)!=ids[-1]-ids[0]+1 or len(ids)<.55*(hi-lo):
                raise ValueError("Glifos/timing inestables")
            # Don't extend across any other interval or ambiguous boundary.
            first,end=ids[0],ids[-1]+1
            if np.any(spans[first:end]>=0):raise ValueError("Dialogos superpuestos")
            layer=text_layer(c,w,rh,y,h)
            spans[first:end]=j;prepared[j]=(first,end,box,st,allowed,layer)
        except (ValueError,TypeError,cv2.error) as e:
            failures.append({"id":j,"start":c["start"],"end":c["end"],"reason":str(e)[:160]})
    # No false positives from outside each cue's verified glyph mask.
    from functools import lru_cache
    @lru_cache(maxsize=10)
    def gray_mask(i):
        im=frames[i];g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY);j=int(spans[i])
        if j in prepared:
            _,_,box,st,allowed,_=prepared[j]
            m=grow(fill_small_outline_holes((glyph_core(im,box)&allowed)|st,radius),radius)
        else:m=np.zeros((rh,w),np.uint8)
        donor=grow(white_core(im),radius+1)|m
        clean=cv2.inpaint(g,m,3,cv2.INPAINT_TELEA) if m.any() else g
        return g,m,donor,clean
    yy,xx=np.mgrid[:rh,:w].astype(np.float32);grid=(xx,yy)
    try:
        for j,(first,end,box,st,allowed,layer) in prepared.items():
            ct=cs=0
            try:
                for i in range(first,end):
                    g,m,_,clean=gray_mask(i)
                    if m.sum()>.25*m.size:raise ValueError("Mascara demasiado grande")
                    free=np.flatnonzero(spans!=j);k=np.searchsorted(free,i)
                    nearby=list(free[max(0,k-2):k])+list(free[k:k+2])
                    clear=np.flatnonzero(spans<0);k=np.searchsorted(clear,i)
                    nearby+=list(clear[max(0,k-1):k+1])
                    candidates=sorted(set(map(int,nearby)),key=lambda k:abs(k-i))[:4]
                    donors=[]
                    for k in candidates:
                        og,om,donor,oc=gray_mask(k)
                        donors.append((frames[k],donor,og,oc,abs(times[k]-times[i])>.85))
                    restored,a,b=local_repair(frames[i],m,donors,g,clean,grid,neural,aggressive)
                    patches[i]=combine_patch(restored,m,layer);ct+=a;cs+=b
                    if (i+1)%max(1,round(float(fps)))==0:
                        print(f"    Bloque: {i+1}/{count} fotogramas",flush=True)
                stats["fragments"]+=1;stats["patched_frames"]+=end-first
                stats["temporal_pixels"]+=ct;stats["local_or_neural_pixels"]+=cs
                if first>bisect.bisect_left(times,next(c["start"] for c in cues if c["id"]==j)) or end<bisect.bisect_left(times,next(c["end"] for c in cues if c["id"]==j)):
                    failures.append({"id":j,"reason":"Limites de intervalo recortados por seguridad"})
            except (ValueError,RuntimeError,OSError,cv2.error) as e:
                patches[first:end]=0
                failures.append({"id":j,"reason":str(e)[:160]})
            # Leave unknown original text untouched; do not claim the full cue.
        patches.flush()
    finally:
        gray_mask.cache_clear();patches._mmap.close()
    return raw,{**stats,"review":failures}

def frame_hash(path,y,ffmpeg,count=None):
    cmd=[ffmpeg,"-nostdin","-v","error","-threads","2","-i",str(path),"-map","0:v:0","-an",
        "-vf",f"crop=iw:{y}:0:0","-c:v","rawvideo","-pix_fmt","yuv420p"]
    if count is not None:cmd+=["-frames:v",str(count)]
    return subprocess.check_output(cmd+["-f","hash","-hash","sha256","-"],timeout=14400).decode().strip()

def audio_hash(p,ffmpeg,info):
    if not any(s["codec_type"]=="audio" for s in info["streams"]):return ""
    return subprocess.check_output([ffmpeg,"-nostdin","-v","error","-i",str(p),"-map","0:a","-c","copy","-f","streamhash","-hash","sha256","-"],timeout=3600).decode().strip()

def verify_output(source,dest,info,ts,w,h,fps,sar,y,ffmpeg,ffprobe,preview,alpha_concat=None):
    final=probe(dest,ffprobe);ow,oh,of,osar,_=geometry(final);ots=ticks(dest,ffprobe)
    if (ow,oh,of,osar)!=(w,h,fps,sar):raise ValueError("Salida cambio resolucion, FPS o proporcion")
    if len(ts)!=len(ots) or max(abs(a-b) for a,b in zip(ts,ots))>.002:raise ValueError("Salida cambio PTS o fotogramas")
    if alpha_concat is not None:
        from fresh_render import verify_locality
        locality=verify_locality(source,dest,alpha_concat,w,h,len(ts),ffmpeg)
    else:
        if frame_hash(source,y,ffmpeg,len(ts))!=frame_hash(dest,y,ffmpeg,len(ts)):raise ValueError("Pixeles fuera de region modificados")
        locality={"above_roi_identical":True}
    if not preview:
        if audio_hash(source,ffmpeg,info)!=audio_hash(dest,ffmpeg,final):raise ValueError("Audio no identico")
        if abs(float(info["format"]["duration"])-float(final["format"]["duration"]))>max(.030,1/float(fps)):raise ValueError("Duracion modificada")
    return {"width":w,"height":h,"fps":str(fps),"sar":str(sar),"frames":len(ts),
            **locality,"audio_packets_identical":True if not preview else None,
            "audio_preview_trimmed":bool(preview),"edit_region":[0,y,w,h-y],
            "max_pts_drift_ms":round(max(abs(a-b) for a,b in zip(ts,ots))*1000,4)}

def render_recovery(source,dest,cues,ffmpeg,ffprobe,cache,neural=None,preview_seconds=0,
                    source_digest=None,aggressive=False,max_block_bytes=384*1024**2,wide=False,tracked=False,strict_tracks=False):
    info=probe(source,ffprobe);w,h,fps,sar,v=geometry(info)
    all_ts=ticks(source,ffprobe,preview_seconds if wide and preview_seconds else None)
    validate_clock(all_ts,fps)
    if any(s["codec_type"] not in ("video","audio") for s in info["streams"]):raise ValueError("Pistas adicionales: revision")
    if not cues:raise ValueError("No hay traducciones aceptadas para recuperar")
    times=np.asarray(all_ts,dtype=np.float64)-all_ts[0]
    n=len(times) if not preview_seconds else min(len(times),bisect.bisect_left(times,preview_seconds))
    if n<1:raise ValueError("Muestra vacia")
    preview=n<len(times) or (wide and bool(preview_seconds) and float(info["format"]["duration"])>preview_seconds+1/float(fps))
    if wide and preview and n<max(1,math.floor(preview_seconds*float(fps))-1):
        raise ValueError("No se obtuvieron todos los PTS de la muestra")
    cues=[c for c in cues if c["start"]<n/float(fps) and c["end"]>0]
    if not cues:raise ValueError("No hay subtitulos aceptados en la muestra")
    y=max(0,(math.floor(min(c["rect"][1] for c in cues)*h)-8-max(18,round(h*.055)))//2*2)
    if wide:y=0
    rh=h-y
    if not wide and rh>h*.56:raise ValueError("Region amplia no verificada")
    block_size=max(1,min(round(float(fps)*12),max_block_bytes//(w*rh*7)))
    plan=[(a,min(n,a+block_size)) for a in range(0,n,block_size)]
    digest=source_digest or sha(source)
    # The cache key includes all inputs that affect pixels; do not reuse across languages.
    inputs=[SCHEMA,digest,cues,n,w,h,y,str(fps),block_size,bool(aggressive),getattr(neural,"mode","none")]
    if wide:inputs+=["tracked-v1" if tracked else "fresh-mask-v1"]
    key=hashlib.sha256(json.dumps(inputs,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    base=directory(cache/key);rows=[];patched=0
    print(f"Reconstruccion: {n} fotogramas; {len(plan)} bloques limitados; perfil {'color amplio' if wide else 'recuperacion'}",flush=True)
    if tracked:
        from tracked_render import make_tracked_block
        builder=make_tracked_block
    elif wide:
        from fresh_render import make_wide_block
        builder=make_wide_block
    else:builder=make_block
    decoder=[ffmpeg,"-nostdin","-v","error","-threads","2","-i",str(source),"-map","0:v:0","-an",
        "-vf",f"crop={w}:{rh}:0:{y}","-fps_mode","passthrough","-frames:v",str(n),
        "-pix_fmt","bgr24","-f","rawvideo","pipe:1"]
    with tempfile.TemporaryFile() as errors:
        proc=subprocess.Popen(decoder,stdout=subprocess.PIPE,stderr=errors)
        try:
            for index,(a,b) in enumerate(plan):
                frames=read_frame_block(proc.stdout,b-a,w,rh)
                p=base/f"patch-{index:06d}.mkv";receipt=p.with_suffix(".json")
                stats=None
                if plain_file(p) and plain_file(receipt):
                    old=read_json(receipt)
                    if old.get("key")==key and old.get("range")==[a,b] and old.get("sha256")==sha(p):
                        stats=old["stats"]
                if stats is None:
                    print(f"  Bloque {index+1}/{len(plan)}: frames {a+1}-{b}/{n}",flush=True)
                    if shutil.disk_usage(base).free<(b-a)*w*rh*4+512*1024**2:raise ValueError("Espacio temporal insuficiente")
                    with tempfile.TemporaryDirectory(prefix="r3-patch-",dir=base,ignore_cleanup_errors=True) as tmp:
                        work=Path(tmp);local=[c for c in cues if c["start"]<times[b-1]+1/float(fps) and c["end"]>times[a]]
                        raw,stats=builder(frames,times[a:b].tolist(),local,w,h,y,work,neural,fps,aggressive)
                        stage=work/"patch.mkv"
                        subprocess.run([ffmpeg,"-nostdin","-v","error","-f","rawvideo","-pixel_format","rgba",
                            "-video_size",f"{w}x{rh}","-framerate",str(fps),"-i",str(raw),
                            "-c:v","ffv1","-level","3","-pix_fmt","bgra","-threads","2",str(stage)],check=True,timeout=1800)
                        pi=probe(stage,ffprobe);pv=video_stream(pi)[0]
                        if pv.get("pix_fmt")!="bgra" or (pv["width"],pv["height"])!=(w,rh) or len(ticks(stage,ffprobe))!=b-a:
                            raise ValueError("Bloque alfa invalido")
                        os.replace(stage,p);atomic(receipt,{"key":key,"range":[a,b],"sha256":sha(p),"stats":stats})
                else:print(f"  Bloque {index+1}/{len(plan)}: recuperado de cache",flush=True)
                patched+=stats["patched_frames"];rows.append({"range":[a,b],**stats})
                del frames
            if proc.stdout.read(1):raise ValueError("Decodificador produjo fotogramas sobrantes")
            if proc.wait(timeout=60)!=0:
                errors.seek(0);raise ValueError("Decodificacion: "+errors.read(1000).decode("utf8","replace"))
        finally:
            proc.stdout.close()
            if proc.poll() is None:proc.kill();proc.wait()
    rejected_tracks=[]
    if tracked:
        from tracked_render import complete_tracks
        accepted,rejected_tracks=complete_tracks(cues,times[:n].tolist(),rows)
        if rejected_tracks:
            if not accepted:raise ValueError("Ninguna trayectoria completa supero el control; no se superpone texto")
            if strict_tracks:raise ValueError("Trayectorias inconsistentes durante la segunda validacion")
            print(f"  {len(rejected_tracks)} trayectorias incompletas: se conservan originales en todo su intervalo.",flush=True)
            # Rebuild without rejected tracks, including earlier blocks that had passed.
            result=render_recovery(source,dest,accepted,ffmpeg,ffprobe,cache,neural,preview_seconds,
                source_digest,aggressive,max_block_bytes,wide=True,tracked=True,strict_tracks=True)
            result["rejected_track_ids"]=rejected_tracks
            result["tracking_review"]=[v for row in rows for v in row.get("review",[])]
            return result
    if patched==0:raise ValueError("Ningun fotograma supero el control de reconstruccion; consultar bloques")
    concat=base/"patches.txt"
    concat.write_text("ffconcat version 1.0\n"+"".join(f"file 'patch-{i:06d}.mkv'\n" for i in range(len(plan))),encoding="ascii")
    fmt=dest.suffix.lower()
    enc=["-c:v","libvpx-vp9","-lossless","1","-row-mt","1","-deadline","good","-cpu-used","6"] if fmt==".webm" else ["-c:v","libx264","-qp","0","-preset","fast"]
    filt=f"[1:v]settb=AVTB,setpts=N*1000000*{fps.denominator}/{fps.numerator}+{round(all_ts[0]*1000000)}-2000[p];[0:v][p]overlay=0:{y}:format=yuv420:repeatlast=0,setsar={sar.numerator}/{sar.denominator}[v]"
    tb=Fraction(v["time_base"]);encoder_tb=f"{tb.numerator}:{tb.denominator}"
    cmd=[ffmpeg,"-nostdin","-v","error","-copyts","-threads","2","-i",str(source),
        "-f","concat","-safe","1","-i",str(concat),"-filter_complex_threads","1","-filter_complex",filt,
        "-map","[v]","-map","0:a?","-fps_mode","passthrough","-enc_time_base",encoder_tb,
        "-avoid_negative_ts","disabled",*enc,"-threads","4","-pix_fmt","yuv420p","-c:a","copy","-map_metadata","0"]
    for name,opt in (("color_range","-color_range"),("color_space","-colorspace"),("color_transfer","-color_trc"),("color_primaries","-color_primaries")):
        if v.get(name) and v[name] not in ("unknown","unspecified","reserved"):cmd.extend([opt,v[name]])
    if preview:cmd+=["-frames:v",str(n),"-t",f"{n/float(fps)+all_ts[0]:.9f}"]
    print("Exportacion y verificacion final de la copia parcial...",flush=True)
    subprocess.run(cmd+[str(dest)],check=True,timeout=14400)
    result=verify_output(source,dest,info,all_ts[:n],w,h,fps,sar,y,ffmpeg,ffprobe,preview,concat if wide else None)
    return {**result,"patched_frames":patched,"blocks":rows,"preview":preview,"cache_key":key,
            "partial":True,"rejected_track_ids":rejected_tracks,"complete_track_validation":bool(tracked),"neural":neural.report() if hasattr(neural,"report") else {}}

def recover(args,translate_factory=None):
    configure_console()
    root=Path(args.folder).resolve();out=output_root(root,args.lang)
    if not plain_file(out/"informe.json"):raise ValueError("No existe informe de Fix 5.1 para esta carpeta/idioma")
    lock=acquire_lock(out/"prepare.lock")
    try:
        old=read_json(out/"informe.json")
        if old.get("source")!=str(root) or old.get("policy",{}).get("lang")!=args.lang:raise ValueError("Informe no corresponde a la carpeta e idioma")
        items,_=inventory(root)
        candidates=[p for p in items if p.relative_to(root).as_posix() in old["videos"]]
        if args.match:candidates=[p for p in candidates if args.match.casefold() in p.name.casefold()]
        if not candidates:raise ValueError("No hay video con resultados previos")
        p=candidates[0];rel=p.relative_to(root);record=old["videos"][rel.as_posix()]
        if p.suffix.lower() not in (".mp4",".webm",".mkv",".mov"):raise ValueError("Formato no validado")
        digest=sha(p)
        if record.get("source_sha256")!=digest:raise ValueError("El video original cambio: no se aplica cache")
        policy=record["policy"]
        if not isinstance(policy,str) or len(policy)!=64 or any(c not in "0123456789abcdef" for c in policy):raise ValueError("Politica invalida")
        cache=out/"cache_r3";ck=cache/(digest+"-"+policy[:16]+".json")
        if not plain_file(ck):raise ValueError("No existe cache OCR original; no se repite automaticamente")
        data=read_json(ck)
        translator=translate_factory() if translate_factory else Translator(find_models(root,args.models),args.lang)
        mp=cache/("translations-"+translator.identity+".json")
        if not plain_file(mp):raise ValueError("No existe memoria de traduccion correspondiente al modelo")
        mem=read_json(mp);cues,counts=normalized_cues(data,mem,translator.valid)
        print("Cache:",counts,"intervalos reutilizables:",len(cues),flush=True)
        if not cues:raise ValueError("No hay traducciones verificadas")
        group=directory(out/("Muestras" if args.preview_seconds else "Parciales"))
        filename=rel.with_name(rel.stem+("_muestra" if args.preview_seconds else "_parcial")+rel.suffix)
        dest=safe_dest(group,filename)
        if dest.exists():raise ValueError("Salida ya existe; no se sobrescribe")
        ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:raise ValueError("FFmpeg/FFprobe no disponibles")
        info=probe(p,ffprobe);w,h,*_=geometry(info)
        if (data["width"],data["height"])!=(w,h) or abs(data["duration"]-float(info["format"]["duration"]))>.25:raise ValueError("Cache OCR no coincide con geometria o duracion")
        model=FolderLama(HERE/"models",args.device)
        try:
            with tempfile.TemporaryDirectory(prefix="r3-final-",dir=out,ignore_cleanup_errors=True) as tmp:
                stage=Path(tmp)/("output"+p.suffix.lower())
                stats=render_recovery(p,stage,cues,ffmpeg,ffprobe,directory(out/"cache_recuperacion"),model,args.preview_seconds,digest)
                if sha(p)!=digest:raise ValueError("Original cambio")
                if dest.exists():raise ValueError("Salida ya existe")
                os.replace(stage,dest)
            row={"schema":SCHEMA,"source":rel.as_posix(),"output":dest.relative_to(out).as_posix(),
                "status":"partial_preview" if args.preview_seconds else "partial","source_sha256":digest,
                "output_sha256":sha(dest),"cached_counts":counts,"reusable_intervals":len(cues),**stats}
            atomic(dest.with_suffix(dest.suffix+".json"),row)
            print("Muestra/Parcial guardada:",dest,flush=True);return 0
        finally:model._drop()
    finally:lock.close()

def main():
    p=argparse.ArgumentParser();p.add_argument("folder");p.add_argument("--lang",choices=["en","ja"],required=True)
    p.add_argument("--device",choices=["cpu","hybrid","gpu"],default="cpu")
    p.add_argument("--preview-seconds",type=int,default=30);p.add_argument("--models");p.add_argument("--match",default="")
    a=p.parse_args()
    if not 0<=a.preview_seconds<=120:p.error("Muestra 1-120 segundos; 0=video completo parcial")
    try:return recover(a)
    except KeyboardInterrupt:print("Cancelado; bloques terminados y cache OCR conservados.",flush=True);return 130
    except Exception as e:print("ERROR RECUPERACION:",str(e),flush=True);return 2

if __name__=="__main__":raise SystemExit(main())
