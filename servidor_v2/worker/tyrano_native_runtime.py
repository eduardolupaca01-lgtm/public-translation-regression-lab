"""Read-only native Tyrano controller. No replacement browser, no copied game.
Native NW/Electron page connects via a temporary loopback DevTools session.
Only verified Tyrano page evaluation; no CDP access to other processes.
"""
from __future__ import annotations
import argparse, base64, collections, hashlib, io, json, os, queue, re, secrets, socket, stat, struct, subprocess, sys, tempfile, threading, time, urllib.request, urllib.parse, zipfile
from pathlib import Path, PurePosixPath
import psutil
from websockets.sync.client import connect as ws_connect
from websockets.exceptions import WebSocketException
from IATraductora import NeuralOPUS, Service, TranslationMemory, write_startup_code, native_quality_reason, CACHE_SCHEMA
from tyrano_runtime import TAG,LABEL,VISIBLE_TOKEN,VISIBLE_INLINE,GRAPHIC_TAG,GRAPHIC_FIELD,language,safe_v2_name
from tyrano_ui_images import UIImageWorker, selected_assets, group_key, HybridOCR

SCHEMA="ia-tyrano-native-v8"
LAUNCHER="TYRANO IA.exe"
ROOT=Path(getattr(sys,"_MEIPASS",Path(__file__).parent))
CREATE_NO_WINDOW=0x08000000 if sys.platform=="win32" else 0

def ordinary(p):
    s=p.lstat()
    return not p.is_symlink() and not (getattr(s,"st_file_attributes",0)&0x400) and stat.S_ISREG(s.st_mode)
def local_path(root,rel):
    parts=PurePosixPath(rel).parts
    if not parts or "\\" in rel or ":" in rel or rel.startswith("/") or any(x in (".","..") for x in parts):raise ValueError("RUTA_INVALIDA")
    p=root
    for part in parts:
        p=p/part;s=p.lstat()
        if p.is_symlink() or getattr(s,"st_file_attributes",0)&0x400:raise ValueError("RUTA_INVALIDA")
    if not p.resolve().is_relative_to(root):raise ValueError("RUTA_INVALIDA")
    return p

class Archive:
    """Minimal bounded reader: original resources are never written."""
    def __init__(self,origin,relative,profile):
        self.origin=origin;self.path=origin if relative=="." else local_path(origin,relative)
        self.profile=profile;self.index={};self.z=None;self.file=None;self.base=0
        if profile in ("nw-exe","nw-package"):
            self.z=zipfile.ZipFile(self.path)
            for info in self.z.infolist():
                if not info.is_dir() and safe_v2_name(info.filename) and info.filename not in self.index:
                    self.index[info.filename]=info.file_size
        elif profile=="electron-asar":
            self.file=self.path.open("rb")
            size=self.path.stat().st_size
            a,b,c,d=struct.unpack("<IIII",self.file.read(16))
            self.base=8+b
            if a!=4 or b>32*1024*1024 or d+8>b or b!=c+4 or self.base>size:raise ValueError("ASAR_HEADER")
            raw=json.loads(self.file.read(d).decode("utf8"))
            def walk(nodes,prefix="",depth=0):
                if depth>64 or len(self.index)>100000:raise ValueError("ASAR_LIMIT")
                for name,node in nodes.items():
                    n=prefix+name
                    if "/" in name or not safe_v2_name(n) or node.get("link") or node.get("unpacked"):continue
                    if "files" in node:walk(node["files"],n+"/",depth+1);continue
                    off=int(node["offset"]);length=int(node["size"])
                    if off<0 or length<0 or self.base+off+length>size:raise ValueError("ASAR_OFFSET")
                    self.index[n]=(off,length)
            walk(raw["files"])
        elif profile=="native-loose":
            for sub in ("data","tyrano"):
                root=self.path/sub
                for p in root.rglob("*"):
                    if p.is_file() and ordinary(p) and p.resolve().is_relative_to(self.path):
                        n=p.relative_to(self.path).as_posix()
                        if safe_v2_name(n):self.index[n]=p.stat().st_size
        else:raise ValueError("PROFILE")
    def names(self):return set(self.index)
    def read(self,n,limit):
        if n not in self.index:raise ValueError("RESOURCE")
        info=self.index[n];length=info[1] if isinstance(info,tuple) else info
        if length>limit:raise ValueError("RESOURCE_LIMIT")
        if self.z:
            with self.z.open(n) as inp:raw=inp.read(limit+1)
        elif self.file:
            # A single inventory worker owns this reader.
            self.file.seek(self.base+info[0]);raw=self.file.read(length)
        else:raw=local_path(self.path,n).read_bytes()
        if len(raw)!=length:raise ValueError("RESOURCE_CHANGED")
        return raw
    def close(self):
        if self.z:self.z.close()
        if self.file:self.file.close()

