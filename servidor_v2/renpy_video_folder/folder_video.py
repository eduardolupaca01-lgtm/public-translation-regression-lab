"""R3 Folder: recursively detect, translate and export actual video files."""
from __future__ import annotations
import argparse,collections,hashlib,json,os,shutil,sys,tempfile,time,contextlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
if not (HERE/"prepare.py").is_file():
    sys.path.insert(0,str(HERE.parent/"renpy_video_r3"))
    sys.path.insert(0,str(HERE.parent/"renpy_video"))
from prepare import plain_dir,plain_file,sha,atomic,read_json,recognize,Translator,export_srt
from natural import FastOCR
from device_backend import FolderLama,FolderOCR,device_report
from direct_core import render,probe,video_stream
VERSION="r3-folder-fix5-v1"
VIDEO={".webm",".mp4",".mkv",".mov",".avi",".ogv",".ogg",".mpg",".mpeg",".m4v",".wmv",".flv",".ts",".m2ts",".3gp"}
EXPORT={".webm",".mp4",".mkv",".mov"}
def directory(p):
    if p.exists() and not plain_dir(p):raise ValueError("Carpeta insegura: "+str(p))
    p.mkdir(exist_ok=True,parents=True)
    return p
def safe_dest(base,rel):
    if rel.is_absolute() or any(x in (".","..") for x in rel.parts):raise ValueError("Ruta de salida invalida")
    p=base
    for part in rel.parts[:-1]:p=directory(p/part)
    target=p/rel.name
    if target.exists() and not plain_file(target):raise ValueError("Salida insegura")
    if target.is_symlink() or not target.resolve().is_relative_to(base.resolve()):raise ValueError("Salida insegura")
    return target
def acquire_lock(p):
    # OS releases this lock on process exit even when the window is closed.
    if p.exists() and not plain_file(p):raise ValueError("Bloqueo inseguro")
    f=p.open("a+b")
    try:
        if os.name=="nt":
            import msvcrt
            if p.stat().st_size==0:f.write(b"0");f.flush()
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        f.close();raise ValueError("Otra sesion esta procesando esta carpeta")
    return f
def is_output(name):
    return name.casefold().endswith(("_r3_es","_r3_fix5_en_es","_r3_fix5_ja_es","_r3_fix53_en_es","_r3_fix53_ja_es","_r3_fix54_en_es","_r3_fix54_ja_es"))
def output_root(root,lang):
    return root.with_name(root.name+"_R3_FIX5_"+lang.upper()+"_ES")
def inventory(root):
    result=[];issues=[]
    def err(e):issues.append(str(e))
    for folder,dirs,names in os.walk(root,topdown=True,followlinks=False,onerror=err):
        parent=Path(folder)
        dirs[:]=sorted(d for d in dirs if plain_dir(parent/d) and not is_output(d))
        for n in sorted(names):
            p=parent/n
            if p.suffix.lower() in VIDEO:
                if plain_file(p):result.append(p)
                else:issues.append("No se sigue enlace: "+str(p.relative_to(root)))
    return sorted(result,key=lambda p:("cinematic dialouge" not in p.as_posix().casefold(),p.relative_to(root).as_posix().casefold())),issues
def model_root(p):
    p=Path(p).resolve()
    if p.name=="IA Traductora RenPy":p=p.parent
    return p if plain_file(p/"IA Traductora RenPy"/"owner-v1.json") else None
def find_models(root,explicit):
    if explicit:
        p=model_root(explicit)
        if not p:raise ValueError("Selecciona la carpeta del juego con IA Traductora normal instalada")
        return p
    for p in [root,*root.parents]:
        r=model_root(p)
        if r:return r
    settings=HERE/"model-location.json"
    if plain_file(settings):
        r=model_root(read_json(settings)["root"])
        if r:return r
    # Bounded search of adjacent folders, never scan the entire disk.
    for parent in (root.parent,root.parent.parent):
        try:
            for p in sorted(parent.iterdir(),key=lambda p:p.name.casefold())[:120]:
                if plain_dir(p):
                    r=model_root(p)
                    if r:return r
        except OSError:pass
    print("Primera vez: selecciona una instalacion normal de IA Traductora para usar sus modelos OPUS (solo lectura).",flush=True)
    r=model_root(input("Carpeta del juego o IA Traductora RenPy: ").strip().strip('"'))
    if not r:raise ValueError("No se encontro el modelo OPUS")
    atomic(settings,{"root":str(r)})
    return r
