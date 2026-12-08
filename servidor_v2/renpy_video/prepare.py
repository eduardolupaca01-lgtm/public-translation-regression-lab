#!/usr/bin/env python3
"""Optional Ren'Py Video R1. Read-only video analysis; local subtitles."""
from __future__ import annotations
import argparse, collections, dataclasses, difflib, hashlib, io, json, math
import os, pathlib, pickle, pickletools, re, shutil, stat, subprocess, sys, tempfile, zlib
from pathlib import Path
SCHEMA="ia-renpy-video-r1"
SIDECAR="IA Traductora RenPy Video"
EXT={".webm",".mkv",".ogv",".ogg",".mp4",".avi",".mpg",".mpeg"}
LIMIT=64*1024*1024
JP=re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
LETTERS=re.compile(r"[A-Za-zÀ-ÿ\u3040-\u30ff\u3400-\u9fff]")
DIGITS=re.compile(r"\d+(?:[.,]\d+)?")
ALLOWED=set("""PROTO FRAME STOP MARK EMPTY_DICT DICT SETITEM SETITEMS EMPTY_LIST LIST APPEND APPENDS
EMPTY_TUPLE TUPLE TUPLE1 TUPLE2 TUPLE3 BININT BININT1 BININT2 INT LONG LONG1 LONG4 NONE
BINUNICODE SHORT_BINUNICODE BINUNICODE8 UNICODE BINSTRING SHORT_BINSTRING STRING BINBYTES SHORT_BINBYTES
BINBYTES8 MEMOIZE BINPUT LONG_BINPUT PUT BINGET LONG_BINGET GET""".split())
def plain_file(p):
    try:
        s=p.lstat()
        return stat.S_ISREG(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400
    except OSError:return False
def plain_dir(p):
    try:
        s=p.lstat()
        return stat.S_ISDIR(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400
    except OSError:return False
def safe_rel(s):
    if not isinstance(s,str) or not s or len(s)>1024 or "\\" in s or ":" in s or "\x00" in s:return False
    return all(x not in ("",".","..") for x in s.split("/"))
def stamp(p):
    s=p.stat();return [s.st_size,s.st_mtime_ns]
def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
def atomic(path,data):
    if path.exists() and not plain_file(path):raise ValueError("Salida insegura")
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=path.parent,delete=False) as f:
        name=Path(f.name);json.dump(data,f,ensure_ascii=False,separators=(",",":"));f.flush();os.fsync(f.fileno())
    try:os.replace(name,path)
    finally:
        if name.exists():name.unlink()
def read_json(path,cap=LIMIT):
    if not plain_file(path) or path.stat().st_size>cap:raise ValueError("JSON inválido")
    return json.loads(path.read_text("utf8"))
class PrimitiveUnpickler(pickle.Unpickler):
    def find_class(self,module,name):raise ValueError("RPA contiene objetos no permitidos")
    def persistent_load(self,key):raise ValueError("RPA contiene referencias externas")
@dataclasses.dataclass(frozen=True)
class Media:
    name:str
    source:Path
    fingerprint:list
    offset:int=0
    length:int=0
    packed:bool=False
    def extract(self,dest):
        if not plain_file(self.source) or stamp(self.source)!=self.fingerprint:raise ValueError("Recurso cambiado")
        h=hashlib.sha256()
        with self.source.open("rb") as f,dest.open("xb") as out:
            f.seek(self.offset);left=self.length
            while left:
                b=f.read(min(left,1<<20))
                if not b:raise ValueError("Recurso truncado")
                out.write(b);h.update(b);left-=len(b)
        if stamp(self.source)!=self.fingerprint:raise ValueError("Recurso cambiado durante lectura")
        return h.hexdigest()
def archive_index(path):
    """RPA 3.0/2.0, primitive-only index. Never extract archive paths."""
    fs=stamp(path)
    with path.open("rb") as f:
        header=f.readline(128)
        m=re.fullmatch(rb"RPA-3\.0 ([0-9a-fA-F]{16}) ([0-9a-fA-F]{8})\r?\n",header)
        if m:offset,key=int(m[1],16),int(m[2],16)
        else:
            m=re.fullmatch(rb"RPA-2\.0 ([0-9a-fA-F]{16})\r?\n",header)
            if not m:raise ValueError("Versión RPA no compatible")
            offset,key=int(m[1],16),0
        if not len(header)<=offset<fs[0] or fs[0]-offset>LIMIT:raise ValueError("Índice RPA fuera de límites")
        f.seek(offset);packed=f.read(LIMIT+1)
    dec=zlib.decompressobj();raw=dec.decompress(packed,LIMIT+1)
    if len(raw)>LIMIT or not dec.eof or dec.unused_data or dec.unconsumed_tail:raise ValueError("Índice RPA inválido")
    for op,_,_ in pickletools.genops(raw):
        if op.name not in ALLOWED:raise ValueError("Operación de índice no permitida: "+op.name)
    index=PrimitiveUnpickler(io.BytesIO(raw),encoding="bytes").load()
    if not isinstance(index,dict) or len(index)>200000:raise ValueError("Índice RPA inválido")
    result=[];issues=[]
    for name,entry in index.items():
        if isinstance(name,bytes):name=name.decode("utf8")
        if not safe_rel(name):raise ValueError("Nombre de archivo inseguro")
        if Path(name).suffix.lower() not in EXT:continue
        if not isinstance(entry,(tuple,list)) or len(entry)!=1:
            issues.append({"name":name,"reason":"RPA_MULTISEGMENT"});continue
        part=entry[0]
        if not isinstance(part,(tuple,list)) or len(part) not in (2,3) or type(part[0])!=int or type(part[1])!=int:raise ValueError("Entrada RPA inválida")
        # Prefix-bearing archives need separate SubFile verification.
        if len(part)==3 and part[2]:
            issues.append({"name":name,"reason":"RPA_PREFIX_UNSUPPORTED"});continue
        start,size=part[0]^key,part[1]^key
        if start<len(header) or size<=0 or start+size>offset:raise ValueError("Entrada RPA fuera de límites")
        result.append(Media(name,path,fs,start,size,True))
    if stamp(path)!=fs:raise ValueError("RPA cambiado")
    return result,issues
def inventory(game):
    if not plain_dir(game):raise ValueError("Selecciona la carpeta del juego")
    items={};issues=[];duplicates=set()
    def add(m):
        folded=m.name.casefold()
        if folded in items:duplicates.add(folded);return
        items[folded]=m
    for root,dirs,files in os.walk(game,followlinks=False):
        root=Path(root);dirs[:]=[n for n in dirs if not n.startswith(".") and not n.startswith("ia_servidor_") and plain_dir(root/n)]
        for n in sorted(files):
            p=root/n
            if not plain_file(p):continue
            if p.suffix.lower()==".rpa":
                try:
                    found,skipped=archive_index(p);issues.extend(skipped)
                    for m in found:add(m)
                except (ValueError,UnicodeError,pickle.UnpicklingError,zlib.error,OSError) as e:
                    issues.append({"name":p.relative_to(game).as_posix(),"reason":"RPA_UNREADABLE"})
            elif p.suffix.lower() in EXT:
                name=p.relative_to(game).as_posix()
                if safe_rel(name):add(Media(name,p,stamp(p),0,p.stat().st_size,False))
    for k in duplicates:issues.append({"name":items[k].name,"reason":"AMBIGUOUS_ASSET"});del items[k]
    return sorted(items.values(),key=lambda v:v.name.casefold()),issues
def normalize(s):return re.sub(r"\s+"," ",str(s)).strip()
def similar(a,b):
    if a==b:return True
    if min(len(a),len(b))<12 or DIGITS.findall(a)!=DIGITS.findall(b):return False
    return difflib.SequenceMatcher(None,a,b,autojunk=False).ratio()>=.94
@dataclasses.dataclass
class Hit:
    text:str
    score:float
    rect:tuple
def merge_rect(a,b):
    return (min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3]))