VOICE_MACROS=frozenset(("a_wse","at_wse"))
VOICE_NAME_EMB=re.compile(r"^\[emb\s+exp=(?:sf\.name|\"sf\.name\"|'sf\.name')\]\s*",re.I)
VOICE_PAIR=re.compile(r"^([^「」『』\r\n]{0,48})([「『])([^「」『』\r\n]+)([」』])$")
def voice_profile(archive):
    # The validated voiced-message export defines BOTH these audio-wait
    # macros and their native wait/clear tags. Other Tyrano engines retain V7.
    if archive.profile!="electron-asar":return False
    try:source=archive.read("data/scenario/macro.ks",128*1024).decode("utf-8-sig")
    except (ValueError,OSError,UnicodeError):return False
    for name in VOICE_MACROS:
        pattern=r"\[macro\s+name\s*=\s*[\"']?"+name+r"[\"']?(?=\s|\])[^\]]*\](.*?)\[endmacro\]"
        m=re.search(pattern,source,re.I|re.S)
        if not m:return False
        tags={tag.lower() for tag in re.findall(r"\[([A-Za-z_][\w-]*)\b",m.group(1))}
        if not {"if","wse","s_wait","cm","else","p","endif"}<=tags:return False
    return True

def voice_parts(text):
    """Return immutable opening/speaker, speech body, closing, and its language.
    Never send a speaker name, voice filename, macro or native quotes to OPUS.
    """
    if not isinstance(text,str):return None
    m=VOICE_PAIR.fullmatch(text)
    if not m:return None
    speaker,opening,speech,closing=m.groups()
    if (opening,closing) not in (("「","」"),("『","』")):return None
    if speaker.strip() and not re.fullmatch(r"[\w .’'_-]{1,48}",speaker,flags=re.UNICODE):return None
    body=speech.strip();l=language(body)
    if not l:return None
    left=len(speech)-len(speech.lstrip());right=len(speech.rstrip())
    return speaker+opening+speech[:left],body,speech[right:]+closing,l

def voice_join(parts,translated):
    if not translated:return None
    opening,body,closing,l=parts
    if native_quality_reason(l,body,translated) or any(c in translated for c in "<>[]{}\\\x00"):return None
    return opening+translated+closing

def cache_key(lang,text):return hashlib.sha256((lang+"\0"+text).encode()).hexdigest()

