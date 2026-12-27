"""Tyrano V5: translate only recognized, static UI image resources.
No screen capture, no DOM text overlay, no edits to source game files.
"""
from __future__ import annotations
import io, json, math, os, queue, re, subprocess, sys, tempfile, threading, time, hashlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
from tyrano_runtime import tyrano_path

UI_VERSION="tyrano-ui-v7-1"
UI_DIR=re.compile(r"^(?:data/image/(?:button|buttons|title|menu|config|system)/|tyrano/images/system/|data/others/plugin/[^/]+/image/(?:button|buttons|title|menu|config|system)/)",re.I)
UI_WORD=re.compile(r"(?:^|[/_ .-])(?:button\w*|btn\w*|option\w*|choice\w*|menu\w*|start|continue|back|next|give|talk|save|load|config|skip|auto|gallery|confirm|cancel|return|shop|inventory|title)(?:[/_ .-]|$)",re.I)
EXCLUDE=re.compile(r"(?:^|[/_ .-])(?:bg|background|portrait|chara|character|scene|room|door|sprite|animation|anim|cg|effect|texture|loadingbar)(?:[/_ .-]|$)",re.I)
STATIC={".png",".jpg",".jpeg",".bmp",".webp",".gif"}
# Exact OCR labels, not guessed from filenames. Preserve English engine icons
# and abbreviations if changing them would be misleading.
LABELS={"SAVE":"GUARDAR","LOAD":"CARGAR","QUICK SAVE":"G. RÁP.","QUICK LOAD":"C. RÁP.",
 "Q.SAVE":"G. RÁP.","Q.LOAD":"C. RÁP.","CLOSE":"CERRAR","TITLE":"TÍTULO","CONFIG":"AJUSTES",
 "OPTIONS":"OPCIONES","SETTINGS":"AJUSTES","MENU":"MENÚ","SKIP":"SALTAR",
 "AUTO":"AUTO","LOG":"HIST.","BACKLOG":"HISTORIAL","HISTORY":"HISTORIAL","BACK":"VOLVER",
 "NEXT":"SIGUIENTE","START":"INICIAR","NEW GAME":"NUEVA PARTIDA","CONTINUE":"CONTINUAR",
 "EXIT":"SALIR","QUIT":"SALIR","YES":"SÍ","NO":"NO","OK":"OK","CANCEL":"CANCELAR",
 "GALLERY":"GALERÍA","REPLAY":"REPETIR","GIVE":"DAR","TALK":"HABLAR","SHOP":"TIENDA",
 "INVENTORY":"INVENTARIO","RETURN":"VOLVER","MAYBE NEXT TIME":"QUIZÁ DESPUÉS",
 "SOUND":"SONIDO","VOICE":"VOZ","MUSIC":"MÚSICA","TEXT SPEED":"VEL. TEXTO",
 "FULL SCREEN":"PANTALLA COMPLETA","WINDOW":"VENTANA","ON":"SÍ","OFF":"NO","HELP":"AYUDA"}

def selected_assets(assets, refs):
    # Explicit references are collected from graphical button attributes only.
    # Arbitrary game artwork and large decorative files are never queued.
    pool={n for n in (assets or ()) if Path(n).suffix.lower() in STATIC and not EXCLUDE.search(n)}
    initial={n for n in pool if UI_DIR.search(n) or (n in refs and UI_WORD.search(n))}
    groups={group_key(n) for n in initial}
    ordered=sorted((n for n in pool if group_key(n) in groups),
                  key=lambda n:(not bool(UI_DIR.search(n)),group_key(n),n.lower()))
    # Do not split a normal/hover state group at the resource cap.
    if len(ordered)>1200:
        boundary=group_key(ordered[1199])
        ordered=[n for n in ordered[:1200] if group_key(n)!=boundary]
    return ordered

def group_key(path):
    p=Path(path);name=p.stem.lower()
    name=re.sub(r"[_-](?:normal|shine|hover|pressed|press|active|focus|disabled|n|f|on|off)$","",name)
    if UI_DIR.search(path):name=re.sub(r"2$","",name)
    return (str(p.parent).lower(),name,p.suffix.lower())

def safe_image(file):
    if file.stat().st_size>6*1024*1024:return None
    with Image.open(file) as raw:
        w,h=raw.size
        if not (35<=w<=1200 and 12<=h<=260 and w/h>=1.45) or getattr(raw,"n_frames",1)!=1:return None
        return raw.convert("RGBA")

def normalized(label):return re.sub(r"\s+"," ",label.strip().upper())

