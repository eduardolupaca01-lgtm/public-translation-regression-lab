#!/usr/bin/env python3
"""R3 pilot: local temporal repair, transparent patches, original media untouched."""
from __future__ import annotations
import argparse,bisect,collections,hashlib,json,math,os,re,shutil,subprocess,sys,tempfile,uuid
from pathlib import Path
from functools import lru_cache
import cv2
import numpy as np
if not Path(__file__).with_name("prepare.py").is_file():
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"renpy_video"))
from prepare import inventory,read_json,plain_dir,plain_file,atomic,metadata,stamp,safe_rel,OCR,Translator,recognize,export_srt
from neural import Lama,ResearchVideo,SHA as LAMA_SHA
SCHEMA="ia-renpy-video-r3-clean3"
SIDE="IA Traductora RenPy Video R3"
HOOK="ia_servidor_video_r3"
R1="IA Traductora RenPy Video"
def folder(p):
    if p.exists() and not plain_dir(p):raise ValueError("Carpeta insegura: "+str(p))
    p.mkdir(exist_ok=True)
    return p
def rect_px(rect,w,h,pad=0):
    if len(rect)!=4 or not all(isinstance(x,(float,int)) and math.isfinite(x) for x in rect):raise ValueError("Rectangulo invalido")
    x1,y1,x2,y2=rect
    if not 0<=x1<x2<=1 or not .60<=y1<y2<=1:raise ValueError("Rectangulo fuera de zona")
    return max(0,int(x1*w)-pad),max(0,int(y1*h)-pad),min(w,math.ceil(x2*w)+pad),min(h,math.ceil(y2*h)+pad)
def white_core(im):
    lo=im.min(2);hi=im.max(2)
    return ((lo>=185)&((hi-lo)<=42)).astype(np.uint8)
def glyph_core(im,box):
    x,y,x2,y2=box
    crop=im[y:y2,x:x2];out=np.zeros(im.shape[:2],np.uint8)
    if not crop.size:return out
    core=white_core(crop);gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    n,labels,stats,_=cv2.connectedComponentsWithStats(core,connectivity=8)
    dark=cv2.dilate((gray<110).astype(np.uint8),np.ones((7,7),np.uint8))
    good=np.zeros(core.shape,np.uint8);height=y2-y
    for i in range(1,n):
        _,_,cw,ch,area=stats[i]
        if not (2<=area<=max(40,height*height*2) and ch<=height and cw<=max(12,5*ch)):continue
        comp=labels==i
        if np.count_nonzero(dark[comp])<.12*area:continue
        good[comp]=1
    out[y:y2,x:x2]=good
    return out
def grow(mask,r):
    return cv2.dilate(mask,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1)))
def consensus(frames,indices,box):
    chosen=np.unique(np.linspace(indices[0],indices[-1],min(12,len(indices)),dtype=int))
    hits=np.stack([glyph_core(frames[i],box) for i in chosen])
    return (hits.mean(axis=0)>=.55).astype(np.uint8)