class Timeline:
    """Collect consecutive OCR observations without dropping short high-score lines."""
    def __init__(self,fps):
        self.fps=fps;self.cues=[];self.run=None;self.uncertain=0
    def finish(self,end):
        if self.run is None:return
        start,hits,rect=self.run
        best=max(hits,key=lambda h:(h.score,len(h.text)))
        # One high-confidence sample may represent a very brief subtitle.
        if len(hits)>1 or best.score>=.90:
            self.cues.append({"start":round(start,4),"end":round(end,4),"source":best.text,"score":round(best.score,4),"rect":list(rect)})
        else:self.uncertain+=1
        self.run=None
    def add(self,t,hit):
        if hit is not None and hit.score<.68:self.uncertain+=1;hit=None
        if self.run is not None and (hit is None or not similar(self.run[1][-1].text,hit.text)):
            self.finish(t)
        if hit is None:return
        if self.run is None:self.run=[t,[hit],hit.rect]
        else:
            self.run[1].append(hit);self.run[2]=merge_rect(self.run[2],hit.rect)
def metadata(path,ffprobe):
    o=subprocess.check_output([ffprobe,"-v","error","-show_streams","-show_format","-of","json",str(path)],timeout=40)
    data=json.loads(o)
    v=next((x for x in data["streams"] if x.get("codec_type")=="video"),None)
    if not v:raise ValueError("No hay pista de vídeo")
    w,h=int(v["width"]),int(v["height"])
    duration=float(data["format"]["duration"])
    if not 32<=w<=8192 or not 32<=h<=8192 or not 0<duration<=14400:raise ValueError("Geometría/duración no compatible")
    return w,h,duration
