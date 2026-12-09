"""Independent OCR line tracks with sampled position and glyph templates."""
from __future__ import annotations
import base64,hashlib,math,subprocess
import cv2,numpy as np
from prepare import normalize,LETTERS,metadata
from device_backend import FolderOCR
from fresh_render import color_core

def overlap(a,b):
    x=max(0,min(a[2],b[2])-max(a[0],b[0]));y=max(0,min(a[3],b[3])-max(a[1],b[1]))
    return x*y/max(1e-9,min((a[2]-a[0])*(a[3]-a[1]),(b[2]-b[0])*(b[3]-b[1])))

class LineOCR(FolderOCR):
    def _recognize(self,frame):
        key=(frame.shape,hashlib.blake2b(frame.tobytes(),digest_size=16).digest())
        if key in self.cache:return self.cache[key]
        def rows(im):
            result=self.ocr.engine(im,use_det=True,use_cls=False,use_rec=True)
            out=[]
            if result.txts is None:return out
            h,w=frame.shape[:2]
            for box,txt,score in zip(result.boxes,result.txts,result.scores):
                txt=normalize(txt);b=np.asarray(box)
                x0=max(0,int(b[:,0].min()));y0=max(0,int(b[:,1].min()))
                x1=min(w,int(math.ceil(b[:,0].max())));y1=min(h,int(math.ceil(b[:,1].max())))
                if not LETTERS.search(txt) or len(txt)>500 or x1-x0<5 or y1-y0<8:continue
                out.append({"text":txt,"score":float(score),"box":[x0,y0,x1,y1]})
            return out
        out=rows(frame)
        if not out or min(v["score"] for v in out)<.80:
            low=frame.min(axis=2);high=frame.max(axis=2)
            white=((low>=205)&((high-low)<40)).astype(np.uint8)*255
            for b in rows(cv2.cvtColor(255-white,cv2.COLOR_GRAY2BGR)):
                hits=[i for i,a in enumerate(out) if overlap(a["box"],b["box"])>.55]
                if not hits:out.append(b)
                elif len(hits)==1 and b["score"]>out[hits[0]]["score"]+.08:out[hits[0]]=b
        self.cache[key]=out
        if len(self.cache)>64:self.cache.popitem(last=False)
        return out

def anchor(frame,row,t):
    h,w=frame.shape[:2];a,b,c,d=row["box"]
    pad=max(3,round(h*.004))
    x0,y0,x1,y1=max(0,a-pad),max(0,b-pad),min(w,c+pad),min(h,d+pad)
    roi=frame[y0:y1,x0:x1]
    m=color_core(roi,(0,0,x1-x0,y1-y0))
    ok,encoded=cv2.imencode(".png",m*255)
    if not ok:raise ValueError("Mascara de ancla")
    return {"t":round(t,6),"rect":[x0/w,y0/h,x1/w,y1/h],
            "mask":base64.b64encode(encoded.tobytes()).decode("ascii"),"score":row["score"]}

def close_position(a,b):
    aw,ah=a[2]-a[0],a[3]-a[1];bw,bh=b[2]-b[0],b[3]-b[1]
    if not .65<=bw/max(aw,1e-6)<=1.55 or not .65<=bh/max(ah,1e-6)<=1.55:return False
    dx=abs((a[0]+a[2]-b[0]-b[2])/2);dy=abs((a[1]+a[3]-b[1]-b[3])/2)
    return dx<=.13 and dy<=.10

class Tracks:
    def __init__(self,fps):self.fps=fps;self.items=[];self.uncertain=0
    def add(self,t,frame,rows):
        seen=set()
        for row in sorted(rows,key=lambda r:-r["score"]):
            if row["score"]<.68:self.uncertain+=1;continue
            obs=anchor(frame,row,t)
            candidates=[c for c in self.items if c["id"] not in seen and c["source"]==row["text"]
                and t-c["anchors"][-1]["t"]<=2.05/self.fps and close_position(c["anchors"][-1]["rect"],obs["rect"])]
            if candidates:
                c=min(candidates,key=lambda v:sum(abs(a-b) for a,b in zip(v["anchors"][-1]["rect"],obs["rect"])))
                c["anchors"].append(obs)
            else:
                c={"id":len(self.items)+1,"source":row["text"],"anchors":[obs]};self.items.append(c)
            seen.add(c["id"])
    def finish(self,duration):
        out=[]
        for c in self.items:
            anchors=c["anchors"];best=max(anchors,key=lambda a:a["score"])
            if len(anchors)<2 and best["score"]<.90:self.uncertain+=1;continue
            # The native-frame matcher must confirm all interpolated positions.
            out.append({**c,"start":anchors[0]["t"],"end":min(duration,anchors[-1]["t"]+1/self.fps),
                        "score":best["score"],"rect":best["rect"]})
        return sorted(out,key=lambda c:(c["start"],c["id"]))

def scan_tracks(source,ffmpeg,ffprobe,ocr,seconds=30,fps=4):
    w,h,duration=metadata(source,ffprobe);seconds=min(seconds,duration)
    ow=min(w,1920)//2*2;oh=max(2,int(h*ow/w)//2*2);size=ow*oh*3
    cmd=[ffmpeg,"-nostdin","-v","error","-threads","2","-i",str(source),"-map","0:v:0","-an","-sn","-dn",
         "-t",str(seconds),"-vf",f"setpts=PTS-STARTPTS,fps={fps},scale={ow}:{oh}",
         "-pix_fmt","bgr24","-f","rawvideo","pipe:1"]
    p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    tracks=Tracks(fps);n=0
    try:
        while True:
            b=p.stdout.read(size)
            if not b:break
            if len(b)!=size:raise ValueError("Fotograma incompleto")
            frame=np.frombuffer(b,np.uint8).reshape(oh,ow,3)
            if n/fps<seconds:tracks.add(n/fps,frame,ocr(frame))
            n+=1
            if n%(fps*5)==0:print(f"OCR por lineas: {n/fps:.0f}/{seconds:.0f} segundos",flush=True)
        if p.wait(timeout=60) or not n:raise ValueError("Error decodificando muestra")
    finally:
        p.stdout.close()
        if p.poll() is None:p.kill();p.wait()
    cues=tracks.finish(min(seconds,n/fps))
    return {"width":w,"height":h,"duration":duration,"sample_seconds":seconds,"samples":n,"fps":fps,
            "cues":cues,"uncertain":tracks.uncertain,"profile":"line-tracks-v1"}