# Scan scenario files directly from the original archive. No extraction of
# dialogue scripts; only strings needed for the in-memory preparation queue.
def catalog(archive,stop,voice=False,meta=None):
    choices={};dialogues={};voiced={};graphics=set();total=0
    paths=sorted(n for n in archive.index if n.startswith("data/scenario/") and n.lower().endswith(".ks"))
    paths.sort(key=lambda n:(not n.lower().endswith("/first.ks"),n.lower()))
    if voice:
        # Warm the actual opening scenes before galleries/config text.
        paths.sort(key=lambda n:(not n.lower().endswith("/first.ks"),not n.lower().startswith("data/scenario/scene/"),n.lower()))
    for name in paths[:4000]:
        if stop.is_set() or total>=128*1024*1024:break
        try:raw=archive.read(name,4*1024*1024);total+=len(raw);source=raw.decode("utf-8-sig")
        except (ValueError,OSError,UnicodeError):continue
        script=False;comment=False;macro=False
        for line in source.splitlines():
            if stop.is_set():break
            line=line.strip()
            if not line:continue
            if line.startswith("/*"):comment=True
            if comment:
                if "*/" in line:comment=False
                continue
            if re.match(r"(?i)^\[iscript\b|^@iscript\b",line):script=True;continue
            if re.match(r"(?i)^\[endscript\b|^@endscript\b",line):script=False;continue
            if re.match(r"(?i)^\[macro\b|^@macro\b",line):macro=True;continue
            if re.match(r"(?i)^\[endmacro\b|^@endmacro\b",line):macro=False;continue
            if script or line.startswith((";","*","#")):continue
            for gt in GRAPHIC_TAG.finditer(line):
                for m in GRAPHIC_FIELD.finditer(gt.group(0)):
                    val=next(v for v in m.groups() if v is not None)
                    n=val if val.startswith("data/image/") else "data/image/"+val
                    if n in archive.index and len(graphics)<12000:graphics.add(n)
            for tag in TAG.finditer(line):
                for m in LABEL.finditer(tag.group(1)):
                    val=next(v for v in m.groups() if v is not None);lang=language(val)
                    if lang and len(choices)<40000:choices[lang,val]=None
            if re.match(r"(?i)^@(?:glink|button|ptext|text)\b",line):
                for m in LABEL.finditer(line):
                    val=next(v for v in m.groups() if v is not None);lang=language(val)
                    if lang and len(choices)<40000:choices[lang,val]=None
            if macro or line.startswith("@"):continue
            if voice and ("「" in line or "『" in line):
                # sf.name is evaluated only by Tyrano itself. Its value is
                # a separate text tag; prepare the quoted literal alone.
                literal=VOICE_NAME_EMB.sub("",line,count=1)
                tags_v=list(VISIBLE_TOKEN.finditer(literal))
                if all(m.group(1).lower() in VISIBLE_INLINE|VOICE_MACROS for m in tags_v):
                    pos=0;segments=[]
                    for m in tags_v:segments.append(literal[pos:m.start()]);pos=m.end()
                    segments.append(literal[pos:])
                    for part in segments:
                        part=part.strip();l=language(part)
                        if l and voice_parts(part) and len(voiced)<40000:voiced[l,part]=None
            tags=list(VISIBLE_TOKEN.finditer(line))
            if any(m.group(1).lower() not in VISIBLE_INLINE for m in tags):continue
            last=0;parts=[]
            for m in tags:parts.append(line[last:m.start()]);last=m.end()
            parts.append(line[last:])
            for part in parts:
                part=part.strip();lang=language(part)
                if lang and len(dialogues)<40000:dialogues[lang,part]=None
    if meta is not None:meta["voice_catalog"]=len(voiced)
    return list(dict.fromkeys(list(voiced)+list(choices)+list(dialogues)))[:40000],graphics,len(choices)

class Translator(Service):
    def __init__(self,private):
        self.game=private;self.engine=private
        self.neural=NeuralOPUS(private,pilot_threads=2)
        self.token=secrets.token_hex(32);self.translations=0;self.failures=0;self.quality_rejected=0
        self.cache=collections.OrderedDict();self.lock=threading.Lock();self.inference_lock=threading.RLock()
        # Keep this engine's database under its own owned folder.
        self.memory=TranslationMemory(private)
        self.voice_enabled=False
    def cached(self,lang,text):
        hit=self.memory.get(cache_key(lang,text),lang,text)
        if hit:return hit
        parts=voice_parts(text) if self.voice_enabled else None
        if not parts:return None
        _,body,_,core_lang=parts
        return voice_join(parts,self.memory.get(cache_key(core_lang,body),core_lang,body))
    def translate_batch(self,lang,texts):
        if not self.voice_enabled:return super().translate_batch(lang,texts)
        results=[None]*len(texts);plain=[];groups={}
        for i,text in enumerate(texts):
            parts=voice_parts(text)
            if not parts:plain.append((i,text));continue
            hit=self.cached(lang,text)
            if hit:results[i]={"translated":hit};continue
            groups.setdefault(parts[3],[]).append((i,text,parts))
        if plain:
            for (i,_),out in zip(plain,super().translate_batch(lang,[t for _,t in plain])):results[i]=out
        for core_lang,items in groups.items():
            outputs=super().translate_batch(core_lang,[parts[1] for _,_,parts in items])
            for (i,text,parts),out in zip(items,outputs):
                completed=voice_join(parts,out.get("translated"))
                if completed:
                    # Keep the validated body in the normal SQLite memory.
                    # Commit the full line only if its unchanged native
                    # wrapper also satisfies the existing shared QA gate.
                    if not native_quality_reason(lang,text,completed):
                        self.memory.put(cache_key(lang,text),lang,text,completed)
                    results[i]={"translated":completed}
                else:results[i]=out if not out.get("translated") else {"error":"IA_TYRANO_VOICE_FORMAT","permanent":True}
        return [out if out is not None else {} for out in results]