def repair(im,mask,donors,neural=None,measure=False):
    """Copy only trustworthy exposed pixels; use Telea for small residual strokes."""
    out=im.copy();left=mask.astype(bool);total=int(left.sum());recovered=0
    if not total:return out,0,0
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY);h,w=gray.shape
    yy,xx=np.mgrid[:h,:w].astype(np.float32)
    clean=cv2.inpaint(gray,mask,3,cv2.INPAINT_TELEA)
    for donor in donors:
        other,omask=donor[:2];static_only=len(donor)>2 and donor[2]
        if not left.any():break
        og=cv2.cvtColor(other,cv2.COLOR_BGR2GRAY)
        both=(mask==0)&(omask==0)
        if both.sum()<.55*mask.size:continue
        delta=np.abs(gray.astype(np.int16)-og.astype(np.int16))
        # Fast exact-position route for nearly static shots.
        if np.median(delta[both])<=2 and np.quantile(delta[both],.90)<=7:
            warped=other
            den=cv2.blur(both.astype(np.float32),(41,41))
            loc=cv2.blur(delta.astype(np.float32)*both,(41,41))/np.maximum(den,.01)
            valid=(omask==0)&(den>.08)&(loc<=7)
        else:
            if static_only:continue
            oc=cv2.inpaint(og,omask,3,cv2.INPAINT_TELEA)
            if np.median(delta[both])>35:continue
            def flow(a,b):
                sw,sh=max(16,w//2),max(16,h//2)
                f=cv2.calcOpticalFlowFarneback(cv2.resize(a,(sw,sh)),cv2.resize(b,(sw,sh)),None,.5,3,15,3,5,1.2,0)
                f=cv2.resize(f,(w,h));f[:,:,0]*=w/sw;f[:,:,1]*=h/sh
                return f
            f=flow(clean,oc);b=flow(oc,clean);mx=xx+f[:,:,0];my=yy+f[:,:,1]
            warped=cv2.remap(other,mx,my,cv2.INTER_LINEAR)
            back=cv2.remap(b,mx,my,cv2.INTER_LINEAR)
            consistent=np.linalg.norm(f+back,axis=2)<1.25
            exposed=cv2.remap(grow(omask,2),mx,my,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT,borderValue=1)==0
            known=(mask==0)&exposed&consistent
            if known.sum()<.45*mask.size:continue
            err=np.abs(gray.astype(np.float32)-cv2.cvtColor(warped,cv2.COLOR_BGR2GRAY).astype(np.float32))
            if np.median(err[known])>9 or np.quantile(err[known],.90)>30:continue
            den=cv2.blur(known.astype(np.float32),(15,15))
            loc=cv2.blur(err*known,(15,15))/np.maximum(den,.01)
            valid=exposed&consistent&(den>.20)&(loc<9)&(mx>=1)&(mx<w-2)&(my>=1)&(my<h-2)
        take=left&valid
        out[take]=warped[take];recovered+=int(take.sum());left[take]=False
    remaining=int(left.sum())
    if measure:return out,recovered,remaining
    if remaining:
        lm=left.astype(np.uint8)
        # Reject large holes instead of painting an entire subtitle rectangle.
        if neural is not None and remaining>=12:
            filled=neural.fill(out,lm)
        else:
            if cv2.distanceTransform(lm,cv2.DIST_L2,5).max()>9 or remaining>.20*mask.size:
                raise ValueError("Hueco demasiado grande para el backend ligero")
            filled=cv2.inpaint(out,lm,4,cv2.INPAINT_TELEA)
        out[left]=filled[left]
    assert np.array_equal(out[mask==0],im[mask==0])
    return out,recovered,remaining
def decode_crop(file,roi,work,ffmpeg,ffprobe,duration):
    x,y,w,h=roi
    if duration>180:raise ValueError("Piloto limitado a clips de hasta 180 s")
    cmd=[ffprobe,"-v","error","-select_streams","v:0","-show_frames","-show_entries","frame=best_effort_timestamp_time","-of","json",str(file)]
    frames=json.loads(subprocess.check_output(cmd,timeout=180))["frames"]
    times=[float(f["best_effort_timestamp_time"]) for f in frames]
    if not times or len(times)>10800 or not all(math.isfinite(t) for t in times):raise ValueError("PTS invalidos")
    start=times[0];times=[round(t-start,6) for t in times]
    if any(b<=a for a,b in zip(times,times[1:])):raise ValueError("PTS no monotono")
    size=len(times)*w*h*3
    if size>4*1024**3 or shutil.disk_usage(work).free<size+256*1024**2:raise ValueError("Espacio temporal insuficiente")
    raw=work/"frames.bgr"
    with raw.open("wb") as out:
        subprocess.run([ffmpeg,"-nostdin","-v","error","-threads","2","-i",str(file),"-map","0:v:0","-an","-sn","-dn","-vf",f"crop={w}:{h}:{x}:{y}","-fps_mode","passthrough","-pix_fmt","bgr24","-f","rawvideo","pipe:1"],stdout=out,check=True,timeout=600)
    if raw.stat().st_size!=size:raise ValueError("PTS y fotogramas no coinciden")
    return times,np.memmap(raw,dtype=np.uint8,mode="r",shape=(len(times),h,w,3))
def valid_cues(rec):
    last=0;out=[]
    for c in rec["cues"]:
        a,b=float(c["start"]),float(c["end"]);t=c["target"]
        if not (last<=a<b<=float(rec["duration"])+.001 and isinstance(t,str) and 0<len(t)<=1600 and not any(x in t for x in "{}[]\\\x00")):raise ValueError("Cue OCR invalido")
        rect_px(c["rect"],int(rec["width"]),int(rec["height"]))
        out.append(c);last=b
    return out
def process_clip(file,rec,dest,work,ffmpeg,ffprobe,backend='temporal',model=None,escalation=None):
    w,h,duration=metadata(file,ffprobe)
    if (w,h)!=(rec["width"],rec["height"]) or abs(duration-rec["duration"])>.25 or w>4096 or h>2160:raise ValueError("Geometria OCR distinta")
    cues=valid_cues(rec);pad=max(8,round(h*.012))
    boxes=[rect_px(c["rect"],w,h,pad) for c in cues]
    x=min(b[0] for b in boxes)//2*2;y=min(b[1] for b in boxes)//2*2
    x2=min(w,(max(b[2] for b in boxes)+1)//2*2);y2=min(h,(max(b[3] for b in boxes)+1)//2*2)
    rw=(x2-x)//2*2;rh=(y2-y)//2*2
    if rw<16 or rh<16 or rh>h*.42:raise ValueError("Zona de subtitulos no compatible")
    roi=[x,y,rw,rh];times,frames=decode_crop(file,roi,work,ffmpeg,ffprobe,duration)
    rad=max(2,min(5,round(h*.0035)))
    output=[];reviews=[];decisions=[];temporal=spatial=0;calls_before=getattr(model,'calls',0);extra_before=getattr(escalation,'calls',0)
    local=[(max(0,b[0]-x),max(0,b[1]-y),min(rw,b[2]-x),min(rh,b[3]-y)) for b in boxes]
    @lru_cache(maxsize=32)
    def donor_mask(i):
        # Deliberately conservative: never copy bright subtitle-like pixels.
        return grow(white_core(frames[i]),rad+2)
    try:
        for j,c in enumerate(cues):
            lo=bisect.bisect_left(times,c["start"]);hi=bisect.bisect_left(times,c["end"])
            if hi<=lo:reviews.append({"cue":j,"reason":"NO_NATIVE_FRAMES"});continue
            box=local[j];stable=consensus(frames,list(range(lo,hi)),box)
            if stable.sum()<8:reviews.append({"cue":j,"reason":"GLYPHS_NOT_CONFIRMED"});continue
            allowed=grow(stable,2);support=int(stable.sum());ids=[]
            # Trim only edge frames; never bridge an interior disappearance.
            for i in range(lo,hi):
                core=glyph_core(frames[i],box)&allowed
                if (core&stable).sum()>=max(5,.48*support):ids.append(i)
            if not ids or len(ids)!=ids[-1]-ids[0]+1 or len(ids)<.65*(hi-lo):
                reviews.append({"cue":j,"reason":"UNSTABLE_GLYPHS"});continue
            first,last=ids[0],ids[-1]+1;written=[];ct=cs=0
            try:
                def mask_for(i):
                    if not first<=i<last:return donor_mask(i)
                    core=glyph_core(frames[i],box)&allowed
                    mask=grow(core|stable,rad)
                    if mask.sum()>.35*mask.size:raise ValueError("Mascara demasiado grande")
                    return mask
                def donors_for(i,mask):
                    candidates=[]
                    for t in (times[i]-.20,times[i]+.20,times[i]-.55,times[i]+.55,times[first]-.12,times[last-1]+.12):
                        k=min(len(times)-1,bisect.bisect_left(times,t))
                        if k!=i and k not in candidates:candidates.append(k)
                    for k in (first-1,first-3,last,last+2,0,len(times)-1):
                        if 0<=k<len(times) and k!=i and k not in candidates:candidates.append(k)
                    candidates.sort(key=lambda k:(int((donor_mask(k)&mask).sum()),abs(times[k]-times[i])))
                    return [(frames[k],donor_mask(k),abs(times[k]-times[i])>.85) for k in candidates[:4]]
                actual=backend;used=model;coverage=None;motion=None
                if backend=="auto":
                    # Estimate the recoverable area with the real donor path, no neural inference.
                    fractions=[];motions=[]
                    for i in np.unique(np.linspace(first,last-1,min(3,last-first),dtype=int)):
                        im=frames[i];mask=mask_for(i)
                        _,a,b=repair(im,mask,donors_for(i,mask),measure=True)
                        fractions.append(a/max(1,a+b))
                        prev=frames[max(0,i-2)]
                        known=mask==0
                        motions.append(float(np.mean(np.abs(im[known].astype(np.float32)-prev[known].astype(np.float32)))) if known.any() else 255.)
                    coverage=float(np.mean(fractions));motion=float(np.mean(motions))
                    # Provisional thresholds; report rather than claim verified quality.
                    if escalation is not None and coverage<.90 and motion>=3.5:
                        actual=escalation.kind;used=escalation
                decisions.append({"cue":j,"route":actual,"estimated_recovery":coverage,"motion_mae":motion})
                if actual in ("sttn","propainter","diffueraser","clear"):
                    seq=used.sequence(frames,first,last,mask_for)
                else:seq=((i,None) for i in range(first,last))
                for i,pred in seq:
                    im=frames[i];mask=mask_for(i)
                    if pred is not None:
                        restored=im.copy();restored[mask>0]=pred[mask>0];a,b=0,int(mask.sum())
                    elif actual=="lama":
                        restored=used.fill(im,mask);a,b=0,int(mask.sum())
                    else:
                        restored,a,b=repair(im,mask,donors_for(i,mask),used if actual=="auto" else None)
                    rgba=np.zeros((rh,rw,4),np.uint8);rgba[:,:,:3][mask>0]=restored[mask>0];rgba[:,:,3]=mask*255
                    ok,png=cv2.imencode(".png",rgba,[cv2.IMWRITE_PNG_COMPRESSION,3])
                    if not ok:raise ValueError("PNG")
                    p=dest/f"{i:06d}.png";p.write_bytes(png.tobytes());written.append(p);ct+=a;cs+=b
                end=min(float(c["end"]),times[last] if last<len(times) else duration)
                output.append({"start":times[first],"end":end,"first":first,"last":last,"rect":c["rect"],"target":c["target"]})
                temporal+=ct;spatial+=cs
            except (ValueError,cv2.error,OSError,RuntimeError,subprocess.SubprocessError) as e:
                for p in written:p.unlink(missing_ok=True)
                reviews.append({"cue":j,"reason":str(e)[:160]})
    finally:
        donor_mask.cache_clear()
        del frames
    return {"width":w,"height":h,"roi":roi,"times":times,"cues":output}, {"accepted":len(output),"review":reviews,"temporal_pixels":temporal,"spatial_or_neural_pixels":spatial,"backend":backend,"neural_calls":getattr(model,"calls",0)-calls_before,"external_calls":getattr(escalation,"calls",0)-extra_before,"decisions":decisions}
def install(root,game,side):
    hook=folder(game/HOOK)
    code=Path(__file__).with_name("projection_r3.py").read_bytes()
    digest=hashlib.sha256(code).hexdigest()
    boot=("# IA_RENPY_VIDEO_R3_OWNED\ninit 998 python hide:\n"
          "    import os, sys, hashlib, types, renpy\n"
          "    try:\n"
          "        _path=os.path.join(renpy.config.basedir,'"+SIDE+"','projection_r3.py')\n"
          "        with open(_path,'rb') as _f:\n"
          "            _raw=_f.read(131072)\n"
          "        if hashlib.sha256(_raw).hexdigest()=='"+digest+"':\n"
          "            _mod=types.ModuleType('_ia_renpy_video_r3')\n"
          "            sys.modules[_mod.__name__]=_mod\n"
          "            exec(compile(_raw,_path,'exec'),_mod.__dict__)\n"
          "            _mod.install(renpy)\n"
          "    except Exception:\n"
          "        pass\n").encode("utf8")
    for p,data in ((side/"projection_r3.py",code),(hook/"boot.rpy",boot)):
        if p.exists():
            if not plain_file(p) or p.read_bytes()!=data:raise ValueError("Modulo R3 distinto: no se sobrescribe")
        else:
            with p.open("xb") as f:f.write(data)
class FastOCR:
    """Exact binary input cache: no fuzzy text or frame skipping."""
    def __init__(self,lang):
        self.ocr=OCR("rapid",lang,True);self.cache=collections.OrderedDict()
    def __call__(self,frame):
        low=frame.min(axis=2);high=frame.max(axis=2)
        mask=(low>=205)&((high-low)<40)
        if not mask.any():return None
        key=(mask.shape,hashlib.blake2b(np.packbits(mask).tobytes(),digest_size=16).digest())
        if key in self.cache:
            self.cache.move_to_end(key);return self.cache[key]
        hit=self.ocr(frame);self.cache[key]=hit
        if len(self.cache)>64:self.cache.popitem(last=False)
        return hit
class Fresh:
    def __init__(self,root,side,args,ffmpeg,ffprobe):
        self.root=root;self.side=side;self.args=args;self.ffmpeg=ffmpeg;self.ffprobe=ffprobe
        self.ocr=None;self.translate=None;self.mem=None
        self.policy={"version":"r3-ocr-v3","fps":args.fps,"top":args.top,"lang":args.lang,"white":True}
        self.ph=hashlib.sha256(json.dumps(self.policy,sort_keys=True).encode()).hexdigest()[:20]
        self.cache=folder(side/"ocr");self.srt=folder(side/"srt")
    def record(self,m,file,digest):
        path=self.cache/(digest+"-"+self.ph+".json")
        if path.exists():data=read_json(path)
        else:
            if self.ocr is None:self.ocr=FastOCR(self.args.lang)
            data=recognize(file,self.ffmpeg,self.ffprobe,self.ocr,self.args.fps,self.args.top)
            atomic(path,data)
        if data["cues"] and self.translate is None:
            self.translate=Translator(self.root,self.args.lang)
            self.mempath=self.side/("translations-"+self.translate.identity+".json")
            self.mem=read_json(self.mempath) if self.mempath.exists() else {}
        cues=[];rejected=0
        for c in data["cues"]:
            source=c["source"];target=self.mem.get(source)
            if not self.translate.valid(source,target):
                target=self.translate(source)
                if target is not None:self.mem[source]=target
            if target is None:rejected+=1;continue
            cues.append({**c,"target":target})
        if self.mem is not None:atomic(self.mempath,self.mem)
        if cues:export_srt(self.srt/(digest+".srt"),cues)
        return {"sha256":digest,"container":m.source.relative_to(self.root/"game").as_posix(),"stamp":m.fingerprint,"duration":data["duration"],"width":data["width"],"height":data["height"],"cues":cues},{"recognized":len(data["cues"]),"translated":len(cues),"uncertain":data["uncertain"],"rejected":rejected,"samples":data["samples"],"origin":"R3"}
def run(args):
    root=Path(args.root).resolve();game=root/"game";r1=root/R1
    if not plain_dir(game):raise ValueError("Selecciona la carpeta principal del juego")
    if r1.exists() or (game/"ia_servidor_video_r1").exists():raise ValueError("PRUEBA LIMPIA: selecciona otra copia sin R1; no se lee ni modifica R1")
    if any((root/"IA Traductora RenPy").glob("session-*.json")):raise ValueError("Cierra solo el juego seleccionado")
    if not plain_file(root/"IA Traductora RenPy"/"owner-v1.json"):raise ValueError("Instala primero la IA Traductora RenPy normal en esta copia")
    ffmpeg=shutil.which("ffmpeg");ffprobe=shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:raise ValueError("Faltan FFmpeg/FFprobe")
    side=folder(root/SIDE);hook=folder(game/HOOK);patches=folder(hook/"patches")
    external=("sttn","propainter","diffueraser","clear")
    escalation=None
    def make_external(kind):
        if not args.research_only or not args.model_repo or not args.model_python or not args.model_manifest:raise ValueError("Motor externo: requiere --research-only, --model-repo, --model-python y --model-manifest")
        return ResearchVideo(kind,args.model_repo,args.model_python,ffmpeg,args.fp16,args.model_manifest,args.clear_base)
    if args.backend in external:model=make_external(args.backend)
    elif args.backend in ("auto","lama"):
        model=Lama(Path(__file__).resolve().parent/"models")
        if getattr(args,"escalate",None):
            if args.backend!="auto":raise ValueError("--escalate requiere --backend auto")
            escalation=make_external(args.escalate)
    else:model=None
    lock=side/"prepare.lock"
    with lock.open("x") as f:f.write(str(os.getpid()))
    try:
        items,issues=inventory(game);by_name={m.name:m for m in items}
        candidates=[m for m in items if not args.match or args.match.casefold() in m.name.casefold()]
        candidates.sort(key=lambda m:("cinematic dialouge" not in m.name.casefold(),m.name.casefold()))
        selected=candidates if args.all else candidates[:args.limit]
        if not selected:raise ValueError("No hay videos que coincidan")
        fresh=Fresh(root,side,args,ffmpeg,ffprobe)
        manifest={"schema":SCHEMA,"videos":{}};report={"schema":SCHEMA,"backend":args.backend,"clean_trial":True,"escalation":getattr(args,"escalate",None),"ocr_policy":fresh.policy,"available":len(candidates),"selected":len(selected),"inventory_issues":issues,"videos":{}}
        prior=side/"natural.json"
        if prior.exists():
            old=read_json(prior)
            if old.get("schema")==SCHEMA:
                manifest["videos"]={n:v for n,v in old["videos"].items() if n in by_name and v.get("stamp")==by_name[n].fingerprint and re.fullmatch("[a-f0-9]{24}-[a-f0-9]{12}",str(v.get("folder","")))}
        for index,m in enumerate(selected,1):
            name=m.name;tempdest=None;ocrstats={}
            print(f"[{index}/{len(selected)}] Analizando {name}",flush=True)
            try:
                with tempfile.TemporaryDirectory(prefix="ia-video-r3-") as tmp:
                    work=Path(tmp);file=work/("clip"+Path(name).suffix);digest=m.extract(file)
                    if Path(name).suffix.lower()==".ogg":
                        streams=json.loads(subprocess.check_output([ffprobe,"-v","error","-show_entries","stream=codec_type","-of","json",str(file)],timeout=40))
                        if not any(s.get("codec_type")=="video" for s in streams["streams"]):
                            report["videos"][name]={"status":"audio_only_excluded"};continue
                    rec,ocrstats=fresh.record(m,file,digest)
                    if not rec["cues"]:
                        manifest["videos"].pop(name,None)
                        report["videos"][name]={"status":"review" if ocrstats.get("uncertain") or ocrstats.get("rejected") else "no_text_detected",**ocrstats};continue
                    key=hashlib.sha256(json.dumps([SCHEMA,args.backend,LAMA_SHA,rec],sort_keys=True).encode()).hexdigest()
                    existing=manifest["videos"].get(name,{})
                    if args.backend not in external and escalation is None and existing.get("key")==key and not existing.get("review") and re.fullmatch("[a-f0-9]{24}-[a-f0-9]{12}",str(existing.get("folder",""))) and existing.get("cues") and all(plain_file(patches/existing["folder"]/f"{i:06d}.png") for c in existing["cues"] for i in range(c["first"],c["last"])):
                        report["videos"][name]={"status":"cached","accepted":len(existing["cues"]),**ocrstats};continue
                    ident=key[:24]+"-"+uuid.uuid4().hex[:12];tempdest=folder(patches/ident)
                    print("  Reconstruyendo letras con "+args.backend+"...",flush=True)
                    data,stats=process_clip(file,rec,tempdest,work,ffmpeg,ffprobe,args.backend,model,escalation)
                    if data["cues"]:
                        manifest["videos"][name]={**data,"key":key,"folder":ident,"review":stats["review"],"container":rec["container"],"stamp":rec["stamp"],"sha256":digest}
                        tempdest=None
                    else:manifest["videos"].pop(name,None)
                    report["videos"][name]={"status":"natural" if data["cues"] and not stats["review"] and not ocrstats.get("uncertain") and not ocrstats.get("rejected") else "review",**ocrstats,**stats}
            except (ValueError,KeyError,TypeError,OSError,RuntimeError,cv2.error,subprocess.SubprocessError,ImportError) as e:
                manifest["videos"].pop(name,None);report["videos"][name]={"status":"error","reason":str(e)[:300],**ocrstats}
            finally:
                if tempdest is not None:shutil.rmtree(tempdest)
                atomic(side/"natural.json",manifest);atomic(side/"report-r3.json",report)
                print(f"[{index}/{len(selected)}] {report['videos'].get(name,{}).get('status','interrupted')} {name}",flush=True)
        if manifest["videos"]:install(root,game,side)
        print(json.dumps({"selected":len(selected),"states":collections.Counter(v["status"] for v in report["videos"].values()),"installed":bool(manifest["videos"]),"neural_calls":getattr(model,"calls",0)},ensure_ascii=False),flush=True)
        return 2 if any(v["status"] in ("review","error") for v in report["videos"].values()) else 0
    finally:lock.unlink(missing_ok=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("root");p.add_argument("--limit",type=int,default=3);p.add_argument("--all",action="store_true");p.add_argument("--match",default="")
    p.add_argument("--backend",choices=["auto","lama","temporal","sttn","propainter","diffueraser","clear"],default="auto")
    p.add_argument("--fps",type=int,choices=range(2,13),default=4);p.add_argument("--top",type=float,default=.86);p.add_argument("--lang",choices=["en","ja"],default="en")
    p.add_argument("--escalate",choices=["sttn","propainter","diffueraser","clear"]);p.add_argument("--model-repo");p.add_argument("--model-python");p.add_argument("--model-manifest");p.add_argument("--clear-base");p.add_argument("--research-only",action="store_true");p.add_argument("--fp16",action="store_true")
    a=p.parse_args()
    if a.limit<1 or not .60<=a.top<=.95:p.error("limit/top invalido")
    try:return run(a)
    except (ValueError,OSError,KeyError,TypeError,RuntimeError,ImportError) as e:print("R3 ERROR:",e,file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
