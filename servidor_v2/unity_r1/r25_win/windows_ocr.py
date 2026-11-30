"""Bounded, file-based Windows OCR for disposable Unity visual QA.

The R25 player and all R24 text/choice gates remain unchanged. This module
does not translate, normalize, invent, or validate a reading. It only
returns text actually produced by Tesseract from the approved image variants.
"""
import contextlib,os,subprocess,tempfile,time
from collections import Counter,deque
from pathlib import Path

ENV_KEYS={"PATH","SYSTEMROOT","WINDIR","TEMP","TMP","SYSTEMDRIVE","PROGRAMDATA",
          "LOCALAPPDATA","APPDATA","USERPROFILE","COMSPEC","PATHEXT"}
MAX_PIXELS=4_000_000
MAX_TEXT=16384
LANGUAGE="eng+spa"

def reader_environment(source,exe,data):
    env={k.upper():v for k,v in source.items() if k.upper() in ENV_KEYS}
    env["PATH"]=str(exe.parent)+os.pathsep+env.get("PATH","")
    env.update({"TESSDATA_PREFIX":str(data),"OMP_THREAD_LIMIT":"1","OMP_NUM_THREADS":"1",
                "OMP_DYNAMIC":"FALSE","OMP_WAIT_POLICY":"PASSIVE"})
    return env

def reader_paths(exe,data):
    exe=Path(exe);data=Path(data)
    if not exe.is_absolute() or not data.is_absolute():raise ValueError("ocr-path-not-absolute")
    exe=exe.resolve(strict=True);data=data.resolve(strict=True)
    if exe.name.casefold()!="tesseract.exe" or not exe.is_file() or not data.is_dir():
        raise ValueError("ocr-executable-or-data")
    for language in ("eng","spa"):
        p=data/(language+".traineddata")
        if not p.is_file() or not 0<p.stat().st_size<=100*1024*1024:
            raise ValueError("ocr-language-missing:"+language)
    return exe,data

class FileReader:
    def __init__(self,exe,data,root,variants,source_env,timeout=45):
        self.exe,self.data=reader_paths(exe,data)
        self.root=Path(root).resolve(strict=True)
        if not self.root.is_dir() or not callable(variants) or not 1<=timeout<=60:
            raise ValueError("ocr-reader-config")
        self.variants=variants;self.timeout=timeout
        self.env=reader_environment(source_env,self.exe,self.data)
        self.counts=Counter();self.events=deque(maxlen=24);self.max_seconds=0.0
    def record(self,variant,status,elapsed,returncode=None):
        self.counts[status]+=1
        self.max_seconds=max(self.max_seconds,elapsed)
        event={"variant":variant,"status":status,"seconds":round(elapsed,3)}
        if returncode is not None:event["returncode"]=returncode
        self.events.append(event)
    def metrics(self):
        return {"transport":"temporary-png-and-utf8-file","language":LANGUAGE,
                "thread_limit":1,"timeout_per_variant_seconds":self.timeout,
                "attempt_counts":dict(self.counts),"max_seconds":round(self.max_seconds,3),
                "recent_attempts":list(self.events)}
    def __call__(self,image,language):
        if language!=LANGUAGE:raise ValueError("ocr-language")
        images=list(self.variants(image))
        if not 1<=len(images)<=2:raise ValueError("ocr-variant-count")
        results=[]
        with tempfile.TemporaryDirectory(prefix="ocr-",dir=self.root) as tmp:
            base=Path(tmp)
            for i,variant in enumerate(images):
                if variant.width<=0 or variant.height<=0 or variant.width*variant.height>MAX_PIXELS:
                    raise ValueError("ocr-image-bounds")
                source=base/("frame-"+str(i)+".png")
                output=base/("reading-"+str(i))
                variant.save(source,format="PNG")
                text_file=output.with_suffix(".txt")
                args=[str(self.exe),str(source),str(output),"--tessdata-dir",str(self.data),
                      "-l",language,"--oem","1","--psm","6"]
                start=time.monotonic()
                try:
                    # No image pipe, stdout capture pipe, shell, inherited tokens,
                    # or new visible console. The child has a hard timeout.
                    with (base/("diagnostic-"+str(i)+".txt")).open("xb") as stderr:
                        p=subprocess.run(args,env=self.env,stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,stderr=stderr,timeout=self.timeout,check=False,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                except subprocess.TimeoutExpired:
                    self.record(i,"timeout",time.monotonic()-start)
                    continue
                elapsed=time.monotonic()-start
                if p.returncode!=0:
                    self.record(i,"process-error",elapsed,p.returncode)
                    continue
                if not text_file.is_file() or text_file.stat().st_size>MAX_TEXT:
                    self.record(i,"invalid-output",elapsed,p.returncode)
                    continue
                try:
                    result=text_file.read_text(encoding="utf-8-sig")
                except UnicodeError:
                    self.record(i,"invalid-output",elapsed,p.returncode)
                    continue
                self.record(i,"completed",elapsed,p.returncode)
                # Preserve an empty successful reading as such; the native
                # verifier may wait for a changing frame. Never fill in text.
                results.append(result[:4000])
        if not results:
            raise RuntimeError("ocr-all-variants-failed:"+",".join(e["status"] for e in list(self.events)[-len(images):]))
        return results

@contextlib.contextmanager
def scoped_reader(gameplay_module,reader):
    """Reuse the approved R24 verifier, substituting only its QA OCR transport."""
    original=gameplay_module.ocr
    gameplay_module.ocr=reader
    try:
        yield
    finally:
        gameplay_module.ocr=original