def clean_text(c,target):
    return {**c,"target":target}
def configure_console():
    """Do not let CP1252/CP850 terminals abort processing of Unicode paths.
    Only the display representation changes; real paths and UTF-8 JSON/SRT
    retain every character. Also protects callers bypassing the CMD launcher.
    """
    for stream in (sys.stdout,sys.stderr):
        reconfigure=getattr(stream,"reconfigure",None)
        if callable(reconfigure):
            reconfigure(errors="backslashreplace")

def run(args,translate_factory=None,ocr_factory=None):
    configure_console()
    root=Path(args.folder).expanduser().resolve()
    if not plain_dir(root) or is_output(root.name):raise ValueError("Selecciona una carpeta de videos originales")
    out=output_root(root,args.lang)
    device=getattr(args,"device","cpu")
    runtime=device_report()
    print("Modo:",device,"; proveedores ONNX:",runtime["available_providers"],flush=True)
    if out.resolve().is_relative_to(root) or root.is_relative_to(out.resolve()):raise ValueError("Salida insegura")
    ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:raise ValueError("FFmpeg/FFprobe deben estar en PATH")
    items,issues=inventory(root);print(f"Encontrados {len(items)} archivos multimedia en todas las subcarpetas.",flush=True)
    directory(out);translated=directory(out/"Traducidos");review=directory(out/"Revision");cache=directory(out/"cache_r3");srt=directory(out/"SRT")
    lock=acquire_lock(out/"prepare.lock")
    report_path=out/"informe.json";policy={"version":VERSION,"lang":args.lang,"fps":args.fps,"top":args.top,"backend":args.backend,"white":True}
    ph=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()
    report={"schema":VERSION,"source":str(root),"total":len(items),"policy":policy,"requested_device":device,"runtime":runtime,"issues":issues,"videos":{}}
    def publish():
        report["counts"]=dict(collections.Counter(v["status"] for v in report["videos"].values()))
        report["processed"]=len(report["videos"])
        report["with_text_detected"]=sum(v.get("recognized",0)>0 for v in report["videos"].values())
        atomic(report_path,report)
    try:
        previous={}
        if plain_file(report_path):
            old=read_json(report_path)
            if old.get("schema")==VERSION and old.get("source")==str(root):previous=old.get("videos",{})
        # Preserve entries from other selections, not stale files removed from source.
        names={p.relative_to(root).as_posix() for p in items}
        report["videos"]={n:v for n,v in previous.items() if n in names and v.get("policy")==ph}
        selected=[p for p in items if not args.match or args.match.casefold() in p.relative_to(root).as_posix().casefold()]
        if args.limit:selected=selected[:args.limit]
        if not selected:print("No hay archivos multimedia que coincidan.",flush=True)
        report["selected"]=len(selected);publish()
        ocr=None;translator=None;mem={};mp=None;model=None
        # Lazy construction: no download or inference unless a hole needs LaMa.
        if not args.scan_only:model=FolderLama(HERE/"models",device)
        ocr_policy={**policy,"backend":"fast"}
        ocr_ph=hashlib.sha256(json.dumps(ocr_policy,sort_keys=True).encode()).hexdigest()
        for i,p in enumerate(selected,1):
            rel=p.relative_to(root);name=rel.as_posix();tick=time.monotonic()
            row={"policy":ph,"status":"error"};temp=None
            print(f"[{i}/{len(selected)}] {name}",flush=True)
            try:
                digest=sha(p);row["source_sha256"]=digest;old=previous.get(name,{})
                dest=safe_dest(translated,rel)
                if old.get("status")=="translated" and old.get("policy")==ph and old.get("source_sha256")==digest and plain_file(dest) and sha(dest)==old.get("output_sha256"):
                    row=old;print("  Ya traducido, sin repetir.",flush=True);continue
                info=probe(p,ffprobe)
                if not video_stream(info):row["status"]="audio_only";continue
                # Same recognition settings in modes 1, 2, 3 and 4.
                # Preserve previous fast OCR keys, including the failed first trial.
                ck=cache/(digest+"-"+ocr_ph[:16]+".json")
                legacy=cache/(digest+"-"+ph[:16]+".json")
                if plain_file(ck):data=read_json(ck)
                elif plain_file(legacy):
                    data=read_json(legacy);atomic(ck,data)
                else:
                    if ocr is None:ocr=ocr_factory(args.lang) if ocr_factory else FolderOCR(args.lang,device)
                    data=recognize(p,ffmpeg,ffprobe,ocr,args.fps,args.top);atomic(ck,data)
                    if hasattr(ocr,"report"):row.update(ocr.report())
                    # RX 560 has 4 GB: release GPU OCR before starting LaMa.
                    if device=="gpu":
                        ocr=None
                        import gc;gc.collect()
                row.update(recognized=len(data["cues"]),uncertain=data["uncertain"],samples=data["samples"])
                if not data["cues"]:
                    row["status"]="review" if data["uncertain"] else "no_text_detected";continue
                if args.scan_only:row["status"]="text_detected";continue
                if p.suffix.lower() not in EXPORT:row.update(status="review",reason="Formato detectado; exportacion no validada");continue
                if dest.exists():raise ValueError("Existe salida previa no verificada; no se sobrescribe")
                if translator is None:
                    translator=translate_factory() if translate_factory else Translator(find_models(root,args.models),args.lang)
                    mp=cache/("translations-"+translator.identity+".json")
                    if plain_file(mp):mem=read_json(mp)
                cues=[];rejected=0
                for c in data["cues"]:
                    src=c["source"];target=mem.get(src)
                    if not translator.valid(src,target):
                        target=translator(src)
                        if target is not None:mem[src]=target
                    if target is None:rejected+=1
                    else:cues.append(clean_text(c,target))
                atomic(mp,mem);row.update(translated_cues=len(cues),rejected=rejected)
                if cues:
                    sp=safe_dest(srt,Path(str(rel)+".srt"));export_srt(sp,cues)
                if rejected or data["uncertain"] or not cues:
                    row.update(status="review",reason="OCR o traduccion incompletos; no se publica como traducido");continue
                with tempfile.TemporaryDirectory(prefix="r3-folder-",dir=out,ignore_cleanup_errors=True) as tmp:
                    work=Path(tmp);temp=work/("render"+p.suffix.lower())
                    stats=render(p,temp,cues,ffmpeg,ffprobe,work,model,args.fps,aggressive=args.backend=="neural")
                    if model is not None:stats.update(model.report())
                    if sha(p)!=digest:raise ValueError("Original cambio durante el proceso")
                    if dest.exists():raise ValueError("Salida ya existe; no se sobrescribe")
                    output_digest=sha(temp);os.replace(temp,dest)
                    row.update(status="translated",output_sha256=output_digest,output=dest.relative_to(out).as_posix(),**stats)
            except KeyboardInterrupt:
                row.update(status="interrupted",reason="Cancelado por usuario")
                raise
            except Exception as e:
                row.update(status="error",reason=f"{type(e).__name__}: {e}"[:500])
                print("  Motivo:",row["reason"],flush=True)
            finally:
                if device=="gpu":
                    ocr=None
                    if model is not None:model._drop()
                    import gc;gc.collect()
                row["seconds"]=round(time.monotonic()-tick,2)
                report["videos"][name]=row;publish()
                if row["status"] in ("review","error","interrupted"):
                    rp=safe_dest(review,Path(str(rel)+".json"));atomic(rp,row)
                print(f"  Estado: {row['status']}",flush=True)
        publish()
        print(json.dumps(report["counts"],ensure_ascii=False),flush=True);print("Resultados:",out,flush=True)
        return 2 if issues or any(v["status"] in ("error","review","interrupted") for v in report["videos"].values()) else 0
    finally:lock.close()
def main():
    configure_console()
    p=argparse.ArgumentParser();p.add_argument("folder");p.add_argument("--limit",type=int,default=0);p.add_argument("--match",default="");p.add_argument("--lang",choices=["en","ja"],default="en");p.add_argument("--fps",type=int,choices=[4,6,8,12],default=6);p.add_argument("--top",type=float,default=.80);p.add_argument("--models");p.add_argument("--backend",choices=["fast","neural"],default="fast");p.add_argument("--scan-only",action="store_true");p.add_argument("--device",choices=["cpu","hybrid","gpu"],default="cpu")
    args=p.parse_args()
    if args.limit<0 or not 0<=args.top<=.95:p.error("limit/top invalidos")
    try:return run(args)
    except KeyboardInterrupt:print("Cancelado. Los videos completos y la cache se conservan.",flush=True);return 130
    except Exception as e:print("R3 FOLDER ERROR:",e,file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
