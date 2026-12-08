"""Bounded full-frame/large-region OCR diagnostic; does not alter previous OCR."""
from __future__ import annotations
import argparse,hashlib,math,shutil,subprocess
from pathlib import Path
import numpy as np
from folder_video import configure_console,HERE,inventory,output_root,directory,safe_dest,find_models,acquire_lock
from prepare import Timeline,Hit,metadata,sha,atomic,Translator,export_srt
from device_backend import FolderOCR

def scan(source,ffmpeg,ffprobe,ocr,seconds=30,fps=4,top=.0):
    w,h,duration=metadata(source,ffprobe);seconds=min(seconds,duration)
    y=int(h*top)//2*2;ch=h-y;ow=min(w,1920)//2*2;oh=max(2,int(ch*ow/w)//2*2)
    filt=f"setpts=PTS-STARTPTS,fps={fps},crop={w}:{ch}:0:{y},scale={ow}:{oh}"
    cmd=[ffmpeg,"-nostdin","-v","error","-threads","2","-i",str(source),"-map","0:v:0","-an","-sn","-dn",
        "-t",str(seconds),"-vf",filt,"-pix_fmt","bgr24","-f","rawvideo","pipe:1"]
    timeline=Timeline(fps);size=ow*oh*3;n=0;prev=None;hit=None
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        while True:
            b=p.stdout.read(size)
            if not b:break
            if len(b)!=size:raise ValueError("Fotograma incompleto")
            digest=hashlib.blake2b(b,digest_size=16).digest()
            if digest!=prev:hit=ocr(np.frombuffer(b,np.uint8).reshape(oh,ow,3));prev=digest
            scaled=None
            if hit:
                x1,y1,x2,y2=hit.rect
                r=(max(0,x1/ow),max(0,(y+y1*ch/oh)/h),min(1,x2/ow),min(1,(y+y2*ch/oh)/h))
                if r[0]<r[2] and r[1]<r[3]:scaled=Hit(hit.text,hit.score,r)
            if n/fps<seconds:timeline.add(n/fps,scaled)
            n+=1
            if n%(fps*5)==0:print(f"OCR ampliado: {n/fps:.0f}/{seconds:.0f} segundos",flush=True)
        if p.wait(timeout=60) or not n:raise ValueError("Error decodificando muestra")
    finally:
        p.stdout.close()
        if p.poll() is None:p.kill();p.wait()
    timeline.finish(min(seconds,n/fps))
    return {"width":w,"height":h,"duration":duration,"sample_seconds":seconds,"samples":n,
            "top":top,"fps":fps,"cues":timeline.cues,"uncertain":timeline.uncertain}

def run(args):
    configure_console()
    root=Path(args.folder).resolve();items,_=inventory(root)
    if args.match:items=[p for p in items if args.match.casefold() in p.name.casefold()]
    if not items:raise ValueError("Sin videos")
    p=items[0];rel=p.relative_to(root);out=directory(output_root(root,args.lang))
    lock=acquire_lock(out/"prepare.lock")
    try:
        target=directory(out/"Diagnostico_OCR")
        ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:raise ValueError("FFmpeg/FFprobe no disponibles")
        ocr=FolderOCR(args.lang,args.device,style="adaptive")
        data=scan(p,ffmpeg,ffprobe,ocr,args.seconds,args.fps,args.top)
        translator=Translator(find_models(root,args.models),args.lang)
        cues=[];rejected=0
        for c in data["cues"]:
            t=translator(c["source"])
            if t is None:rejected+=1
            else:cues.append({**c,"target":t})
        result={**data,"source":rel.as_posix(),"source_sha256":sha(p),
                "translated_cues":len(cues),"rejected":rejected,"recognized":len(data["cues"]),
                "profile":"raw+white-adaptive","rendered":False,"ocr_providers":ocr.report()}
        stem=rel.with_name(rel.name+".wide-preview")
        report=safe_dest(target,stem.with_suffix(stem.suffix+".json"));atomic(report,result)
        if cues:export_srt(safe_dest(target,stem.with_suffix(stem.suffix+".srt")),cues)
        print(f"Reconocidos: {len(data['cues'])}; traducidos: {len(cues)}; inciertos: {data['uncertain']}; rechazados: {rejected}",flush=True)
        print("Diagnostico:",report,flush=True)
        return 0 if cues else 2
    finally:lock.close()

def main():
    p=argparse.ArgumentParser();p.add_argument("folder");p.add_argument("--lang",choices=["ja","en"],required=True)
    p.add_argument("--device",choices=["cpu","gpu","hybrid"],default="cpu")
    p.add_argument("--seconds",type=int,default=30);p.add_argument("--fps",type=int,default=4)
    p.add_argument("--top",type=float,default=0);p.add_argument("--models");p.add_argument("--match",default="")
    a=p.parse_args()
    if not 1<=a.seconds<=120 or not 1<=a.fps<=12 or not 0<=a.top<=.90:p.error("Parametros de muestra invalidos")
    try:return run(a)
    except KeyboardInterrupt:print("Muestra cancelada",flush=True);return 130
    except Exception as e:print("ERROR OCR AMPLIADO:",e,flush=True);return 2
if __name__=="__main__":raise SystemExit(main())
