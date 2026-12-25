"""Local OPUS work queue and conservative control-preserving replacements."""
from collections import deque, Counter
from pathlib import Path
from hashlib import sha256
from threading import Thread, RLock, Event
import json, re, subprocess, os, time, queue, tempfile

CONTROL = re.compile(r"(#[A-Za-z_][A-Za-z_0-9]*\([^\r\n)]*\)|\r\n|\r|\n|\t|\\[A-Za-z]+(?:\[[^\]\r\n]*\])?|\\.|%[0-9]*\$?[+#0\- ]*(?:[0-9]+)?(?:\.[0-9]+)?[hlLzjt]*[diuoxXfFeEgGaAcspn%]|\{[^{}\r\n]{1,80}\}|<[^<>\r\n]{1,100}>)")
DICTIONARY={
"NEW GAME":"NUEVA PARTIDA","New Game":"Nueva partida","Load Game":"Cargar partida","LOAD GAME":"CARGAR PARTIDA","Save Game":"Guardar partida","Options":"Opciones","OPTIONS":"OPCIONES","Settings":"Configuración","Start":"Iniciar","Continue":"Continuar","Quit":"Salir","Exit":"Salir","Back":"Atrás","Return":"Volver","Cancel":"Cancelar","Confirm":"Confirmar","Yes":"Sí","No":"No","YES":"SÍ","NO":"NO","OK":"Aceptar","Help":"Ayuda","Menu":"Menú","Save":"Guardar","Load":"Cargar","Battle":"Batalla","Attack":"Atacar","Skill":"Habilidad","Skills":"Habilidades","Item":"Objeto","Items":"Objetos","Equipment":"Equipamiento","Status":"Estado","Shop":"Tienda","Tutorial":"Tutorial","Quest":"Misión","Language":"Idioma","English":"Inglés","Japanese":"Japonés","Volume":"Volumen","Music":"Música","Sound":"Sonido","Voice":"Voz","Text Speed":"Velocidad del texto","Fullscreen":"Pantalla completa","Windowed":"Ventana","Default":"Predeterminado","Next":"Siguiente","Previous":"Anterior","On":"Activado","Off":"Desactivado","BGM":"BGM","HP":"HP","MP":"MP","SP":"SP","Level":"Nivel","Difficulty":"Dificultad","Easy":"Fácil","Normal":"Normal","Hard":"Difícil","Victory":"Victoria","Defeat":"Derrota","Turn":"Turno","Move":"Mover","Wait":"Esperar","End Turn":"Terminar turno","Description":"Descripción","Gallery":"Galería","Log":"Registro","Skip":"Saltar"}

def key(text):return sha256(text.encode("utf-8")).hexdigest()
def visible(s):
    return len(s)<=3500 and any(c.isalpha() for c in s) and not s.startswith(("/Game/","/Script/","/Engine/")) and not re.fullmatch(r"(?:[\w]+[/\\]){1,}.*",s) and not re.fullmatch(r"[A-Fa-f0-9]{24,}",s) and not re.fullmatch(r"[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+",s)
def fragments(text):
    for idx,part in enumerate(CONTROL.split(text)):
        if idx%2==0:
            stem=part.strip()
            if stem and visible(stem):yield stem
def replace(text,lookup):
    parts=CONTROL.split(text)
    for i,part in enumerate(parts):
        if i%2:continue
        s=part.strip()
        if s and (t:=lookup(s)) is not None:
            start=len(part)-len(part.lstrip());end=len(part.rstrip())
            parts[i]=part[:start]+t+part[end:]
    return "".join(parts)
def good(src,dst):
    return isinstance(dst,str) and bool(dst.strip()) and len(dst)<=max(100,len(src)*7) and "\ufffd" not in dst and "\x00" not in dst and not any(ord(c)<32 for c in dst) and CONTROL.findall(src)==CONTROL.findall(dst) and any(c.isalpha() for c in dst)