class OCR:
    def __init__(self,backend,lang,white):
        self.backend=backend;self.lang=lang;self.white=white
        if backend=="rapid":
            from rapidocr import RapidOCR,LangRec,LangDet,OCRVersion,ModelType,EngineType
            # v3.10.0 still requires enum instances for version/model fields.
            params={"Det.engine_type":EngineType.ONNXRUNTIME,"Rec.engine_type":EngineType.ONNXRUNTIME,
                    "Det.lang_type":LangDet.CH,"Det.ocr_version":OCRVersion.PPOCRV4,"Det.model_type":ModelType.MOBILE,
                    "Rec.lang_type":LangRec.JAPAN if lang=="ja" else LangRec.EN,
                    "Rec.ocr_version":OCRVersion.PPOCRV4,"Rec.model_type":ModelType.MOBILE}
            self.engine=RapidOCR(params=params)
        else:
            if not shutil.which("tesseract"):raise ValueError("Falta Tesseract")
            self.engine=None
    def __call__(self,frame):
        import cv2,numpy as np
        if self.white:
            # White glyphs on busy backgrounds: keep only neutral highlights.
            low=frame.min(axis=2);high=frame.max(axis=2)
            mask=((low>=205)&((high-low)<40)).astype(np.uint8)*255
            frame=cv2.cvtColor(255-mask,cv2.COLOR_GRAY2BGR)
        rows=[]
        if self.engine is not None:
            r=self.engine(frame,use_det=True,use_cls=False,use_rec=True)
            if r.txts is None:return None
            for box,txt,score in zip(r.boxes,r.txts,r.scores):
                b=np.asarray(box)
                rows.append((normalize(txt),float(score),(int(b[:,0].min()),int(b[:,1].min()),int(b[:,0].max()),int(b[:,1].max()))))
        else:
            ok,encoded=cv2.imencode(".png",frame)
            if not ok:raise ValueError("OCR frame")
            import csv
            res=subprocess.run(["tesseract","stdin","stdout","-l","jpn" if self.lang=="ja" else "eng","--psm","6","tsv"],input=encoded.tobytes(),capture_output=True,timeout=30,check=True)
            groups=collections.defaultdict(list)
            for r in csv.DictReader(io.StringIO(res.stdout.decode("utf8")),delimiter="\t"):
                t=normalize(r.get("text",""));c=float(r.get("conf","-1"))
                if t and c>=0:
                    x,y,w,h=[int(r[k]) for k in ("left","top","width","height")]
                    groups[(r["block_num"],r["par_num"],r["line_num"])].append((t,c/100,(x,y,x+w,y+h)))
            for group in groups.values():
                rect=group[0][2]
                for v in group[1:]:rect=merge_rect(rect,v[2])
                rows.append((" ".join(v[0] for v in group),sum(v[1] for v in group)/len(group),rect))
        rows=[v for v in rows if LETTERS.search(v[0]) and len(v[0])<=500 and v[2][3]-v[2][1]>=8]
        if not rows:return None
        rows.sort(key=lambda v:(v[2][1],v[2][0]))
        # Preserve all recognized lines, including low-confidence ones for review.
        txt=normalize(" ".join(v[0] for v in rows))
        if not txt or len(txt)>1200:return None
        rect=rows[0][2]
        for v in rows[1:]:rect=merge_rect(rect,v[2])
        score=min(sum(v[1] for v in rows)/len(rows),min(v[1] for v in rows)+.18)
        return Hit(txt,score,rect)