class NativeQueue:
    def __init__(self,translate,stop):
        self.translator=translate;self.stop=stop
        self.live=collections.deque();self.warm=collections.deque()
        self.pending=set();self.urgent=set();self.inflight=set()
        self.results=collections.OrderedDict();self.attempts={};self.lock=threading.Lock()
        self.wakeup=threading.Event()
    def preload(self):
        # Previously learned strings must be available immediately, not
        # behind 25k previously inventoried lines or a fresh OPUS batch.
        memory=getattr(self.translator,"memory",None)
        if memory is None:return
        with memory.lock:
            cached=memory.db.execute("SELECT key_sha256,source,original,translated FROM translations WHERE schema_version=? LIMIT 40000",(CACHE_SCHEMA,)).fetchall()
        for digest,l,s,t in cached:
            if self.stop.is_set():break
            if language(s)==l and digest==hashlib.sha256((l+"\0"+s).encode()).hexdigest() and not native_quality_reason(l,s,t):
                with self.lock:self.results[l,s]=t;self.pending.discard((l,s));self.urgent.discard((l,s))
    def add(self,keys,live=False):
        # A live cache hit bypasses model inference and warm work entirely.
        if live:
            m=getattr(self.translator,"memory",None)
            if m is not None:
                for l,s in keys:
                    k=(l,s)
                    with self.lock:
                        if k in self.results:continue
                    t=self.translator.cached(l,s) if hasattr(self.translator,"cached") else m.get(cache_key(l,s),l,s)
                    if t:
                        with self.lock:self.results[k]=t;self.pending.discard(k);self.urgent.discard(k)
        with self.lock:
            for l,s in keys:
                if language(s)!=l:continue
                k=(l,s)
                if k in self.results or k in self.inflight:continue
                if k not in self.pending:
                    self.pending.add(k)
                    if not live:self.warm.append(k)
                if live and k not in self.urgent:
                    self.urgent.add(k);self.live.append(k)
        self.wakeup.set()
    def _take(self,items):
        while items:
            k=items.popleft()
            if k not in self.pending or k in self.inflight or k in self.results:continue
            self.pending.discard(k);self.urgent.discard(k);self.inflight.add(k)
            return k
        return None
    def run(self):
        while not self.stop.is_set():
            with self.lock:
                first=self._take(self.live);is_live=first is not None
                if first is None:first=self._take(self.warm)
                batch=[] if first is None else [first]
                # A requested line never waits inside a large warm batch.
                if first is not None and not is_live:
                    while self.warm and len(batch)<2 and not self.live:
                        if self.warm[0][0]!=first[0]:break
                        k=self._take(self.warm)
                        if k is None:break
                        if k[0]!=first[0]:
                            self.inflight.discard(k);self.pending.add(k);self.warm.appendleft(k);break
                        batch.append(k)
            if not batch:self.wakeup.wait(.15);self.wakeup.clear();continue
            try:outputs=self.translator.translate_batch(batch[0][0],[s for l,s in batch])
            except (ValueError,RuntimeError,OSError):outputs=[{}]*len(batch)
            if len(outputs)!=len(batch):outputs=[{}]*len(batch)
            with self.lock:
                for k,out in zip(batch,outputs):
                    self.inflight.discard(k)
                    t=out.get("translated")
                    if t:
                        self.results[k]=t
                    elif out.get("permanent"):
                        self.results[k]=None
                    else:
                        # Do not permanently poison memo on a transient
                        # error, nor retry without bound.
                        n=self.attempts.get(k,0)+1;self.attempts[k]=n
                        if n<2:
                            self.pending.add(k);self.urgent.add(k);self.live.append(k)
                        else:self.results[k]=None
    def snapshot(self,keys):
        with self.lock:return [[l,s,self.results[l,s]] for l,s in keys if (l,s) in self.results]

