"""Fix 5: explicit CPU/DirectML modes, lazy real ONNX sessions, fail-safe CPU fallback."""
from __future__ import annotations
import collections,gc,json,os,tempfile,time
from pathlib import Path
import numpy as np
from prepare import OCR
from natural import FastOCR
from neural import Lama,weights
CPU="CPUExecutionProvider"
DML="DmlExecutionProvider"

def requested_providers(mode,available):
    if mode in ("hybrid","gpu") and DML in available:return [DML,CPU]
    return [CPU]

def session_options(ort,dml=False):
    s=ort.SessionOptions()
    s.intra_op_num_threads=max(1,min(3,(os.cpu_count() or 2)//2));s.inter_op_num_threads=1
    s.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
    if dml:s.enable_mem_pattern=False
    return s

class FolderLama(Lama):
    def __init__(self,folder,mode="cpu",profile=True):
        super().__init__(folder)
        self.mode=mode;self.profile=profile;self.nodes={};self.fallback=None
        self.profile_dir=None;self.inference_seconds=0.;self.used_providers=set()
    def _open(self,force_cpu=False):
        import onnxruntime as ort
        available=ort.get_available_providers()
        providers=requested_providers("cpu" if force_cpu else self.mode,available)
        if self.mode!="cpu" and not force_cpu and DML not in providers:
            self.fallback="DirectML no disponible"
        opts=session_options(ort,DML in providers)
        self.profile_dir=None
        if DML in providers and self.profile:
            self.profile_dir=tempfile.TemporaryDirectory(prefix="r3-dml-profile-")
            opts.enable_profiling=True
            opts.profile_file_prefix=str(Path(self.profile_dir.name)/"first")
        chosen=[(DML,{"device_id":0}),CPU] if DML in providers else [CPU]
        try:
            self.session=ort.InferenceSession(str(weights(self.folder)),sess_options=opts,providers=chosen)
            # Fail at run() instead of allowing a silent whole-session retry.
            self.session.disable_fallback()
            if {x.name for x in self.session.get_inputs()}!={"image","mask"}:raise ValueError("Entradas LaMa invalidas")
            self.provider=self.session.get_providers()[0]
        except Exception:
            self._drop()
            raise
        if DML in providers and self.provider!=DML:
            self.fallback="DirectML no se pudo activar"
        print("LaMa proveedor efectivo de sesion:",self.provider,flush=True)
        if self.fallback:print("LaMa respaldo CPU:",self.fallback,flush=True)
    def _finish_profile(self):
        if self.profile_dir is None:return
        try:
            p=Path(self.session.end_profiling())
            events=json.loads(p.read_text("utf8"))
            count=collections.Counter(e.get("args",{}).get("provider") for e in events if e.get("cat")=="Node" and e.get("args",{}).get("provider"))
            self.nodes=dict(count)
            print("LaMa nodos registrados en primer bloque:",json.dumps(self.nodes),flush=True)
            if not count.get(DML):print("AVISO: no se comprobo ejecucion de nodos DirectML en este bloque.",flush=True)
        except Exception as e:print("Perfil DirectML no disponible:",str(e)[:200],flush=True)
        finally:
            self.profile_dir.cleanup();self.profile_dir=None
    def _drop(self):
        if self.profile_dir is not None:
            if self.session is not None:self._finish_profile()
            else:self.profile_dir.cleanup();self.profile_dir=None
        self.session=None;gc.collect()
    def init(self):
        if self.session is not None:return
        try:self._open()
        except Exception as e:
            if self.mode=="cpu":raise
            self.fallback=str(e)[:240]
            self._open(force_cpu=True)
    def fill(self,im,mask):
        if not np.any(mask):return im.copy()
        self.init()
        start=time.perf_counter()
        try:
            try:
                out=super().fill(im,mask)
            except Exception as e:
                if self.provider!=DML:raise
                self.fallback="Inferencia DirectML fallo: "+str(e)[:180]
                self._drop();self._open(force_cpu=True)
                out=super().fill(im,mask)
            self.used_providers.add(self.provider)
            self._finish_profile()
            return out
        finally:self.inference_seconds+=time.perf_counter()-start
    def report(self):
        return {"lama_session_provider":self.provider,"lama_providers_used":sorted(self.used_providers),
                "lama_profile_nodes":self.nodes,"lama_fallback":self.fallback,
                "lama_inference_seconds":round(self.inference_seconds,3)}

def _rapid_session_patch():
    # RapidOCR 3.10.0 constructs SessionOptions internally without the DML
    # constraints. Patch only this isolated process, only DML-configured sessions.
    import onnxruntime as ort
    from rapidocr.inference_engine.onnxruntime.main import OrtInferSession
    from rapidocr.inference_engine.onnxruntime.provider_config import ProviderConfig
    old=OrtInferSession._init_sess_opts
    if getattr(old,"_r3_dml",False):return
    def configured(cfg):
        opts=old(cfg)
        if cfg.get("use_dml",False):
            opts.enable_mem_pattern=False
            opts.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        return opts
    configured._r3_dml=True
    OrtInferSession._init_sess_opts=staticmethod(configured)
    original=ProviderConfig.dml_ep_cfg
    def plain_dml(self):
        return dict(original(self))
    ProviderConfig.dml_ep_cfg=plain_dml

class FolderOCR(FastOCR):
    """Use the same normalization/cache as R3 with Japanese PP-OCRv4."""
    def __init__(self,lang,mode="cpu",style="white"):
        self.lang=lang;self.mode=mode;self.style=style;self.cache=collections.OrderedDict()
        self.providers={};self.fallback=None;self._build(mode=="gpu")
    def _build(self,gpu):
        import onnxruntime as ort
        from rapidocr import RapidOCR,LangRec,LangDet,OCRVersion,ModelType,EngineType
        self.dml=bool(gpu and DML in ort.get_available_providers())
        if gpu and not self.dml:self.fallback="DirectML OCR no disponible"
        if self.dml:_rapid_session_patch()
        params={"Det.engine_type":EngineType.ONNXRUNTIME,"Rec.engine_type":EngineType.ONNXRUNTIME,
                "Det.lang_type":LangDet.MULTI if self.lang=="ja" else LangDet.CH,
                "Det.ocr_version":OCRVersion.PPOCRV4,"Det.model_type":ModelType.MOBILE,
                "Rec.lang_type":LangRec.JAPAN if self.lang=="ja" else LangRec.EN,
                "Rec.ocr_version":OCRVersion.PPOCRV4,"Rec.model_type":ModelType.MOBILE,
                "EngineConfig.onnxruntime.intra_op_num_threads":max(1,min(3,(os.cpu_count() or 2)//2)),
                "EngineConfig.onnxruntime.inter_op_num_threads":1,
                "EngineConfig.onnxruntime.use_dml":self.dml}
        if self.dml:params["EngineConfig.onnxruntime.dml_ep_cfg"]={"device_id":0}
        self.ocr=OCR.__new__(OCR)
        self.ocr.backend="rapid";self.ocr.lang=self.lang;self.ocr.white=True
        self.ocr.engine=RapidOCR(params=params)
        print("OCR idioma:",self.lang,"; DirectML solicitado:",self.dml,flush=True)
    def _inspect(self):
        for attr in ("text_det","text_rec"):
            obj=getattr(self.ocr.engine,attr,None)
            sess=getattr(getattr(obj,"session",None),"session",None)
            if sess is not None:
                p=sess.get_providers()[0]
                if self.providers.get(attr)!=p:
                    self.providers[attr]=p;print("OCR",attr,"proveedor de sesion:",p,flush=True)
    def _recognize(self,frame):
        if self.style=="white":return super().__call__(frame)
        # Real RGB input, not a white-only threshold. Preserve exact frame
        # identity, and use the white profile only when recognition is weak.
        import hashlib,re
        key=(frame.shape,hashlib.blake2b(frame.tobytes(),digest_size=16).digest())
        if key in self.cache:
            self.cache.move_to_end(key);return self.cache[key]
        self.ocr.white=False
        try:
            a=self.ocr(frame)
            has_lang=lambda v: bool(v and (self.lang!="ja" or re.search(r"[\u3040-\u30ff\u3400-\u9fff]",v.text)))
            if has_lang(a) and a.score>=.86:hit=a
            else:
                self.ocr.white=True;b=self.ocr(frame)
                hit=max((v for v in (a,b) if v is not None),key=lambda v:(has_lang(v),v.score),default=None)
        finally:self.ocr.white=True
        self.cache[key]=hit
        if len(self.cache)>64:self.cache.popitem(last=False)
        return hit
    def __call__(self,frame):
        try:result=self._recognize(frame)
        except Exception as e:
            if not self.dml:raise
            self.fallback=str(e)[:180]
            print("OCR DirectML fallo; continuando con CPU:",self.fallback,flush=True)
            self.ocr=None;gc.collect();self._build(False)
            result=self._recognize(frame)
        self._inspect()
        return result
    def report(self):
        return {"ocr_session_providers":dict(self.providers),"ocr_fallback":self.fallback}

def device_report():
    import onnxruntime as ort
    return {"onnxruntime_version":ort.__version__,"available_providers":ort.get_available_providers()}