def recognize(path,ffmpeg,ffprobe,ocr,fps,top):
    import numpy as np
    w,h,duration=metadata(path,ffprobe)
    y=int(h*top)//2*2;crop_h=h-y;outw=min(w,1920)//2*2
    outh=max(2,int(crop_h*outw/w)//2*2)
    filt="setpts=PTS-STARTPTS,fps=%d,crop=%d:%d:0:%d,scale=%d:%d"%(fps,w,crop_h,y,outw,outh)
    cmd=[ffmpeg,"-nostdin","-v","error","-threads","2","-i",str(path),"-map","0:v:0","-an","-sn","-dn","-vf",filt,"-pix_fmt","bgr24","-f","rawvideo","pipe:1"]
    timeline=Timeline(fps);n=0;size=outw*outh*3;prev=None;hit=None
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        while True:
            b=p.stdout.read(size)
            if not b:break
            if len(b)!=size:raise ValueError("Fotograma incompleto")
            frame=np.frombuffer(b,np.uint8).reshape(outh,outw,3)
            # Exact equality only; motion never lets us skip a changed subtitle.
            digest=hashlib.blake2b(b,digest_size=16).digest()
            if digest!=prev:hit=ocr(frame);prev=digest
            scaled=None
            if hit is not None:
                x1,y1,x2,y2=hit.rect
                rect=(max(0,x1/outw),max(0,(y+y1*crop_h/outh)/h),min(1,x2/outw),min(1,(y+y2*crop_h/outh)/h))
                if rect[0]<rect[2] and rect[1]<rect[3]:scaled=Hit(hit.text,hit.score,rect)
            t=n/fps
            if t<duration:timeline.add(t,scaled)
            n+=1
        if p.wait(timeout=15)!=0 or not n:raise ValueError("Decodificación fallida")
    finally:
        p.stdout.close()
        if p.poll() is None:p.kill();p.wait()
    timeline.finish(min(duration,n/fps))
    return {"duration":duration,"width":w,"height":h,"cues":timeline.cues,"uncertain":timeline.uncertain,"samples":n}
class Translator:
    def __init__(self,root,lang):
        side=root/"IA Traductora RenPy";engine=side/"engine"
        owner=read_json(side/"owner-v1.json",65536)
        if owner.get("schema")!="ia-servidor-renpy-v1":raise ValueError("Instala primero el Servidor Ren'Py")
        models=owner.get("engine_sha256",{})
        name="opus_ja_es" if lang=="ja" else "opus_en_es"
        required={"model.bin","config.json","source.spm","target.spm"}
        prefix="models/"+name+"/"
        entries={k:v for k,v in models.items() if isinstance(k,str) and k.startswith(("models/opus_ja_es/","models/opus_en_es/"))}
        for langdir in ("opus_ja_es","opus_en_es"):
            modelprefix="models/"+langdir+"/"
            if not required.issubset({k[len(modelprefix):] for k in entries if k.startswith(modelprefix)}):raise ValueError("Modelo OPUS no verificado")
        for k,v in entries.items():
            if not safe_rel(k) or not isinstance(v,str) or not re.fullmatch("[a-f0-9]{64}",v):raise ValueError("Manifiesto inválido")
            path=engine/k
            if not plain_file(path) or sha(path)!=v:raise ValueError("Huella OPUS distinta")
        # The shared NeuralOPUS constructor checks both model directories.
        self.identity=hashlib.sha256(json.dumps({k:v for k,v in entries.items() if k.startswith(prefix)},sort_keys=True).encode()).hexdigest()
        for folder in (Path(__file__).resolve().parent/"worker",Path(__file__).resolve().parent.parent/"worker"):
            if (folder/"IATraductora.py").is_file():sys.path.insert(0,str(folder));break
        from IATraductora import NeuralOPUS,native_quality_reason
        self.model=NeuralOPUS(engine,pilot_threads=min(2,max(1,(os.cpu_count() or 2)//2)))
        self.quality=native_quality_reason;self.lang=lang
    def valid(self,text,out):
        return (isinstance(out,str) and bool(out) and out!=text and not JP.search(out)
                and len(out)<=1600 and not any(c in out for c in "{}[]\\\x00")
                and not self.quality(self.lang,text,out))
    def __call__(self,text):
        if not LETTERS.search(text) or (self.lang=="en" and JP.search(text)):return None
        try:
            raw=self.model.translate(self.lang,text)
            if not isinstance(raw,str):return None
            out=normalize(raw)
            return out if self.valid(text,out) else None
        except (ValueError,RuntimeError,TypeError):return None
def srt_time(v):
    n=round(v*1000);h,n=divmod(n,3600000);m,n=divmod(n,60000);s,ms=divmod(n,1000)
    return "%02d:%02d:%02d,%03d"%(h,m,s,ms)
def export_srt(path,cues):
    content="\n\n".join("%d\n%s --> %s\n%s"%(i,srt_time(c["start"]),srt_time(c["end"]),c["target"]) for i,c in enumerate(cues,1))
    path.write_text(content+"\n",encoding="utf8")
def install(root,game,side):
    # Independent owned hook: do not modify original Ren'Py installation.
    if not plain_dir(game) or not plain_dir(side):raise ValueError("Ruta inválida")
    hook=game/"ia_servidor_video_r1"
    if hook.exists() and not plain_dir(hook):raise ValueError("Hook no seguro")
    hook.mkdir(exist_ok=True)
    module=Path(__file__).with_name("projection.py").read_bytes()
    digest=hashlib.sha256(module).hexdigest()
    boot=("# IA_RENPY_VIDEO_R1_OWNED\ninit 999 python hide:\n"
          "    import os, sys, hashlib, types, renpy\n"
          "    try:\n"
          "        _path = os.path.join(renpy.config.basedir, 'IA Traductora RenPy Video', 'projection.py')\n"
          "        with open(_path, 'rb') as _f:\n"
          "            _raw = _f.read(131072)\n"
          "        if hashlib.sha256(_raw).hexdigest() == '"+digest+"':\n"
          "            _module = types.ModuleType('_ia_renpy_video_r1')\n"
          "            sys.modules[_module.__name__] = _module\n"
          "            exec(compile(_raw, _path, 'exec'), _module.__dict__)\n"
          "            _module.install(renpy)\n"
          "    except Exception:\n"
          "        pass\n").encode("utf8")
    for dest,value in ((side/"projection.py",module),(hook/"boot.rpy",boot)):
        if dest.exists():
            if not plain_file(dest) or dest.read_bytes()!=value:raise ValueError("Archivo de módulo distinto: no se sobrescribe")
        else:
            with dest.open("xb") as f:f.write(value)
def prepare(args):
    root=Path(args.root).resolve();game=root/"game";side=root/SIDECAR
    if not plain_dir(game):raise ValueError("Carpeta game no encontrada")
    items,issues=inventory(game)
    ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:raise ValueError("FFmpeg y FFprobe deben estar en PATH")
    # Ogg is also a common audio container, not automatically a movie.
    audio=0;filtered=[]
    for m in items:
        if Path(m.name).suffix.lower()==".ogg":
            try:
                with tempfile.TemporaryDirectory(prefix="ia-video-probe-") as tmp:
                    file=Path(tmp)/"clip.ogg";m.extract(file)
                    stream=json.loads(subprocess.check_output([ffprobe,"-v","error","-show_entries","stream=codec_type","-of","json",str(file)],timeout=40))
                    if not any(v.get("codec_type")=="video" for v in stream["streams"]):
                        audio+=1;continue
            except (ValueError,OSError,subprocess.SubprocessError,KeyError):
                issues.append({"name":m.name,"reason":"OGG_PROBE_FAILED"});continue
        filtered.append(m)
    items=filtered
    if args.inventory:
        print(json.dumps({"videos":len(items),"audio_only_excluded":audio,"issues":issues},ensure_ascii=False));return
    installed=root/"IA Traductora RenPy"
    if not plain_dir(installed) or not plain_file(installed/"owner-v1.json"):raise ValueError("Instala antes la IA Traductora Ren'Py")
    if any(installed.glob("session-*.json")):raise ValueError("Cierra el juego antes de preparar")
    if side.exists() and not plain_dir(side):raise ValueError("Carpeta de salida insegura")
    side.mkdir(exist_ok=True)
    for d in ("ocr","srt"):
        dest=side/d
        if dest.exists() and not plain_dir(dest):raise ValueError("Caché insegura")
        dest.mkdir(exist_ok=True)
    lock=side/"prepare.lock"
    with lock.open("x",encoding="ascii") as f:f.write(str(os.getpid()))
    try:
        ocr=OCR(args.backend,args.lang,args.white);translate=Translator(root,args.lang)
        policy={"version":SCHEMA,"fps":args.fps,"top":args.top,"ocr":args.backend,"lang":args.lang,"white":args.white}
        ph=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest()[:20]
        mempath=side/("translations-"+translate.identity+".json")
        mem=read_json(mempath) if mempath.exists() else {}
        if not isinstance(mem,dict):raise ValueError("Memoria inválida")
        report={"schema":SCHEMA,"policy":policy,"total":len(items),"audio_only_excluded":audio,"issues":issues,"videos":{}}
        manifest={"schema":SCHEMA,"videos":{}}
        old=side/"subtitles.json"
        if old.exists():
            prior=read_json(old)
            if prior.get("schema")!=SCHEMA:raise ValueError("Manifiesto anterior inválido")
            manifest["videos"]=prior.get("videos",{})
        available={m.name for m in items}
        manifest["videos"]={k:v for k,v in manifest["videos"].items() if k in available}
        selected=items[:args.limit] if args.limit else items
        for i,m in enumerate(selected,1):
            try:
                with tempfile.TemporaryDirectory(prefix="ia-video-") as tmp:
                    file=Path(tmp)/("clip"+Path(m.name).suffix.lower());digest=m.extract(file)
                    key=digest+"-"+ph;cache=side/"ocr"/(key+".json")
                    if cache.exists():data=read_json(cache)
                    else:
                        data=recognize(file,ffmpeg,ffprobe,ocr,args.fps,args.top);atomic(cache,data)
                    cues=[];missing=0
                    for c in data["cues"]:
                        text=c["source"];target=mem.get(text)
                        if not translate.valid(text,target):
                            target=translate(text)
                            if target is not None:mem[text]=target
                        if target is None:missing+=1;continue
                        cues.append({**c,"target":target})
                    status="translated" if cues and not missing and not data["uncertain"] else "review" if cues or missing or data["uncertain"] else "no_text_detected"
                    rec={"sha256":digest,"container":m.source.relative_to(game).as_posix(),"stamp":m.fingerprint,"duration":data["duration"],"cues":cues,"width":data["width"],"height":data["height"]}
                    # Publish accepted spans only. Failed spans retain original.
                    manifest["videos"][m.name]=rec
                    if cues:export_srt(side/"srt"/(digest+".srt"),cues)
                    report["videos"][m.name]={"status":status,"recognized":len(data["cues"]),"translated":len(cues),"uncertain":data["uncertain"],"rejected":missing,"samples":data["samples"]}
            except (ValueError,OSError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError) as e:
                manifest["videos"].pop(m.name,None)
                report["videos"][m.name]={"status":"error","reason":type(e).__name__}
            atomic(mempath,mem);atomic(side/"subtitles.json",manifest);atomic(side/"report.json",report)
            print("[%d/%d] %s"%(i,len(selected),report["videos"][m.name]["status"]),flush=True)
        install(root,game,side)
        counts=collections.Counter(x["status"] for x in report["videos"].values())
        print(json.dumps({"videos":len(items),"processed":len(selected),"states":counts,"inventory_issues":len(issues)},ensure_ascii=False),flush=True)
        # A run must never label unresolved video text as complete.
        return 2 if issues or len(selected)!=len(items) or counts["error"] or counts["review"] else 0
    finally:
        lock.unlink(missing_ok=True)
def main():
    p=argparse.ArgumentParser(description="Servidor Ren'Py Video R1")
    p.add_argument("root",help="Carpeta del juego descomprimido")
    p.add_argument("--lang",choices=["en","ja"],default="en")
    p.add_argument("--backend",choices=["rapid","tesseract"],default="rapid")
    p.add_argument("--white",action="store_true",help="Subtítulos claros sobre fondo variable")
    p.add_argument("--fps",type=int,choices=range(1,13),default=6)
    p.add_argument("--top",type=float,default=.82)
    p.add_argument("--limit",type=int,default=0,help="0 = toda la biblioteca")
    p.add_argument("--inventory",action="store_true")
    a=p.parse_args()
    if not .60<=a.top<=.95 or a.limit<0:p.error("top/limit inválido")
    try:return prepare(a) or 0
    except (ValueError,OSError,RuntimeError,ImportError) as e:print("IA_VIDEO_ERROR:",str(e),file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