def prepare_graphics(archive,private,refs,translator,stop,state):
    # Only tiny UI candidates, not the game. Temporary bytes are removed
    # when completed, and only edited UI results are retained.
    candidates=selected_assets(archive.names(),refs)
    cache=private/"ui-cache";cache.mkdir(exist_ok=True)
    if cache.is_symlink() or not cache.resolve().is_relative_to(private):return
    stamp=archive.path.stat();fingerprint=str(stamp.st_size)+":"+str(stamp.st_mtime_ns)
    index=cache/"index.json"
    try:
        m=json.loads(index.read_text("utf8"))
        if m.get("fingerprint")==fingerprint and m.get("version")==7:
            for n,filename in m.get("assets",{}).items():
                if n not in candidates or not re.fullmatch(r"[a-f0-9]{64}\.(?:png|webp)",filename):continue
                p=cache/filename
                if p.is_file() and not p.is_symlink() and p.stat().st_size<=6*1024*1024 and hashlib.sha256(p.read_bytes()).hexdigest()==p.stem:
                    state["images"][n]=p
    except (OSError,ValueError,TypeError,AttributeError):pass
    # A complete state group was originally published atomically. Cache
    # hits don't need another OCR pass.
    candidates=[n for n in candidates if n not in state["images"]]
    with tempfile.TemporaryDirectory(prefix="ia-tyrano-ui-") as temp:
        root=Path(temp).resolve();assets=set();total=0
        (root/"IA Traductora/.local/Rpg").mkdir(parents=True)
        for n in candidates:
            if stop.is_set():return
            try:
                raw=archive.read(n,6*1024*1024)
                if total+len(raw)>96*1024*1024:break
                f=root.joinpath(*n.split("/"));f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw);assets.add(n);total+=len(raw)
            except (ValueError,OSError):continue
        worker=UIImageWorker(root,assets,refs,translator,ocr=HybridOCR())
        # Its temporary image tree is isolated; only the output is persistent.
        # UIImageWorker's path check requires cache below its temporary root,
        # so use a per-session cache then copy only individually verified outputs.
        state["worker"]=worker
        worker.start()
        state["ui_count"]=len(candidates)+len(state["images"])
        def publish():
            snapshot=worker.snapshot()
            state["ui_processed"]=snapshot["processed"];state["ui_skipped"]=snapshot["skipped"];state["ui_error"]=snapshot["errors"];state["ui_ocr"]=worker.ocr.backend
            for n in snapshot["assets"]:
                if stop.is_set() or n in state["images"]:continue
                f=worker.file(n)
                if not f:continue
                raw=f.read_bytes()
                if len(raw)>6*1024*1024:continue
                p=cache/(hashlib.sha256(raw).hexdigest()+Path(n).suffix.lower())
                if not p.exists():p.write_bytes(raw)
                state["images"][n]=p
            state["ui_ready"]=len(state["images"])
            if not stop.is_set():
                tmp=index.with_suffix(".tmp")
                tmp.write_text(json.dumps({"version":7,"fingerprint":fingerprint,"assets":{n:p.name for n,p in state["images"].items()}}),"utf8")
                os.replace(tmp,index)
        while not stop.is_set():
            publish()
            if worker.done.wait(.25):break
        publish()
        worker.close()

def write_status(private,**data):
    try:
        q=private/"status.tmp";q.write_text(json.dumps(data,ensure_ascii=False),"utf8");os.replace(q,private/"status.json")
    except OSError:pass

def free_port():
    with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]

def owned_listener(port,pid):
    """Only attach to a loopback listener owned by the launched process tree."""
    try:
        root=psutil.Process(pid);procs=[root]+root.children(recursive=True)
        for p in procs:
            try:
                for c in p.net_connections(kind="tcp"):
                    if c.status==psutil.CONN_LISTEN and c.laddr.port==port and c.laddr.ip=="127.0.0.1":return True
            except (psutil.NoSuchProcess,psutil.AccessDenied):continue
    except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    return False

