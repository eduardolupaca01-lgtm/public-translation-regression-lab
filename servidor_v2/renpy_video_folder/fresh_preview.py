"""One-command fresh video preview; no previous OCR/SRT/cache required."""
from __future__ import annotations
import argparse,gc,math,os,shutil,tempfile,time,uuid
from pathlib import Path
from folder_video import HERE,configure_console,inventory,directory,find_models,is_output
from prepare import plain_dir,sha,atomic,Translator,export_srt
from direct_core import probe,geometry
from device_backend import FolderOCR,FolderLama
from wide_ocr import scan
from recovery_export import render_recovery
SCHEMA="r3-fix53-fresh-preview-v1"

def fresh_root(root,lang):
    return root.with_name(root.name+"_R3_FIX53_"+lang.upper()+"_ES")

def translate_new(data,translator):
    answers={};cues=[];rejected=[]
    for i,c in enumerate(data["cues"],1):
        source=c["source"];r=c["rect"]
        if source not in answers:answers[source]=translator(source)
        target=answers[source]
        if not translator.valid(source,target):
            rejected.append({"id":i,"start":c["start"],"end":c["end"],"reason":"Traduccion rechazada"})
            continue
        if not (0<=c["start"]<c["end"]<=data["sample_seconds"]+.001 and len(r)==4 and 0<=r[0]<r[2]<=1 and 0<=r[1]<r[3]<=1):
            rejected.append({"id":i,"reason":"Intervalo/caja invalida"});continue
        cues.append({**c,"target":target,"id":i})
    return cues,rejected

def run(args,translate_factory=None):
    configure_console()
    root=Path(args.folder).expanduser().resolve()
    if not plain_dir(root) or root.parent==root or is_output(root.name):raise ValueError("Selecciona la carpeta de videos originales")
    ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:raise ValueError("FFmpeg/FFprobe no disponibles")
    items,issues=inventory(root)
    items=[p for p in items if p.suffix.lower() in (".webm",".mp4",".mkv",".mov") and (not args.match or args.match.casefold() in p.relative_to(root).as_posix().casefold())]
    if not items:raise ValueError("No hay video de formato compatible")
    source=items[0];info=probe(source,ffprobe);w,h,fps,sar,_=geometry(info)
    if any(s["codec_type"] not in ("video","audio") for s in info["streams"]):raise ValueError("Pistas adicionales: revision")
    secs=min(args.seconds,float(info["format"]["duration"]))
    if secs<=0:raise ValueError("Duracion invalida")
    out=directory(fresh_root(root,args.lang))
    trial=out/("Muestra-"+uuid.uuid4().hex[:10]);trial.mkdir()
    report={"schema":SCHEMA,"source":source.relative_to(root).as_posix(),"status":"started","requested_device":args.device,
            "lang":args.lang,"fresh_ocr":True,"prior_cache_used":False,"sample_seconds":secs,"source_duration":float(info["format"]["duration"]),"issues":issues}
    report_path=trial/"informe.json"
    digest=sha(source);report["source_sha256"]=digest
    atomic(report_path,report)
    print("PRUEBA NUEVA: "+str(source),flush=True)
    print(f"Solo los primeros {secs:.2f} segundos; sin leer OCR/SRT anteriores.",flush=True)
    try:
        print("1/3 OCR nuevo en color, pantalla completa",flush=True)
        ocr=FolderOCR(args.lang,args.device,style="adaptive")
        data=scan(source,ffmpeg,ffprobe,ocr,seconds=secs,fps=args.fps,top=0)
        report.update(ocr=ocr.report(),recognized=len(data["cues"]),uncertain=data["uncertain"],samples=data["samples"])
        atomic(trial/"ocr-nuevo.json",data)
        del ocr;gc.collect()
        print("2/3 Traduccion nueva OPUS",flush=True)
        translator=translate_factory() if translate_factory else Translator(find_models(root,args.models),args.lang)
        cues,rejected=translate_new(data,translator)
        report.update(translated_cues=len(cues),rejected=len(rejected),translation_review=rejected)
        atomic(report_path,report)
        if not cues:raise ValueError("No hay traducciones aceptadas en la muestra")
        export_srt(trial/"subtitulos-nuevos.srt",cues)
        atomic(trial/"traducciones-nuevas.json",cues)
        del translator;gc.collect()
        print("3/3 Reconstruccion localizada y exportacion",flush=True)
        model=FolderLama(HERE/"models",args.device)
        name="video_muestra"+source.suffix.lower();dest=trial/name
        try:
            with tempfile.TemporaryDirectory(prefix="r3-fresh-",dir=trial,ignore_cleanup_errors=True) as tmp:
                work=Path(tmp);stage=work/("stage"+source.suffix.lower());blocks=directory(work/"bloques")
                stats=render_recovery(source,stage,cues,ffmpeg,ffprobe,blocks,model,preview_seconds=args.seconds,
                    source_digest=digest,wide=True)
                if sha(source)!=digest:raise ValueError("Original cambio durante la prueba")
                os.replace(stage,dest)
            report.update(status="sample_exported_for_review",output=name,output_sha256=sha(dest),
                          rendered_ids=sorted({v["id"] for b in stats["blocks"] for v in b.get("rendered",[])}),
                          **stats)
            report["rendered_cues"]=len(report["rendered_ids"])
            atomic(report_path,report)
            print("VIDEO DE PRUEBA:",dest,flush=True)
            print("Reconocidos:",report["recognized"],"Traducidos:",len(cues),"Con parche:",report["rendered_cues"],flush=True)
            print("Muestra experimental: las regiones dudosas conservan el original. Revisar visualmente.",flush=True)
            return 0
        finally:model._drop()
    except KeyboardInterrupt:
        report.update(status="interrupted");atomic(report_path,report);raise
    except Exception as e:
        report.update(status="error",reason=f"{type(e).__name__}: {e}"[:400]);atomic(report_path,report);raise

def main():
    p=argparse.ArgumentParser();p.add_argument("folder");p.add_argument("--lang",choices=["en","ja"],required=True)
    p.add_argument("--device",choices=["cpu","hybrid","gpu"],default="cpu");p.add_argument("--seconds",type=int,default=30)
    p.add_argument("--fps",type=int,choices=[2,4,6,8],default=4);p.add_argument("--models");p.add_argument("--match",default="")
    a=p.parse_args()
    if not 1<=a.seconds<=30:p.error("La prueba nueva admite 1 a 30 segundos")
    try:return run(a)
    except KeyboardInterrupt:print("Prueba cancelada.",flush=True);return 130
    except Exception as e:print("ERROR PRUEBA NUEVA:",e,flush=True);return 2
if __name__=="__main__":raise SystemExit(main())
