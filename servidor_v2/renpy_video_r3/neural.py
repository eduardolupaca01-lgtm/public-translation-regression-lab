"""Local neural inpainting. LaMa pinned ONNX; optional upstream research runners."""
import hashlib,math,os,subprocess,tempfile,urllib.request,json,re
from pathlib import Path
import cv2,numpy as np
URL="https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx"
SHA="1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6"
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()
def weights(folder):
    folder.mkdir(parents=True,exist_ok=True)
    p=folder/"lama_fp32.onnx"
    if p.is_file() and digest(p)==SHA:return p
    if p.exists():raise ValueError("LaMa: huella incorrecta; elimina manualmente el archivo invalido")
    print("Descargando LaMa ONNX (208 MB), una sola vez...",flush=True)
    fd,name=tempfile.mkstemp(dir=folder,suffix=".part");os.close(fd);tmp=Path(name)
    try:
        with urllib.request.urlopen(URL,timeout=120) as response,tmp.open("wb") as f:
            total=0
            while True:
                b=response.read(1<<20)
                if not b:break
                total+=len(b)
                if total>250*1024**2:raise ValueError("LaMa: descarga demasiado grande")
                f.write(b)
        if digest(tmp)!=SHA:raise ValueError("LaMa: SHA256 incorrecto")
        os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
    return p