def native_target(url,profile):
    try:
        p=urllib.parse.urlsplit(url)
        path=urllib.parse.unquote(p.path).replace("\\","/").lower()
        if p.scheme=="app" and profile.startswith("nw"):return path.endswith("/index.html")
        if p.scheme=="file":return path.endswith("/index.html") and (profile.startswith("nw") or "/resources/app" in path or profile=="native-loose")
    except ValueError:pass
    return False

class CDP:
    def __init__(self,port,pid,profile):
        self.port=port;self.pid=pid;self.profile=profile;self.ws=None;self.seq=0
    def attach(self):
        if not owned_listener(self.port,self.pid):return False
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for suffix in ("/json/list","/json"):
            try:
                with opener.open("http://127.0.0.1:"+str(self.port)+suffix,timeout=.7) as r:
                    targets=json.loads(r.read(512*1024))
                for t in targets:
                    if t.get("type") not in ("page","app","webview") or not native_target(t.get("url",""),self.profile):continue
                    ws=urllib.parse.urlsplit(t.get("webSocketDebuggerUrl",""))
                    if ws.scheme!="ws" or ws.hostname not in ("localhost","127.0.0.1") or ws.port!=self.port or not ws.path.startswith("/devtools/"):continue
                    # Assert numeric loopback, omit Origin for modern Chromium.
                    self.ws=ws_connect("ws://127.0.0.1:"+str(self.port)+ws.path,open_timeout=1.5,close_timeout=.2,proxy=None,compression=None,max_size=8*1024*1024)
                    return True
            except (OSError,ValueError,TimeoutError,WebSocketException):continue
        return False
    def evaluate(self,expression):
        self.seq+=1;seq=self.seq
        self.ws.send(json.dumps({"id":seq,"method":"Runtime.evaluate","params":{"expression":expression,"returnByValue":True}}))
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            reply=json.loads(self.ws.recv(timeout=1.8))
            if reply.get("id")!=seq:continue
            if "error" in reply:return None
            return reply.get("result",{}).get("result",{}).get("value")
        return None
    def close(self):
        if self.ws:
            try:self.ws.close()
            except Exception:pass
            self.ws=None