def atomic(path,data):
    fd,name=tempfile.mkstemp(prefix=".ia-unreal-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.remove(name)

class Work:
    def __init__(self,side,worker):
        self.side=Path(side);self.worker=Path(worker);self.lock=RLock();self.stop=Event()
        self.high=deque();self.normal=deque();self.tasks={};self.mem={};self.rejected={};self.origins={};self.inflight=set();self.state="starting";self.new=0;self.cache=0;self.proc=None
        self.path=self.side/"memoria-v1.jsonl"
        if self.path.exists():
            if self.path.stat().st_size>128*1024*1024:raise ValueError("MEMORY_LIMIT")
            for line in self.path.read_bytes().splitlines():
                try:r=json.loads(line);self.mem[r["key"]]=r["target"]
                except (ValueError,KeyError,TypeError):continue
        self.cache=len(self.mem)
    def add(self,text,origin,high=False,urgent=False):
        with self.lock:
            for source in (reversed(list(fragments(text))) if urgent else fragments(text)):
                k=key(source)
                if k not in self.tasks:
                    self.tasks[k]=source;self.origins[k]=origin
                    if source in DICTIONARY:self.mem[k]=DICTIONARY[source]
                    elif not good(source,self.mem.get(k,"")):self.mem.pop(k,None);(self.high.appendleft(k) if urgent else (self.high if high else self.normal).append(k))
                elif (high or urgent) and k not in self.mem and k not in self.rejected and k not in self.inflight:(self.high.appendleft(k) if urgent else self.high.append(k))
    def lookup(self,s):
        with self.lock:
            t=self.mem.get(key(s))
            return t if good(s,t) else None
    def translated(self,s):return replace(s,self.lookup)
    def complete(self,s):
        with self.lock:
            if any(self.lookup(f) is None for f in fragments(s)):return s
            return replace(s,self.lookup)
    def count(self):
        with self.lock:return {"indexed":len(self.tasks),"ready":sum(k in self.mem for k in self.tasks),"pending":sum(k not in self.mem and k not in self.rejected for k in self.tasks),"rejected":len(self.rejected),"new":self.new,"cached":self.cache,"opus":self.state}
    def details(self):
        with self.lock:return [{"resource":self.origins[k],"source_sha256":k,"reason":self.rejected.get(k,"PENDING_OPUS")} for k in self.tasks if k not in self.mem]
    def _take(self):
        with self.lock:
            batch=[]
            while len(batch)<6 and (self.high or self.normal):
                k=(self.high if self.high else self.normal).popleft()
                if k not in self.mem and k not in self.rejected and k not in self.inflight:
                    batch.append(k);self.inflight.add(k)
            return batch
    def start(self):
        self.thread=Thread(target=self.run,daemon=True);self.thread.start()
    def close(self):
        self.stop.set()
        if self.proc and self.proc.poll() is None:self.proc.terminate()
        if hasattr(self,"thread"):self.thread.join(5)
        if self.proc and self.proc.poll() is None:self.proc.kill()
    def run(self):
        try:
            cache=self.side/"opus-cache";cache.mkdir(exist_ok=True)
            flag=0x08000000 if os.name=="nt" else 0
            self.proc=subprocess.Popen([str(self.worker),"--siglus-batch","--siglus-cache-root",str(cache)],cwd=self.worker.parent,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=flag)
            outputs=queue.Queue()
            def read():
                while True:
                    line=self.proc.stdout.readline(2*1024*1024)
                    if not line:outputs.put(None);return
                    outputs.put(line)
            Thread(target=read,daemon=True).start()
            with self.path.open("ab") as journal:
                while not self.stop.is_set():
                    batch=self._take()
                    if not batch:
                        self.stop.wait(.15);continue
                    task=[{"id":i,"text":self.tasks[k]} for i,k in enumerate(batch)]
                    self.proc.stdin.write(json.dumps({"items":task},ensure_ascii=False).encode()+b"\n");self.proc.stdin.flush()
                    until=time.monotonic()+120
                    line=None
                    while not self.stop.is_set() and time.monotonic()<until:
                        try:line=outputs.get(timeout=.3);break
                        except queue.Empty:pass
                    if self.stop.is_set():break
                    if not line:raise RuntimeError("OPUS_RESPONSE_TIMEOUT_OR_EXIT")
                    result=json.loads(line)["results"];by={r["id"]:r for r in result}
                    if len(result)!=len(batch) or set(by)!=set(range(len(batch))):raise RuntimeError("OPUS_PROTOCOL")
                    self.state="ready"
                    with self.lock:
                        for i,k in enumerate(batch):
                            r=by[i];target=r.get("translated","");src=self.tasks[k]
                            if not r.get("error") and good(src,target):
                                self.mem[k]=target;self.new+=1
                                journal.write(json.dumps({"key":k,"target":target},ensure_ascii=False).encode()+b"\n")
                            else:
                                reason="OPUS_WORKER_REJECTED" if r.get("error") else ("OPUS_EMPTY_TARGET" if not target else "OPUS_TARGET_INVALID_OR_CONTROL_MISMATCH")
                                self.rejected[k]=reason
                            self.inflight.discard(k)
                        journal.flush();os.fsync(journal.fileno())
        except Exception as e:
            self.state="worker-error:"+type(e).__name__
        finally:
            if self.proc and self.proc.poll() is None:self.proc.terminate()