class OCR:
    def __init__(self):self.proc=None;self.lines=queue.Queue()
    def open(self):
        if sys.platform!="win32":raise OSError("OCR Windows required")
        self.lines=queue.Queue()
        script=Path(getattr(sys,"_MEIPASS",Path(__file__).parent))/"tyrano_ui_ocr.ps1"
        power=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
        self.proc=subprocess.Popen([str(power),"-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(script),"-Server","-Language","en-US"],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            text=True,encoding="utf-8",errors="replace",creationflags=0x08000000)
        p=self.proc
        def reader():
            try:
                for line in p.stdout:self.lines.put(line)
            finally:self.lines.put("")
        threading.Thread(target=reader,daemon=True).start()
    def close(self):
        p=self.proc;self.proc=None
        if p:
            try:p.terminate();p.wait(timeout=1)
            except Exception:
                try:p.kill();p.wait(timeout=1)
                except Exception:pass
            for stream in (p.stdin,p.stdout):
                try:stream.close()
                except Exception:pass
    def recognize(self,img,folder):
        cold=self.proc is None
        if cold:self.open()
        scale=max(1,min(4,math.ceil(96/img.height)))
        target=folder/"ui-ocr.png"
        flat=Image.new("RGBA",img.size,(0,0,0,255));flat.alpha_composite(img)
        alpha=img.getchannel("A")
        # Transparent type-only sprites share a high-contrast alpha mask
        # across normal/hover color states.
        if alpha.histogram()[0]>img.width*img.height*.45 and alpha.histogram()[255]<img.width*img.height*.50:
            flat=alpha.convert("RGB")
        flat.convert("RGB").resize((img.width*scale,img.height*scale),Image.Resampling.LANCZOS).save(target)
        try:
            self.proc.stdin.write(json.dumps({"image":str(target)})+"\n");self.proc.stdin.flush()
            line=self.lines.get(timeout=12 if cold else 4);data=json.loads(line)
            lines=data.get("lines",[])
            if len(lines)!=1:return None
            r=lines[0]
            box=tuple(int(v) for v in (r["x"]/scale,r["y"]/scale,math.ceil((r["x"]+r["w"])/scale),math.ceil((r["y"]+r["h"])/scale)))
            return r["text"],box
        except (OSError,ValueError,KeyError,queue.Empty):
            self.close();raise OSError("OCR unavailable")

class HybridOCR:
    """Offline English OCR, independent of installed Windows language packs.
    ONNX weights are bundled with this worker; never fetch models at runtime.
    The verified WinRT reader remains a fallback for unusual compact labels.
    """
    def __init__(self):
        self.engine=None;self.disabled=False;self.win=OCR();self.win_disabled=False;self.backend="preparando"
    def close(self):self.win.close();self.engine=None
    def _rapid(self,img):
        from rapidocr_onnxruntime import RapidOCR
        import numpy as np
        if self.engine is None:
            self.engine=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1)
        scale=max(1,min(4,math.ceil(96/img.height)))
        alpha=img.getchannel("A");flat=Image.new("RGBA",img.size,(0,0,0,255));flat.alpha_composite(img)
        if alpha.histogram()[0]>img.width*img.height*.45 and alpha.histogram()[255]<img.width*img.height*.50:flat=alpha.convert("RGB")
        pad=12
        flat=ImageOps.expand(flat.convert("RGB").resize((img.width*scale,img.height*scale),Image.Resampling.LANCZOS),border=pad,fill="black")
        pixels=np.asarray(flat)[:,:,::-1].copy()
        rows,_=self.engine(pixels,use_cls=False)
        if not rows:return None
        groups=[]
        for poly,label,confidence in rows:
            if confidence<.78 or not label.strip():return None
            xs=[q[0] for q in poly];ys=[q[1] for q in poly]
            groups.append((min(xs),min(ys),max(xs),max(ys),label))
        groups.sort()
        cy=[(r[1]+r[3])/2 for r in groups];height=max(r[3]-r[1] for r in groups)
        if max(cy)-min(cy)>height*.45:return None
        x0=max(1,math.floor((min(r[0] for r in groups)-pad)/scale))
        y0=max(1,math.floor((min(r[1] for r in groups)-pad)/scale))
        x1=min(img.width-1,math.ceil((max(r[2] for r in groups)-pad)/scale))
        y1=min(img.height-1,math.ceil((max(r[3] for r in groups)-pad)/scale))
        return " ".join(r[4] for r in groups),(x0,y0,x1,y1)
    def recognize(self,img,folder):
        if not self.disabled:
            try:
                self.backend="ONNX local"
                result=self._rapid(img)
                if result:return result
            except Exception:
                self.disabled=True;self.engine=None;self.backend="ONNX no disponible"
        if not self.win_disabled:
            try:
                self.backend="WinRT" if self.disabled else "ONNX + WinRT"
                return self.win.recognize(img,folder)
            except OSError:self.win_disabled=True
        if self.disabled and self.win_disabled:
            self.backend="OCR no disponible";raise OSError("OCR_UNAVAILABLE")
        self.backend="ONNX local";return None

def font_at(size):
    fonts=Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts"
    for f in (fonts/"arialbd.ttf",fonts/"segoeuib.ttf","DejaVuSans-Bold.ttf"):
        try:return ImageFont.truetype(str(f),size)
        except OSError:pass
    raise OSError("no verified scalable font")

def paint(img,box,translation):
    """Replace exactly the glyph region on simple smooth/transparent UI art.
    Reject texture, edges, ambiguous location or unreadably small output."""
    w,h=img.size;x0,y0,x1,y1=box
    if not (1<=x0<x1<=w-1 and 1<=y0<y1<=h-1 and x1-x0>=7 and y1-y0>=6):return None
    ph=y1-y0
    # Keep a small horizontal margin near the detected label. For centered
    # text allow most of a compact button's interior but never the border.
    pad=max(1,min(3,ph//5))
    l=max(1,x0-pad);r=min(w-1,x1+pad);t=max(1,y0-pad);b=min(h-1,y1+pad)
    cx=(x0+x1)/2;cy=(y0+y1)/2
    if abs(cx-w/2)<w*.20:
        l=max(2,min(l,int(w*.09)));r=min(w-2,max(r,int(w*.91)))
    pixels=img.load()
    # Check a ring outside the replacement region. No text can be
    # reconstructed on noisy / patterned art without damaging the image.
    def delta(a,c):return max(abs(a[3]-c[3]),*(abs(a[i]*a[3]-c[i]*c[3])/255 for i in range(3)))
    top=[pixels[x,t-1] for x in range(l,r)]
    bottom=[pixels[x,b] for x in range(l,r)]
    if any(delta(u,v)>42 for row in (top,bottom) for u,v in zip(row,row[1:])):return None
    if any(delta(top[i],bottom[i])>100 for i in range(len(top))):return None
    result=img.copy();out=result.load()
    # Use vertical interpolation, not an opaque textbox. Pixels outside
    # the region are byte-identical in the RGBA representation.
    colors=[];residual=[]
    for y in range(t,b):
        f=(y-t+1)/(b-t+1)
        for x in range(l,r):
            bg=tuple(round(a*(1-f)+z*f) for a,z in zip(top[x-l],bottom[x-l]))
            orig=pixels[x,y]
            # Enlarging the label must not erase an icon, border, or
            # separate lettering beside it. Abort if the extra region
            # differs substantially from its inferred native background.
            if (x<x0-pad or x>=x1+pad) and delta(orig,bg)>48:return None
            out[x,y]=bg
            if x0<=x<x1 and y0<=y<y1 and orig[3]>=100 and delta(orig,bg)>=65:
                colors.append(orig);residual.append(delta(orig,bg))
    if len(colors)<max(5,(x1-x0)*(y1-y0)*.045):return None
    if len(colors)>(x1-x0)*(y1-y0)*.88:return None
    # Choose a representative high-contrast original glyph color.
    high=sorted(zip(residual,colors),key=lambda q:q[0],reverse=True)[:max(1,len(colors)//3)]
    fg=tuple(sorted(c[i] for _,c in high)[len(high)//2] for i in range(4))
    if fg[3]<150:return None
    draw=ImageDraw.Draw(result)
    for sz in range(min(120,round(ph*1.40)),max(6,round(ph*.64))-1,-1):
        font=font_at(sz);bb=draw.textbbox((0,0),translation,font=font)
        tw,th=bb[2]-bb[0],bb[3]-bb[1]
        if tw<=r-l-2 and th<=b-t:
            at=(round(cx-tw/2-bb[0]),round(cy-th/2-bb[1]))
            if at[0]+bb[0]<l or at[0]+bb[2]>r or at[1]+bb[1]<t or at[1]+bb[3]>b:continue
            draw.text(at,translation,font=font,fill=fg)
            return result
    return None

class UIImageWorker:
    def __init__(self,root,assets,refs,service,*,ocr=None):
        self.root=root;self.assets=assets;self.refs=refs;self.service=service
        self.candidates=selected_assets(assets,refs);self.ready={};self.lock=threading.Lock()
        self.done=threading.Event();self.stop=threading.Event();self.ocr=ocr or OCR()
        self.processed=0;self.skipped=0;self.error=0
        self.cache=root/"IA Traductora"/".local"/"Rpg"/"tyrano-ui-v5"
        self.thread=None
        self.first=not (self.cache/"initial-v5").is_file()
    def snapshot(self):
        with self.lock:return {"candidates":len(self.candidates),"processed":self.processed,
            "ready":len(self.ready),"skipped":self.skipped,"errors":self.error,"assets":dict(self.ready)}
    def start(self):
        if not self.candidates:self.done.set();return
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def close(self):
        self.stop.set();self.ocr.close()
        if self.thread:self.thread.join(timeout=2)
    def run(self):
        try:
            self.cache.mkdir(exist_ok=True)
            if self.cache.is_symlink() or not self.cache.resolve().is_relative_to(self.root):return
            groups={}
            for n in self.candidates:groups.setdefault(group_key(n),[]).append(n)
            with tempfile.TemporaryDirectory(prefix="ia-tyrano-ui-") as tmp:
                for names in groups.values():
                    if self.stop.is_set():break
                    try:self.group(names,Path(tmp))
                    except OSError:
                        self.error+=1
                        if getattr(self.ocr,"backend","")=="OCR no disponible":
                            self.processed+=len(names);break
                    except (ValueError,RuntimeError):self.error+=1
                    self.processed+=len(names)
        finally:
            self.ocr.close()
            try:
                if self.cache.is_dir() and not self.cache.is_symlink() and self.cache.resolve().is_relative_to(self.root):
                    with (self.cache/"initial-v5").open("xb") as f:f.write(b"V5")
            except OSError:pass
            self.done.set()
    def group(self,names,tmp):
        pending={};labels=set()
        for n in names:
            if self.stop.is_set():return
            file=tyrano_path(self.root,n,self.assets)
            img=safe_image(file)
            if img is None:self.skipped+=len(names);return
            digest=hashlib.sha256(UI_VERSION.encode()+b"\0"+n.encode()+b"\0"+file.read_bytes()).hexdigest()
            # Cache verified replacement generated by this version; only
            # return the original MIME format and original dimensions.
            target=self.cache/(digest+file.suffix.lower())
            meta=self.cache/(digest+".json")
            if target.is_file() and meta.is_file() and not target.is_symlink() and not meta.is_symlink():
                try:
                    m=json.loads(meta.read_text("utf8"))
                    cached=safe_image(target)
                    if cached and cached.size==img.size and hashlib.sha256(target.read_bytes()).hexdigest()==m["sha"]:
                        labels.add(m["source"]);pending[n]=(digest,target);continue
                except (OSError,ValueError,KeyError):pass
            detected=self.ocr.recognize(img,tmp)
            if not detected:self.skipped+=len(names);return
            raw,box=detected;label=normalized(raw)
            if not (2<=len(label)<=85 and re.fullmatch(r"[A-Z0-9][A-Z0-9 ,.?!'’&:/-]*",label)):
                self.skipped+=len(names);return
            translated=LABELS.get(label)
            # Unknown text only on an explicitly referenced, compact choice
            # button; never treat an arbitrary image as a dialogue.
            if translated is None and n in self.refs and UI_WORD.search(n) and len(label.split())>=2:
                try:translated=self.service.translate("en",raw.strip())
                except (ValueError,RuntimeError):translated=None
            if not translated or normalized(translated)==label:self.skipped+=len(names);return
            rendered=paint(img,box,translated.upper() if raw.isupper() else translated.capitalize())
            if rendered is None:self.skipped+=len(names);return
            fmt={".png":"PNG",".jpg":"JPEG",".jpeg":"JPEG",".bmp":"BMP",".webp":"WEBP",".gif":"GIF"}[file.suffix.lower()]
            # Avoid lossy re-encoding / palette changes; preserve exact
            # outside pixels. Restrict publication to PNG and lossless WebP.
            if fmt not in ("PNG","WEBP"):self.skipped+=len(names);return
            buf=io.BytesIO();rendered.save(buf,format=fmt,**({"lossless":True} if fmt=="WEBP" else {}))
            data=buf.getvalue()
            for destination,contents in ((target,data),(meta,json.dumps({"source":label,"sha":hashlib.sha256(data).hexdigest()}).encode("utf8"))):
                with tempfile.NamedTemporaryFile(dir=self.cache,prefix=".tyrano-",delete=False) as f:
                    tmpfile=Path(f.name);f.write(contents)
                try:os.replace(tmpfile,destination)
                finally:
                    if tmpfile.exists():tmpfile.unlink()
            labels.add(label);pending[n]=(digest,target)
        # Never publish half an interaction state group, nor incompatible
        # labels across normal/focus variants.
        if len(labels)!=1 or len(pending)!=len(names):self.skipped+=len(names);return
        with self.lock:
            for n,(digest,_) in pending.items():self.ready[n]=digest
    def file(self,relative):
        with self.lock:digest=self.ready.get(relative)
        if digest:
            p=self.cache/(digest+Path(relative).suffix.lower())
            if p.is_file() and not p.is_symlink():return p
        return None