def quote(v):return json.dumps(v,ensure_ascii=True,separators=(",",":"))
def launch_native(exe,private,receipt,engine=None):
    # Start the actual game immediately. No loading window; model preparation
    # runs after CreateProcess, in the helper's own invisible process.
    port=free_port()
    flags=["--remote-debugging-address=127.0.0.1","--remote-debugging-port="+str(port)]
    game=subprocess.Popen([str(exe),*flags],cwd=str(exe.parent))
    stop=threading.Event();state={"images":{},"ui_ready":0,"ui_count":0,"catalog":0,"choices":0}
    translator=None;archive=None;prep_thread=None;translation_thread=None
    cdp=CDP(port,game.pid,receipt["profile"])
    script=(ROOT/"tyrano_native_adapter.js").read_text("utf8")
    pending=set();sent=set();images_sent=set();installed=False;configured=None
    write_status(private,version="V8",state="ORIGINAL_STARTED",pid=game.pid,profile=receipt["profile"])
    try:
        # Separate preparation thread; native game remains responsive even
        # if the model, catalog or OCR fails.
        holder={}
        def prepare():
            try:
                tr=Translator(private);holder["translator"]=tr
                a=None
                try:
                    a=Archive(exe.parent,receipt["archive"],receipt["profile"]);holder["archive"]=a
                    tr.voice_enabled=voice_profile(a)
                except (ValueError,OSError,UnicodeError) as exc:state["prepare_error"]=type(exc).__name__
                state["voice_profile"]=tr.voice_enabled
                nq=NativeQueue(tr,stop);holder["queue"]=nq
                t=threading.Thread(target=nq.run,daemon=True);holder["thread"]=t;t.start()
                nq.preload()
                if a is not None:
                    rows,refs,choices=catalog(a,stop,voice=tr.voice_enabled,meta=state);state["catalog"]=len(rows);state["choices"]=choices
                    nq.add(rows)
                    prepare_graphics(a,private,refs,tr,stop,state)
            except Exception as exc:state["prepare_error"]=type(exc).__name__
        prep_thread=threading.Thread(target=prepare,daemon=True);prep_thread.start()
        deadline=time.monotonic()+35;last_status=0
        last_info={}
        while game.poll() is None and not stop.is_set():
            if cdp.ws is None:
                if time.monotonic()<deadline and cdp.attach():
                    installed=False;configured=None;pending.clear();sent.clear();images_sent.clear()
                else:
                    if time.monotonic()>=deadline:
                        write_status(private,version="V8",state="NATIVO_SIN_CONEXION",profile=receipt["profile"],pid=game.pid,
                                     note="El juego original sigue funcionando; no se sustituyó su entorno.")
                        # Don't close or restart the real game.
                        while game.poll() is None:time.sleep(.5)
                        break
                    time.sleep(.25);continue
            try:
                active=cdp.evaluate("typeof window.__iaNativeTyrano==='object'")
                if not active:
                    cdp.evaluate(script);installed=False;configured=None;sent.clear();images_sent.clear();pending.clear()
                mode=state.get("voice_profile")
                if mode is not None and configured!=mode:
                    cdp.evaluate("window.__iaNativeTyrano.configure("+quote(bool(mode))+")");configured=mode
                report=cdp.evaluate("window.__iaNativeTyrano ? window.__iaNativeTyrano.drain() : null")
                if isinstance(report,dict):
                    installed=True
                    for item in report.get("requests",[])[:40]:
                        if isinstance(item,list) and len(item)==2 and language(item[1])==item[0]:pending.add(tuple(item))
                    nq=holder.get("queue")
                    if nq:
                        nq.add(tuple(pending),live=True)
                        ready=nq.snapshot(pending)
                        # Also push prepared cache to native tags before first appearance.
                        with nq.lock:
                            warm=[[l,s,t] for (l,s),t in nq.results.items() if (l,s) not in sent and (l,s) not in pending][:160]
                        for l,s,t in ready+warm:
                            sent.add((l,s));pending.discard((l,s))
                        if ready or warm:cdp.evaluate("window.__iaNativeTyrano.receive("+quote(ready+warm)+")")
                    image_map={}
                    for n,p in list(state["images"].items()):
                        if n in images_sent:continue
                        raw=p.read_bytes()
                        if len(raw)<=2*1024*1024:
                            mime="image/webp" if p.suffix.lower()==".webp" else "image/png"
                            image_map[n]="data:"+mime+";base64,"+base64.b64encode(raw).decode()
                        images_sent.add(n)
                        if len(image_map)>=4:break
                    if image_map:cdp.evaluate("window.__iaNativeTyrano.images("+quote(image_map)+")")
                    if time.monotonic()-last_status>1:
                        info={"version":"V8","state":"NATIVO_CONECTADO","profile":receipt["profile"],"pid":game.pid,
                              "catalog":state["catalog"],"choices":state["choices"],"ready":len(sent),"ui":len(images_sent),"live":len(pending),"ui_processed":state.get("ui_processed",0),"ui_skipped":state.get("ui_skipped",0),"ui_error":state.get("ui_error",0),"ui_ocr":state.get("ui_ocr","preparando"),"prepare_error":state.get("prepare_error",""),
                              "voice_profile":state.get("voice_profile",False),"voice_catalog":state.get("voice_catalog",0),"voice_applied":report.get("voice_applied",0),"voice_refreshed":report.get("voice_refreshed",0),"ui_candidates":state["ui_count"],"hooks":report.get("hooks",0),"applied":report.get("applied",0),"refreshed":report.get("refreshed",0)}
                        cdp.evaluate("window.__iaNativeTyrano.status("+quote(info)+")");write_status(private,**info);last_info=info;last_status=time.monotonic()
                time.sleep(.15)
            except (OSError,ValueError,TimeoutError,WebSocketException):
                cdp.close();deadline=time.monotonic()+8
        last_info.update(version="V8",state="CERRADO",profile=receipt["profile"],connected=installed)
        write_status(private,**last_info)
    finally:
        stop.set();cdp.close()
        if prep_thread:prep_thread.join(timeout=3)
        t=holder.get("thread")
        if t:t.join(timeout=3)
        a=holder.get("archive")
        if a and (prep_thread is None or not prep_thread.is_alive()):a.close()
        tr=holder.get("translator")
        if tr and (t is None or not t.is_alive()) and (prep_thread is None or not prep_thread.is_alive()):tr.close()