class Lama:
    def __init__(self,folder):
        self.folder=folder;self.session=None;self.calls=0;self.provider=None
    def init(self):
        if self.session is not None:return
        import onnxruntime as ort
        opts=ort.SessionOptions();opts.intra_op_num_threads=max(1,min(6,(os.cpu_count() or 2)//2));opts.inter_op_num_threads=1
        providers=[p for p in ("CUDAExecutionProvider","DmlExecutionProvider","CPUExecutionProvider") if p in ort.get_available_providers()]
        if "DmlExecutionProvider" in providers:
            opts.enable_mem_pattern=False;opts.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        try:self.session=ort.InferenceSession(str(weights(self.folder)),sess_options=opts,providers=providers)
        except Exception as e:raise ValueError("LaMa: no se pudo cargar ONNX: "+str(e)[:240]) from e
        if {x.name for x in self.session.get_inputs()}!={"image","mask"}:raise ValueError("LaMa: entradas inesperadas")
        self.provider=self.session.get_providers()[0]
        print("LaMa activo:",self.provider,flush=True)
    def fill(self,im,mask):
        if not np.any(mask):return im.copy()
        self.init();h,w=mask.shape;out=im.copy()
        # Tiles with context; preserve aspect and never modify outside the hole.
        for y in range(0,h,320):
            for x in range(0,w,320):
                y2=min(h,y+320);x2=min(w,x+320)
                if not mask[y:y2,x:x2].any():continue
                a=max(0,min(y-96,h-512));b=max(0,min(x-96,w-512))
                crop=im[a:min(h,a+512),b:min(w,b+512)]
                m=mask[a:min(h,a+512),b:min(w,b+512)]
                ch,cw=m.shape
                rgb=cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)
                rgb=cv2.copyMakeBorder(rgb,0,512-ch,0,512-cw,cv2.BORDER_REFLECT_101)
                mm=cv2.copyMakeBorder(m,0,512-ch,0,512-cw,cv2.BORDER_REFLECT_101)
                inp=rgb.astype(np.float32)/255;inp[mm>0]=0
                try:result=self.session.run(None,{"image":np.ascontiguousarray(inp.transpose(2,0,1)[None]),"mask":np.ascontiguousarray(mm[None,None].astype(np.float32))})[0]
                except Exception as e:raise ValueError("LaMa: inferencia fallo: "+str(e)[:240]) from e
                if result.shape!=(1,3,512,512) or not np.isfinite(result).all():raise ValueError("LaMa: salida invalida")
                filled=np.clip(result[0].transpose(1,2,0),0,255).astype(np.uint8)[:,:,::-1]
                target=out[y:y2,x:x2];part=filled[y-a:y2-a,x-b:x2-b];keep=mask[y:y2,x:x2]>0
                target[keep]=part[keep];self.calls+=1
        return out
class ResearchVideo:
    """Use separately installed, trusted upstream environment. No weights bundled."""
    def __init__(self,kind,repo,python,ffmpeg,fp16=False,manifest=None,clear_base=None):
        self.kind=kind;self.repo=Path(repo).resolve();self.python=Path(python).resolve();self.ffmpeg=ffmpeg;self.fp16=fp16;self.calls=0
        self.script=self.repo/{"sttn":"model/sttn.py","propainter":"inference_propainter.py","diffueraser":"run_diffueraser.py","clear":"inference.py"}[kind]
        if not self.script.is_file() or not self.python.is_file():raise ValueError("Instala primero el repositorio y entorno oficial del modelo")
        config=json.loads(Path(manifest).read_text("utf8"))
        if config.get("backend")!=kind or not isinstance(config.get("files"),dict) or not config["files"]:raise ValueError("Manifiesto del modelo invalido")
        self.verified={}
        for name,expected in config["files"].items():
            path=(self.repo/name).resolve()
            if not path.is_relative_to(self.repo) or not path.is_file() or not re.fullmatch("[a-f0-9]{64}",str(expected)) or digest(path)!=expected:raise ValueError("Huella externa incorrecta: "+name)
            self.verified[name]=expected
        required={"sttn":["model/sttn.py","checkpoints/sttn.pth"],"propainter":["inference_propainter.py","weights/ProPainter.pth","weights/recurrent_flow_completion.pth","weights/raft-things.pth"],"diffueraser":["run_diffueraser.py"],"clear":["inference.py","checkpoints/CLEAR-mask-free-subtitle-removal.pt"]}[kind]
        if not set(required)<=self.verified.keys():raise ValueError("Faltan huellas de archivos requeridos")
        if kind=="diffueraser":
            for name in ("stable-diffusion-v1-5","sd-vae-ft-mse","diffuEraser","propainter"):
                if not (self.repo/"weights"/name).is_dir() or not any(k.startswith("weights/"+name+"/") for k in self.verified):raise ValueError("Falta modelo/huella: "+name)
        if kind=="clear":
            if not clear_base:raise ValueError("CLEAR requiere --clear-base relativo al repositorio")
            self.clear_base=(self.repo/clear_base).resolve()
            if not self.clear_base.is_relative_to(self.repo) or not self.clear_base.is_dir() or not any(k.startswith(Path(clear_base).as_posix().rstrip("/")+"/") for k in self.verified):raise ValueError("Falta modelo base verificado de CLEAR")
        print("Modelo externo:",kind,"; archivos comprobados:",len(self.verified),flush=True)
    def window(self,images,masks):
        h,w=masks[0].shape
        with tempfile.TemporaryDirectory(prefix="ia-r3-model-") as tmp:
            p=Path(tmp);frames=p/"frames";holes=p/"masks";output=p/"out"
            frames.mkdir();holes.mkdir();output.mkdir()
            for i,(im,mask) in enumerate(zip(images,masks)):
                if not cv2.imwrite(str(frames/f"{i:04d}.png"),im) or not cv2.imwrite(str(holes/f"{i:04d}.png"),mask*255):raise ValueError("No se pudo exportar ventana")
            if self.kind=="sttn":
                runner=Path(__file__).with_name("sttn_runner.py").resolve()
                subprocess.run([str(self.python),str(runner),str(self.repo),str(frames),str(holes),str(output)],cwd=self.repo,check=True,timeout=1800)
                result=[cv2.imread(str(output/f"{i:04d}.png")) for i in range(len(images))]
            elif self.kind=="clear":
                subprocess.run([self.ffmpeg,"-nostdin","-v","error","-framerate","24","-i",str(frames/"%04d.png"),"-c:v","libx264","-crf","0","-pix_fmt","yuv420p",str(p/"input.mp4")],check=True,timeout=120)
                cmd=[str(self.python),str(self.script),"--model_base_path",str(self.clear_base),"--lora_checkpoint",str(self.repo/"checkpoints/CLEAR-mask-free-subtitle-removal.pt"),"--input_video",str(p/"input.mp4"),"--output_dir",str(output),"--num_steps","5","--cfg_scale","1","--use_sliding_window"]
                subprocess.run(cmd,cwd=self.repo,check=True,timeout=3600)
                raw=subprocess.check_output([self.ffmpeg,"-nostdin","-v","error","-i",str(output/"input_cleaned.mp4"),"-map","0:v:0","-an","-vf",f"scale={w}:{h}","-fps_mode","passthrough","-pix_fmt","bgr24","-f","rawvideo","pipe:1"],timeout=180)
                if len(raw)!=len(images)*w*h*3:raise ValueError("CLEAR: numero de fotogramas distinto")
                result=list(np.frombuffer(raw,np.uint8).reshape(len(images),h,w,3))
            elif self.kind=="propainter":
                cmd=[str(self.python),str(self.script),"--video",str(frames),"--mask",str(holes),"--output",str(output),"--mask_dilation","0","--neighbor_length","8","--subvideo_length","40","--save_frames"]
                if self.fp16:cmd.append("--fp16")
                subprocess.run(cmd,cwd=self.repo,check=True,timeout=1800)
                result=[cv2.imread(str(output/"frames"/"frames"/f"{i:04d}.png")) for i in range(len(images))]
            else:
                # DiffuEraser accepts MP4 + mask MP4, not a PNG directory.
                # The artificial 24 fps clock is local to inference; native PTS stay unchanged.
                for folder,name in ((frames,"input"),(holes,"mask")):
                    subprocess.run([self.ffmpeg,"-nostdin","-v","error","-framerate","24","-i",str(folder/"%04d.png"),"-c:v","libx264","-crf","0","-pix_fmt","yuv420p",str(p/(name+".mp4"))],check=True,timeout=120)
                cmd=[str(self.python),str(self.script),"--input_video",str(p/"input.mp4"),"--input_mask",str(p/"mask.mp4"),"--video_length",str(math.ceil(len(images)/24)),"--mask_dilation_iter","1","--max_img_size",str(max(w,h)),"--save_path",str(output),"--subvideo_length","40"]
                subprocess.run(cmd,cwd=self.repo,check=True,timeout=3600)
                vid=output/"diffueraser_result.mp4"
                raw=subprocess.check_output([self.ffmpeg,"-nostdin","-v","error","-i",str(vid),"-map","0:v:0","-an","-vf",f"scale={w}:{h}","-fps_mode","passthrough","-pix_fmt","bgr24","-f","rawvideo","pipe:1"],timeout=180)
                if len(raw)!=len(images)*w*h*3:raise ValueError("DiffuEraser: numero de fotogramas distinto")
                result=list(np.frombuffer(raw,np.uint8).reshape(len(images),h,w,3))
            if any(im is None or im.shape!=(h,w,3) for im in result):raise ValueError("Modelo temporal: salida incompleta o geometria distinta")
            self.calls+=1
            return result
    def sequence(self,frames,first,last,mask_for):
        # Bounded windows with temporal context. Only the central frames are retained.
        step=8 if self.kind=="sttn" else 32
        context=3 if self.kind=="sttn" else 8
        for a in range(first,last,step):
            b=min(last,a+step);lo=max(0,a-context);hi=min(len(frames),b+context)
            if hi-lo<2:raise ValueError("Modelo temporal necesita dos fotogramas")
            masks=[mask_for(i) for i in range(lo,hi)]
            outputs=self.window([frames[i] for i in range(lo,hi)],masks)
            for i in range(a,b):yield i,outputs[i-lo]
