"""Synthetic paired ROI benchmark. Measures actual inference; no game files needed."""
import argparse,json,math,time,shutil
from pathlib import Path
import cv2,numpy as np
from natural import repair,glyph_core,grow
from neural import Lama,ResearchVideo
def fixtures(quick=False):
    # Six motion/background variants at two ROI scales. Ground truth is known.
    for scale in ((1,) if quick else (1,2)):
        h,w=72*scale,280*scale;yy,xx=np.mgrid[:h,:w]
        for k in range(2 if quick else 6):
            clean=[];burned=[];truth=[];masks=[]
            for i in range(6 if quick else 12):
                offset=i*scale*(k%3)
                if k==0:base=np.stack([45+xx%12,60+yy%15,75+xx%17],axis=2)
                else:base=np.stack([45+32*(np.sin((xx-offset)/13)+1),55+28*(np.cos((yy+offset)/9)+1),60+25*(np.sin((xx+yy-offset)/15)+1)],axis=2)
                im=base.astype(np.uint8)
                if k>=3:cv2.circle(im,(int((50+i*10)*scale),35*scale),19*scale,(140,60,90),-1,cv2.LINE_AA)
                withtext=im.copy()
                if 1<=i<(5 if quick else 11):
                    cv2.putText(withtext,"Hello" if k%2==0 else "Welcome home",(24*scale,49*scale),cv2.FONT_HERSHEY_SIMPLEX,.85*scale,(0,0,0),5*scale,cv2.LINE_AA)
                    cv2.putText(withtext,"Hello" if k%2==0 else "Welcome home",(24*scale,49*scale),cv2.FONT_HERSHEY_SIMPLEX,.85*scale,(255,255,255),2*scale,cv2.LINE_AA)
                m=grow(glyph_core(withtext,(0,12*scale,w,h)),4*scale)
                clean.append(im);burned.append(withtext);truth.append(np.any(im!=withtext,axis=2));masks.append(m)
            yield f"roi{w}x{h}-case{k}",clean,burned,truth,masks
def score(clean,burned,truth,masks,result):
    c,b,r=map(np.asarray,(clean,burned,result));tr=np.asarray(truth);m=np.asarray(masks)>0
    err=r.astype(float)-c.astype(float)
    mse=float(np.mean(err[tr]**2)) if tr.any() else 0
    mae=float(np.mean(np.abs(err[tr]))) if tr.any() else 0
    outside=float(np.abs(r.astype(float)-b.astype(float))[~m].mean())
    assert outside==0
    coverage=float((tr&m).sum()/max(1,tr.sum()))
    # Temporal residual difference relative to clean reference; not optical-flow TWE.
    valid=(tr[1:]|tr[:-1]);flicker=float(np.mean(np.abs(np.diff(err,axis=0))[valid])) if valid.any() else 0
    vals=[]
    for x,y in zip(c,r):
        x=x.astype(np.float32);y=y.astype(np.float32)
        mu1=cv2.GaussianBlur(x,(11,11),1.5);mu2=cv2.GaussianBlur(y,(11,11),1.5)
        v1=cv2.GaussianBlur(x*x,(11,11),1.5)-mu1*mu1;v2=cv2.GaussianBlur(y*y,(11,11),1.5)-mu2*mu2
        cov=cv2.GaussianBlur(x*y,(11,11),1.5)-mu1*mu2
        s=((2*mu1*mu2+6.5025)*(2*cov+58.5225))/((mu1*mu1+mu2*mu2+6.5025)*(v1+v2+58.5225))
        vals.append(float(s.mean()))
    return {"masked_mae":mae,"masked_psnr_db":10*math.log10(255**2/mse) if mse else None,"ssim_full_roi":float(np.mean(vals)),"outside_mask_mae":outside,"glyph_coverage":coverage,"temporal_residual_delta":flicker}
def run_bench(args):
    model=Lama(Path(__file__).resolve().parent/"models") if args.backend in ("auto","lama") else None
    ext=None
    if args.backend in ("sttn","propainter","diffueraser","clear"):
        if not args.research_only:raise ValueError("Motor externo requiere autorizacion de investigacion")
        ext=ResearchVideo(args.backend,args.model_repo,args.model_python,shutil.which("ffmpeg"),args.fp16,args.model_manifest,args.clear_base)
    rows=[]
    for name,clean,burned,truth,masks in fixtures(args.quick):
        tick=time.perf_counter();before=getattr(model or ext,"calls",0);result=[]
        try:
            if ext is not None:
                raw=ext.window(burned,masks)
                for im,m,pred in zip(burned,masks,raw):
                    o=im.copy();o[m>0]=pred[m>0];result.append(o)
            else:
                for i,(im,mask) in enumerate(zip(burned,masks)):
                    if args.backend=="lama":out=model.fill(im,mask)
                    else:out,_,_=repair(im,mask,[(burned[j],masks[j],abs(i-j)>3) for j in (0,len(burned)-1) if i!=j],model)
                    result.append(out)
            row={"case":name,"status":"ok",**score(clean,burned,truth,masks,result)}
        except (ValueError,RuntimeError,OSError,cv2.error) as e:row={"case":name,"status":"review","reason":str(e)[:200]}
        row.update(seconds=round(time.perf_counter()-tick,3),neural_calls=getattr(model or ext,"calls",0)-before)
        rows.append(row);print(json.dumps(row),flush=True)
    report={"schema":"r3-benchmark-v1","backend":args.backend,"synthetic_roi_only":True,"provider":getattr(model,"provider",None),"cases":rows}
    Path(args.output).write_text(json.dumps(report,indent=2),encoding="utf8")
    return 2 if any(r["status"]!="ok" for r in rows) else 0
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--backend",choices=["temporal","auto","lama","sttn","propainter","diffueraser","clear"],default="auto");p.add_argument("--quick",action="store_true");p.add_argument("--output",required=True);p.add_argument("--model-repo");p.add_argument("--model-python");p.add_argument("--model-manifest");p.add_argument("--clear-base");p.add_argument("--research-only",action="store_true");p.add_argument("--fp16",action="store_true")
    raise SystemExit(run_bench(p.parse_args()))