def lock_session(root):
    # Exclusive Windows handle means an installer can detect a live session;
    # the OS releases the handle on crash.
    path=root/"session.lock"
    if sys.platform=="win32":
        import ctypes
        from ctypes import wintypes
        CreateFile=ctypes.windll.kernel32.CreateFileW;CreateFile.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];CreateFile.restype=wintypes.HANDLE
        h=CreateFile(str(path),0xC0000000,0,None,4,0x80,None)
        if h in (None,ctypes.c_void_p(-1).value):return None
        return lambda:ctypes.windll.kernel32.CloseHandle(h)
    return lambda:None

def main():
    if "--check-ocr" in sys.argv:
        from PIL import Image, ImageDraw
        from tyrano_ui_images import font_at, normalized, paint
        parser=argparse.ArgumentParser();parser.add_argument("--check-ocr",action="store_true");parser.add_argument("--diagnostic-file",type=Path);args=parser.parse_args()
        ocr=HybridOCR()
        try:
            img=Image.new("RGBA",(300,75),(30,40,60,255))
            ImageDraw.Draw(img).text((108,20),"SAVE",font=font_at(30),fill=(255,255,255,255))
            found=ocr._rapid(img)
            if not found or normalized(found[0])!="SAVE":raise RuntimeError("TYRANO_ONNX_OCR")
            result=paint(img,found[1],"GUARDAR")
            if result is None or result.size!=img.size:raise RuntimeError("TYRANO_UI_PAINT")
            write_startup_code(args.diagnostic_file,"IA_TYRANO_OCR_LOCAL_LISTO")
        finally:ocr.close()
        return
    if "--check-voice" in sys.argv:
        parser=argparse.ArgumentParser();parser.add_argument("--check-voice",action="store_true");parser.add_argument("--diagnostic-file",type=Path);args=parser.parse_args()
        tr=Translator(Path(sys.executable).resolve().parent);tr.voice_enabled=True
        try:
            sample=["「The garden is beautiful today.」","Alex「We are going home now.」","「The bus is arriving.」"]
            outputs=tr.translate_batch("en",sample)
            for original,out in zip(sample,outputs):
                t=out.get("translated");parts=voice_parts(original)
                if not t or t==original or not t.startswith(parts[0]) or not t.endswith(parts[2]) or tr.cached("en",original)!=t:raise RuntimeError("IA_TYRANO_VOICE_INFERENCE")
            write_startup_code(args.diagnostic_file,"IA_TYRANO_VOICE_NATIVE_LISTO")
        finally:tr.close()
        return
    if "--check-models" in sys.argv:
        parser=argparse.ArgumentParser();parser.add_argument("--check-models",action="store_true");parser.add_argument("--diagnostic-file",type=Path);args=parser.parse_args()
        neural=NeuralOPUS(Path(sys.executable).resolve().parent);neural.check_all();neural.check_inference();write_startup_code(args.diagnostic_file,"IA_MODELOS_REALES_CT2_LISTOS");return
    origin=Path(sys.executable).resolve().parent
    private=local_path(origin,"IA Traductora/TYRANO-NATIVE")
    receipt=json.loads(local_path(private,"receipt.json").read_text("utf8"))
    if receipt.get("schema")!=SCHEMA or Path(receipt.get("source","")).name!=receipt.get("source") or receipt.get("source","").lower()==LAUNCHER.lower():raise ValueError("RECIBO_INVALIDO")
    exe=local_path(origin,receipt["source"])
    if not ordinary(exe) or exe.suffix.lower()!=".exe":raise ValueError("EXE_INVALIDO")
    # No loading screen and no potentially expensive model verification
    # before starting the verified original executable.
    unlock=lock_session(private)
    if unlock is None:return
    try:launch_native(exe,private,receipt)
    finally:
        unlock()
        try:(private/"session.lock").unlink()
        except OSError:pass
if __name__=="__main__":
    main()
