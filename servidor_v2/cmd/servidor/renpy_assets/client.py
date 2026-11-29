# -*- coding: utf-8 -*-
"""Independent native Ren'Py client; Python 2.7 / 3 compatible."""
from __future__ import unicode_literals
try:
    import atexit
except ImportError:
    atexit=None
import collections
import io
import json
import os
import re
import subprocess
import threading
import time
import binascii
import weakref
import hashlib
try:
    import http.client as http_client
except ImportError:
    import httplib as http_client
try:
    text_type=unicode
except NameError:
    text_type=str
SCHEMA="ia-servidor-renpy-v1"
SIDECAR="IA Traductora RenPy"
CLOCK=getattr(time,"monotonic",time.time)
def new_nonce():
    # Legacy RenPy SDKs omit uuid from their bundled standard library.
    # Keep 128 bits from the OS CSPRNG; do not use time or predictable random.
    return binascii.hexlify(os.urandom(16)).decode("ascii")
TECH=re.compile(r"^(?:https?://|[A-Za-z]:[\\/]|(?:[\w.-]+[/\\])+[\w.-]+$)|\.(?:rpyc?|rpa|png|jpe?g|webp|ogg|mp3|wav|ttf|otf|json|py|exe)$",re.I)
LETTERS=re.compile(u"[A-Za-z\u00c0-\u024f\u3040-\u30ff\u3400-\u9fff\uff66-\uff9d]")
def as_text(value):
    if isinstance(value,text_type):return value
    if isinstance(value,bytes):
        try:return value.decode("utf-8")
        except UnicodeError:return None
    return None
def eligible(value):
    return (isinstance(value,text_type) and 0<len(value)<=32768 and bool(LETTERS.search(value))
            and not TECH.search(value.strip()) and not re.match(r"^[A-Z0-9_]+_\w+$",value.strip()))
PREPARED_SCHEMA="ia-renpy-prepared-v1"
PREPARED_LIMIT=32*1024*1024
CONTROL_PERCENT=re.compile(r"%(?:\([A-Za-z_][A-Za-z0-9_]*\))?[-+ #0]*\d*(?:\.\d+)?[diouxXeEfFgGcrsa%]")
CONTROL_QUOTES=set(u'"\u201c\u201d\u300c\u300d\u300e\u300f\u00ab\u00bb')
def control_signature(text):
    # Same conservative control grammar as the worker, independently checked
    # before accepting any persistent fast-start text.
    if not isinstance(text,text_type) or not 0<len(text)<=32768 or "\x00" in text:raise ValueError("invalid text")
    result=[];i=0
    while i<len(text):
        ch=text[i];end=None
        if text.startswith(("{{","[[","%%",u"\u3016\u3016"),i):end=i+2
        elif ch==u"\u3016":
            j=text.find(u"\u3017",i+1)
            if j<0:raise ValueError("invalid ruby")
            end=j+1
        elif ch in CONTROL_QUOTES or ch in "\n\r\t":end=i+1
        elif ch=="\\":
            if i+1>=len(text):raise ValueError("invalid escape")
            end=i+2
        elif ch=="{":
            j=text.find("}",i+1)
            if j<0 or "{" in text[i+1:j]:raise ValueError("invalid tag")
            end=j+1
        elif ch=="[":
            depth=1;j=i+1;quote=None
            while j<len(text) and depth:
                x=text[j]
                if quote:
                    if x=="\\":j+=2;continue
                    if x==quote:quote=None
                elif x in "\"'":quote=x
                elif x=="[":depth+=1
                elif x=="]":depth-=1
                j+=1
            if depth or quote:raise ValueError("invalid interpolation")
            end=j
        elif ch=="%":
            m=CONTROL_PERCENT.match(text,i)
            if m:end=m.end()
        if end is not None:
            result.append(text[i:end]);i=end
        else:i+=1
    return result

def prepared_pair(source,target):
    try:
        return (eligible(source) and isinstance(target,text_type) and target!=source
                and control_signature(source)==control_signature(target))
    except (ValueError,TypeError):return False

def prepared_identity(side):
    with io.open(os.path.join(side,"owner-v1.json"),"r",encoding="utf-8") as inp:
        receipt=json.loads(inp.read(65537))
    if receipt.get("schema")!=SCHEMA:raise ValueError("invalid receipt")
    model={n:h for n,h in receipt.get("engine_sha256",{}).items()
           if n.startswith(("models/opus_en_es/","models/opus_ja_es/"))}
    if not model or any(not isinstance(v,text_type) or not re.match(r"^[0-9a-f]{64}$",v) for v in model.values()):
        raise ValueError("invalid models")
    return hashlib.sha256(("surface-v2-models:"+json.dumps(model,sort_keys=True)).encode("utf-8")).hexdigest()

class Client(object):
    def __init__(self,root):
        self.root=root;self.side=os.path.join(root,SIDECAR);self.nonce=new_nonce()
        self.session=os.path.join(self.side,"session-"+self.nonce+".json")
        self.lock=threading.RLock();self.launch_lock=threading.Lock()
        self.changed=threading.Condition(self.lock)
        self.proc=None;self.connection=None;self.cooldown=0
        self.cache=collections.OrderedDict();self.outputs={}
        self.pending=collections.OrderedDict();self.urgent=collections.OrderedDict()
        self.demand=collections.OrderedDict();self.ahead=collections.OrderedDict()
        self.queued=set();self.seen=set();self.negative=set();self.attempts={}
        self.wake=threading.Event();self.stopped=False;self.thread=None
        self.progress_thread=None
        self.rejected=0;self.fallback=0;self.detected=0
        self.inventory_count=0;self.scan_complete=False;self.applied=0
        self.accepted=0;self.failed=0;self.deferred=0
        self.unsafe_results=0
        self.first_hits=0;self.first_waits=0;self.first_timeouts=0;self.late_applied=0
        self.first_wait_ms=0
        self.phase="ESCANEO"
        self.scan_report={}
        self.preloaded=0;self.snapshot_saved=0
        # A completed write must identify the exact cache revision it captured.
        # The accepted counter also includes discovery of already cached text.
        self.cache_revision=0;self.snapshot_revision=-1
        self.snapshot_lock=threading.Lock()
        self.hud=None;self.initial_keys=()
        self.progress_lock=threading.Lock()
        self.worker_diag=os.path.join(self.side,"worker-startup.json")
        self.diagnostics=set()
    def note(self,code):
        # Fixed codes only. No game text, user paths, or credentials.
        if code in self.diagnostics:return
        self.diagnostics.add(code)
        try:
            with open(os.path.join(self.side,"client-startup.txt"),"ab") as report:
                report.write((code+"\n").encode("ascii"))
        except (IOError,OSError):
            pass
    def get_session(self,deadline):
        if self.connection and self.proc and self.proc.poll() is None:return self.connection
        # Do not spawn a second worker while another verified local session
        # is active. Never attach to a foreign or stale session.
        try:
            if any(n.startswith("session-") and n.endswith(".json") and n!=os.path.basename(self.session) for n in os.listdir(self.side)):
                self.note("IA_RENPY_OTRA_SESION_PRESENTE");return None
        except (IOError,OSError):pass
        while CLOCK()<deadline:
            if self.connection and self.proc and self.proc.poll() is None:return self.connection
            if CLOCK()<self.cooldown:return None
            if self.launch_lock.acquire(False):break
            time.sleep(.05)
        else:return None
        try:
            if self.stopped:return None
            if not self.proc or self.proc.poll() is not None:
                self.connection=None;self.nonce=new_nonce()
                self.session=os.path.join(self.side,"session-"+self.nonce+".json")
                exe=os.path.join(self.side,"engine","IATraductora.exe")
                if not os.path.isfile(exe):
                    self.note("IA_RENPY_MOTOR_NO_ENCONTRADO")
                    self.cooldown=CLOCK()+5;return None
                try:
                    # The original game's embedded interpreter can leave
                    # Python 2 runtime settings in its environment. Isolate
                    # the child only; never change the game's environment.
                    env=os.environ.copy()
                    for key in ("PYTHONHOME","PYTHONPATH","PYTHONSTARTUP","_MEIPASS2"):
                        env.pop(key,None)
                    args=[exe,"--renpy-root",self.root,"--renpy-session",self.nonce,
                          "--parent-pid",str(os.getpid()),"--diagnostic-file",self.worker_diag]
                    self.proc=subprocess.Popen(args,cwd=self.side,env=env,
                        creationflags=0x08004000 if os.name=="nt" else 0)
                    self.note("IA_RENPY_MOTOR_INICIADO")
                except Exception as exc:
                    code=getattr(exc,"winerror",None) or getattr(exc,"errno",None)
                    if isinstance(code,int) and 0<=code<=4294967295:
                        self.note("IA_RENPY_MOTOR_INICIO_OS_"+str(code))
                    else:
                        self.note("IA_RENPY_MOTOR_INICIO_FALLO")
                    self.cooldown=CLOCK()+5;return None
            while CLOCK()<deadline and self.proc.poll() is None:
                try:
                    with io.open(self.session,"r",encoding="utf-8") as f:state=json.loads(f.read(4096))
                    if (state.get("schema")==SCHEMA and state.get("nonce")==self.nonce and state.get("parent")==os.getpid()
                        and isinstance(state.get("port"),int) and 1024<=state["port"]<=65535
                        and re.match(r"^[0-9a-f]{64}$",state.get("token",""))):
                        self.connection=state;self.note("IA_RENPY_MOTOR_CONECTADO");return state
                except (IOError,ValueError,TypeError):pass
                time.sleep(.05)
            if self.proc is not None and self.proc.poll() is not None:
                self.note("IA_RENPY_MOTOR_SALIDA_"+str(self.proc.returncode & 0xffffffff))
            else:self.note("IA_RENPY_MOTOR_ESPERANDO")
            self.cooldown=CLOCK()+1;return None
        finally:self.launch_lock.release()
    def request(self,value,deadline):
        state=self.get_session(min(deadline,CLOCK()+5))
        if state is None or deadline<=CLOCK():return None
        connection=http_client.HTTPConnection("127.0.0.1",state["port"],timeout=max(.1,deadline-CLOCK()))
        try:
            raw=json.dumps({"text":value},ensure_ascii=True).encode("ascii")
            connection.request("POST","/translate",raw,{"Authorization":"Bearer "+state["token"],"Content-Type":"application/json"})
            response=connection.getresponse()
            if response.status!=200:return None
            result=json.loads(response.read(400000).decode("utf-8"));target=result.get("text")
            return target if isinstance(target,text_type) else None
        except Exception:return None
        finally:connection.close()
    def remember(self,value,result):
        with self.lock:
            if self.stopped or not result:return
            if value in self.cache:return
            # Validate live HTTP results just like the persisted snapshot.
            if value==result or not prepared_pair(value,result):
                if value not in self.negative:
                    self.negative.add(value);self.rejected+=1
                    if value!=result:self.unsafe_results+=1
                self.changed.notify_all()
                return
            self.cache[value]=result
            self.cache_revision+=1
            self.outputs[result]=self.outputs.get(result,0)+1
            self.accepted+=1
            if len(self.cache)>65536:
                _,removed=self.cache.popitem(last=False)
                n=self.outputs.get(removed,0)-1
                if n>0:self.outputs[removed]=n
                else:self.outputs.pop(removed,None)
            self.changed.notify_all()
    def enqueue(self,value,priority=False):
        if not eligible(value):return
        with self.lock:
            if value not in self.seen:
                self.seen.add(value);self.detected+=1
                if value in self.cache:self.accepted+=1
            if value in self.cache or value in self.negative or value in self.outputs:return
            if value in self.queued:
                if priority and value in self.pending:
                    self.pending.pop(value,None);self.urgent[value]=None
                return
            if len(self.queued)>=100000:
                # Report saturation rather than pretend to scan every string.
                self.deferred+=1
                return
            self.queued.add(value)
            (self.urgent if priority else self.pending)[value]=None
        self.wake.set()
    def _promote(self,value,destination):
        # Existing in-flight work is not duplicated. O(1) removal from each
        # queue; no full-inventory traversal at a dialogue boundary.
        self.enqueue(value,priority=True)
        if value not in self.queued:return
        found=False
        for q in (self.pending,self.urgent,self.ahead,self.demand):
            if value in q:
                q.pop(value,None);found=True
        if found:destination[value]=None
    def prioritize_current(self,values):
        with self.lock:
            front=collections.OrderedDict()
            for v in values:
                if eligible(v):self._promote(v,front)
            for v in self.demand:
                if v not in front:front[v]=None
            self.demand=front
            while len(self.demand)>64:
                v,_=self.demand.popitem(last=True);self.urgent[v]=None
        self.wake.set()
    def prioritize_ahead(self,values):
        with self.lock:
            # Replace the prior speculative window; unvisited paths go back
            # to ordinary inventory, not ahead of the new active scene.
            for v in self.ahead:self.pending[v]=None
            self.ahead.clear()
            for v in values:
                if eligible(v) and v not in self.demand:self._promote(v,self.ahead)
        self.wake.set()
    def first_deadline(self):
        # Deliberately shorter than MV's generic 8-second cap. Only actual
        # dialogue/choice execution may wait; render/predict/setters never do.
        return CLOCK()+(1.5 if self.connection else .25)
    def first_view(self,value,deadline):
        if not eligible(value):return value
        with self.changed:
            if value in self.cache:
                self.first_hits+=1;self.applied+=1
                return self.cache[value]
            if value in self.outputs or value in self.negative:return value
            self.prioritize_current([value])
            begin=CLOCK();waited=False
            for _ in range(30):
                if self.stopped or value not in self.queued or value in self.cache or value in self.negative:break
                remaining=deadline-CLOCK()
                if remaining<=0 or self.thread is None:break
                waited=True
                self.changed.wait(min(.05,remaining))
            if waited:
                self.first_waits+=1
                self.first_wait_ms+=max(0,int((CLOCK()-begin)*1000))
            if value in self.cache:
                self.first_hits+=1;self.applied+=1
                return self.cache[value]
            if value not in self.negative:self.first_timeouts+=1
            return value
    def waiting(self,value):
        with self.lock:return value in self.queued
    def ready(self,value):
        with self.lock:return value in self.cache
    def set_initial(self,values):
        # Bound the first-scene set; ordinary inventory is never a start gate.
        keys=[];seen=set()
        for value in values:
            if eligible(value) and value not in seen:
                seen.add(value);keys.append(value)
                if len(keys)>=48:break
        with self.lock:
            self.initial_keys=tuple(keys)
            for value in keys:self.enqueue(value,priority=True)
            front=collections.OrderedDict((v,None) for v in keys if v in self.urgent)
            for v in self.urgent:
                if v not in front:front[v]=None
            self.urgent=front
    def initial_progress(self):
        with self.lock:
            keys=self.initial_keys
            ready=sum(1 for key in keys if key in self.cache)
            # Unchanged, exhausted, or unqueued entries cannot hold startup.
            finished=sum(1 for key in keys if key in self.cache or key in self.negative or key not in self.queued)
            return {"ready":ready,"finished":finished,"total":len(keys)}
    def snapshot(self):
        with self.lock:
            return {"schema":SCHEMA,"phase":self.phase,
                    "scan_complete":self.scan_complete,"inventory":self.inventory_count,
                    "discovered":self.detected,"pending":len(self.queued),
                    "accepted":self.accepted,"unchanged":self.rejected,"unsafe_results":self.unsafe_results,
                    "transport_failed":self.failed,"deferred":self.deferred,
                    "applied":self.applied,"updated":int(time.time()),
                    "scan":dict(self.scan_report),"initial":self.initial_progress(),
                    "preloaded":self.preloaded,"snapshot_saved":self.snapshot_saved,
                    "cache_revision":self.cache_revision,"snapshot_revision":self.snapshot_revision,
                    "cache_entries":len(self.cache),
                    "snapshot_current":bool(self.snapshot_saved and self.snapshot_revision==self.cache_revision and self.snapshot_saved==len(self.cache)),
                    "first_hits":self.first_hits,"first_waits":self.first_waits,
                    "first_timeouts":self.first_timeouts,"first_wait_ms":self.first_wait_ms,
                    "late_applied":self.late_applied}
    def load_prepared(self):
        # Startup only, BEFORE any display hook is installed. No SQLite DLL is
        # needed in the bundled Python. Authoritative memory remains SQLite.
        path=os.path.join(self.side,"prepared-cache-v1.jsonl")
        try:
            identity=prepared_identity(self.side)
            if not os.path.isfile(path) or os.path.getsize(path)>PREPARED_LIMIT:return
            with open(path,"rb") as inp:
                header=json.loads(inp.readline(4096).decode("utf-8"))
                if header.get("schema")!=PREPARED_SCHEMA or header.get("model")!=identity:return
                for row in inp:
                    if len(row)>400000:continue
                    try:
                        pair=json.loads(row.decode("utf-8"))
                        if not isinstance(pair,list) or len(pair)!=2 or not prepared_pair(pair[0],pair[1]):continue
                        if pair[0] not in self.cache:self.remember(pair[0],pair[1])
                        if len(self.cache)>=65536:break
                    except (ValueError,TypeError,UnicodeError):continue
            self.preloaded=len(self.cache)
            if self.preloaded:
                self.snapshot_saved=self.preloaded;self.snapshot_revision=self.cache_revision
            # Inventory accounting counts a cached text once it is discovered.
            self.accepted=0
        except (IOError,OSError,ValueError,TypeError,AttributeError):pass
    def save_prepared(self):
        # The normal shutdown and background publisher may overlap. Serialize
        # writers so an older captured revision can never replace a newer one.
        with self.snapshot_lock:
            return self._save_prepared()
    def _save_prepared(self):
        path=os.path.join(self.side,"prepared-cache-v1.jsonl")
        temp=path+".tmp-"+new_nonce()
        count=0
        try:
            identity=prepared_identity(self.side)
            with self.lock:
                entries=list(self.cache.items());revision=self.cache_revision
            if not entries:return 0
            with open(temp,"wb") as out:
                line=json.dumps({"schema":PREPARED_SCHEMA,"model":identity},ensure_ascii=True).encode("ascii")+b"\n"
                out.write(line);total=len(line)
                for source,target in entries:
                    if not prepared_pair(source,target):continue
                    line=json.dumps([source,target],ensure_ascii=True).encode("ascii")+b"\n"
                    if total+len(line)>PREPARED_LIMIT:break
                    out.write(line);total+=len(line);count+=1
                out.flush();os.fsync(out.fileno())
            if count:
                if hasattr(os,"replace"):os.replace(temp,path)
                elif os.name=="nt" and os.path.isfile(path):
                    # Python 2 Windows has no os.replace. Keep the existing
                    # snapshot intact if replacement cannot be completed.
                    import ctypes
                    move=ctypes.WinDLL("kernel32",use_last_error=True).MoveFileExW
                    move.argtypes=[ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_uint]
                    move.restype=ctypes.c_int
                    if not move(temp,path,0x1|0x8):raise OSError("snapshot replace")
                else:os.rename(temp,path)
                # Publish only after the atomic replacement succeeded. A result
                # arriving during the write leaves this snapshot explicitly stale.
                with self.lock:
                    self.snapshot_saved=count;self.snapshot_revision=revision
            return count
        except (IOError,OSError,ValueError,TypeError,AttributeError):return 0
        finally:
            try:
                if os.path.isfile(temp):os.unlink(temp)
            except (IOError,OSError):pass
    def publish_progress(self):
        # Serialize both startup and heartbeat writers. No game text in report.
        with self.progress_lock:
            path=os.path.join(self.side,"client-progress.json")
            temp=path+".tmp-"+new_nonce()
            try:
                raw=json.dumps(self.snapshot(),ensure_ascii=True).encode("ascii")
                with open(temp,"wb") as out:out.write(raw)
                if hasattr(os,"replace"):os.replace(temp,path)
                else:
                    if os.path.isfile(path):os.unlink(path)
                    os.rename(temp,path)
            except (IOError,OSError,ValueError):pass
            finally:
                try:
                    if os.path.isfile(temp):os.unlink(temp)
                except (IOError,OSError):pass
    def progress_loop(self):
        # Persist accepted translations during normal play, not in a separate
        # preparation session. SQLite remains authoritative if the game closes
        # before the next snapshot. No file writes on the display thread.
        next_save=CLOCK()+2
        while not self.stopped:
            p=self.snapshot()
            if (p["cache_revision"]!=p["snapshot_revision"] and p["cache_entries"]
                    and (CLOCK()>=next_save or not p["pending"])):
                self.save_prepared()
                next_save=CLOCK()+15
            self.publish_progress()
            time.sleep(.75)
    def finish_inventory(self,complete):
        with self.lock:
            self.inventory_count=len(self.seen);self.scan_complete=bool(complete)
            self.phase="CONECTANDO"
    def start_progress(self):
        if self.progress_thread:return
        self.progress_thread=threading.Thread(target=self.progress_loop,name="IA-RenPy-progress")
        self.progress_thread.daemon=True;self.progress_thread.start()
    def start_prefetch(self):
        if self.thread:return
        self.start_progress()
        self.thread=threading.Thread(target=self.prefetch,name="IA-RenPy-inventory")
        self.thread.daemon=True;self.thread.start()
    def prefetch(self):
        # Only this thread performs I/O, process creation and inference calls.
        # Never hold the cache lock while doing any of those operations.
        burst=0
        while not self.stopped:
            try:connection=self.get_session(CLOCK()+25)
            except Exception:
                connection=None;self.note("IA_RENPY_MOTOR_CONEXION_FALLO")
            if not connection:
                with self.lock:self.phase="ESPERANDO_MOTOR"
                time.sleep(2);continue
            with self.lock:
                self.phase="TRADUCIENDO" if self.queued else "LISTO"
                value=None
                # Actual current dialogue always wins. The rolling scene
                # window precedes generic UI and background work, but bulk
                # inventory still progresses during a long scene.
                if self.demand:
                    value,_=self.demand.popitem(last=False);burst+=1
                elif self.ahead and (burst<8 or not self.pending):
                    value,_=self.ahead.popitem(last=False);burst+=1
                elif self.urgent and (burst<8 or not self.pending):
                    value,_=self.urgent.popitem(last=False);burst+=1
                elif self.pending:
                    value,_=self.pending.popitem(last=False);burst=0
                if value is not None and (value in self.cache or value in self.negative):
                    self.queued.discard(value);self.attempts.pop(value,None)
                    self.changed.notify_all()
                    continue
            if value is None:
                self.wake.wait(.25);self.wake.clear();continue
            result=None
            try:result=self.request(value,CLOCK()+90)
            except Exception:pass
            if result is not None:self.remember(value,result)
            with self.lock:
                if result is None:
                    n=self.attempts.get(value,0)+1
                    if n<3 and not self.stopped:
                        self.attempts[value]=n;self.pending[value]=None
                    else:
                        self.attempts.pop(value,None);self.queued.discard(value)
                        self.negative.add(value);self.failed+=1
                else:
                    self.attempts.pop(value,None);self.queued.discard(value)
                self.changed.notify_all()
            # Avoid the pacing delay between ready calls when a real dialogue
            # is queued. Retain backoff for failures and bulk work.
            with self.lock:has_demand=bool(self.demand)
            if result is None or not has_demand:
                self.wake.wait(.5 if result is None else .015);self.wake.clear()
    def translate(self,value,foreground=True):
        # A Text constructor, say filter, or screen prediction must NEVER
        # wait on the worker. Cache lookup + enqueue only; fail open instantly.
        if not eligible(value):return value
        with self.lock:
            if value in self.cache:
                if value not in self.seen:
                    self.seen.add(value);self.detected+=1;self.accepted+=1
                self.applied+=1
                return self.cache[value]
            if value in self.outputs or value in self.negative:return value
            if foreground:self.fallback+=1
        self.enqueue(value,priority=foreground)
        return value
    def close(self):
        with self.changed:
            if self.stopped:return
            self.stopped=True
            dirty=bool(self.cache and self.cache_revision!=self.snapshot_revision)
            self.changed.notify_all()
        self.wake.set()
        # Normal interpreter exit: persist already accepted results without
        # waiting for in-flight inference, which remains durable in SQLite.
        # No additional I/O is introduced into Text setters or display hooks.
        if dirty:self.save_prepared()
    def counts(self):return (self.detected,self.accepted,self.rejected,self.fallback)

def expression_texts(source,visible=False):
    """Inspect only literal text in a known presentation position.
    Never evaluate the expression, import game code, or walk arbitrary objects.
    Python 2 and 3 ASTs both expose literal strings as Str.s.
    """
    try:import ast
    except ImportError:return
    if isinstance(source,ast.AST):tree=source
    else:
        source=as_text(source)
        if not source or len(source)>524288:return
        try:tree=ast.parse(source.strip())
        except (SyntaxError,ValueError,TypeError,UnicodeError):
            try:tree=ast.parse(source,mode="exec")
            except (SyntaxError,ValueError,TypeError,UnicodeError):return
    def name(node):
        if isinstance(node,ast.Name):return node.id
        if isinstance(node,ast.Attribute):
            prefix=name(node.value)
            if prefix:return prefix+"."+node.attr
        return ""
    def literals(node):
        if isinstance(node,ast.Str):
            value=as_text(node.s)
            if eligible(value):yield value
        elif isinstance(node,ast.IfExp):
            for part in (node.body,node.orelse):
                for value in literals(part):yield value
        elif isinstance(node,ast.Call) and name(node.func) in ("_","__","_p"):
            if node.args:
                for value in literals(node.args[0]):yield value
        elif isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add) and isinstance(node.left,ast.Str) and isinstance(node.right,ast.Str):
            a=as_text(node.left.s);b=as_text(node.right.s)
            if a is not None and b is not None and eligible(a+b):yield a+b
    if visible:
        node=tree.body[0].value if isinstance(tree,ast.Module) and len(tree.body)==1 and isinstance(tree.body[0],ast.Expr) else None
        if node is not None:
            for value in literals(node):yield value
    first=("_","__","_p","Character","renpy.character.Character","Text","renpy.text.text.Text","renpy.display.text.Text","renpy.notify","renpy.confirm","renpy.input","ui.text","ui.textbutton","ui.label","renpy.exports.notify","renpy.exports.confirm","renpy.exports.input")
    for node in ast.walk(tree):
        if not isinstance(node,ast.Call):continue
        kind=name(node.func)
        index=1 if kind in ("renpy.say","renpy.exports.say") else 0
        if kind not in first and kind not in ("renpy.say","renpy.exports.say"):continue
        if len(node.args)>index:
            for value in literals(node.args[index]):yield value
        else:
            key="what" if index==1 else "prompt" if kind.endswith("input") else "message" if kind.endswith(("notify","confirm")) else "name" if kind.endswith("Character") else "text"
            for keyword in node.keywords:
                if keyword.arg==key:
                    for value in literals(keyword.value):yield value

def screen_texts(screen,report):
    # Native SL2 tree: inspect text, textbutton and label positional arguments,
    # including branches that have never been evaluated. Do not execute screens.
    stack=[screen];seen=set()
    while stack:
        node=stack.pop()
        if node is None or id(node) in seen:continue
        seen.add(id(node));report["screen_nodes"]+=1
        kind=node.__class__.__name__
        if kind=="SLDisplayable":
            fn=getattr(node,"displayable",None)
            if getattr(fn,"__name__","") in ("Text","_textbutton","_label","textbutton","label"):
                args=getattr(node,"positional",[]) or []
                if args:
                    for value in expression_texts(args[0],True):yield value
            # Explicit translation calls may also occur in other properties.
            for key,expr in getattr(node,"keyword",[]) or []:
                for value in expression_texts(expr,key in ("tooltip","alt","text","label")):yield value
        elif kind in ("SLPython","SLDefault"):
            code=getattr(node,"code",None)
            for value in expression_texts(getattr(code,"source",code)):yield value
        for child in reversed(getattr(node,"children",[]) or []):stack.append(child)
        for entry in reversed(getattr(node,"entries",[]) or []):
            if isinstance(entry,(list,tuple)) and len(entry)>=2:stack.append(entry[1])
        block=getattr(node,"block",None)
        if block is not None and not isinstance(block,(list,tuple)):stack.append(block)

def inventory(engine,report=None):
    if report is None:report={}
    report.update({"script_files":0,"archived_scripts":0,"loose_scripts":0,
                   "native_nodes":0,"screen_nodes":0,"partial":False})
    script=getattr(engine.game,"script",None)
    if script is None:
        report["partial"]=True;return
    loader=getattr(engine,"loader",None)
    if loader is not None and hasattr(loader,"listdirfiles"):
        try:
            try:entries=loader.listdirfiles(common=False)
            except TypeError:entries=loader.listdirfiles()
            files=set()
            for directory,filename in entries:
                name=as_text(filename)
                if not name or not name.lower().endswith((".rpy",".rpyc",".rpym",".rpymc",".py")):continue
                if "/ia_servidor_renpy/" in "/"+name.replace("\\","/") or "/tl/" in "/"+name.replace("\\","/"):continue
                key=(directory is None,name)
                if key in files:continue
                files.add(key)
                report["archived_scripts" if directory is None else "loose_scripts"]+=1
            report["script_files"]=len(files)
        except Exception:report["partial"]=True
    def visible_node(node):
        filename=(getattr(node,"filename","") or "").replace("\\","/")
        return "/tl/" not in "/"+filename and "/ia_servidor_renpy/" not in "/"+filename
    def nodes():
        stmts=getattr(script,"all_stmts",[]) or []
        if isinstance(stmts,dict):stmts=stmts.values()
        for node in stmts:yield node
        named=getattr(script,"namemap",{}) or {}
        if hasattr(named,"values"):
            for node in named.values():yield node
        translator=getattr(script,"translator",None)
        blocks=getattr(translator,"default_translates",{}) or {}
        if hasattr(blocks,"values"):
            for block in blocks.values():
                if visible_node(block):
                    for node in getattr(block,"block",[]) or []:yield node
    seen=set()
    for node in nodes():
        if node is None or id(node) in seen or not visible_node(node):continue
        seen.add(id(node));report["native_nodes"]+=1
        kind=node.__class__.__name__
        if kind=="Say":
            value=as_text(getattr(node,"what",None))
            if eligible(value):yield value
        elif kind=="Menu":
            for item in getattr(node,"items",[]) or []:
                if item:
                    value=as_text(item[0])
                    if eligible(value):yield value
        elif kind=="Screen":
            try:
                for value in screen_texts(getattr(node,"screen",None),report):yield value
            except Exception:report["partial"]=True
        elif kind in ("Python","EarlyPython","Define","Default"):
            try:
                for value in expression_texts(getattr(getattr(node,"code",None),"source",None)):yield value
            except Exception:report["partial"]=True
    translator=getattr(script,"translator",None)
    extra=getattr(translator,"additional_strings",{}) or {}
    if hasattr(extra,"items"):
        for filename,items in extra.items():
            if "/tl/" in "/"+filename.replace("\\","/") or "/ia_servidor_renpy/" in "/"+filename.replace("\\","/"):continue
            for item in items:
                if len(item)>=2:
                    value=as_text(item[1])
                    if eligible(value):yield value

def first_scene_texts(engine,label="start",limit=48):
    """Read a bounded initial group from the native label tree.
    Follow only bounded literal Call/Jump labels; never evaluate expressions.
    All remaining strings keep their ordinary background queue.
    """
    try:
        script=engine.game.script
        node=script.namemap.get(label)
        if node is None or node.__class__.__name__!="Label":return []
        work=list(reversed(getattr(node,"block",[]) or []))
        found=[];seen=set();visited=set();budget=512;labels=set([label])
        while work and len(found)<limit and budget:
            budget-=1;node=work.pop()
            if id(node) in visited:continue
            visited.add(id(node))
            kind=node.__class__.__name__;values=[]
            if kind=="Say":values=[getattr(node,"what",None)]
            elif kind=="Menu":values=[item[0] for item in (getattr(node,"items",[]) or []) if item]
            elif kind in ("Translate","TranslateBlock","TranslateEarlyBlock","Label","While"):
                if kind.startswith("Translate") and getattr(node,"language",None) is not None:continue
                work.extend(reversed(getattr(node,"block",[]) or []))
            elif kind=="If":
                branches=[]
                for entry in getattr(node,"entries",[]) or []:
                    if len(entry)>=2:branches.extend(entry[1] or [])
                work.extend(reversed(branches))
            elif kind in ("Call","Jump") and not getattr(node,"expression",True):
                target=as_text(getattr(node,"label" if kind=="Call" else "target",None))
                if target and target not in labels and len(labels)<24:
                    dest=script.namemap.get(target)
                    if dest is not None and dest.__class__.__name__=="Label":
                        labels.add(target);work.append(dest)
            # Never execute code or follow expression-based jump targets.
            for value in values:
                value=as_text(value)
                if eligible(value) and value not in seen:
                    seen.add(value);found.append(value)
                    if len(found)>=limit:break
        return found
    except Exception:
        return []

def upcoming_texts(engine,node,limit=32):
    """Bounded walk of real native control-flow edges; no prediction/eval.
    Start at the executed statement, follow its successors and literal
    branches. Repeated visits/calls and loops are deduplicated.
    """
    try:
        names=getattr(engine.game.script,"namemap",{}) or {}
        work=collections.deque([node]);seen=set();strings=set();out=[];budget=192
        while work and budget and len(out)<limit:
            budget-=1;n=work.popleft()
            if n is None or id(n) in seen:continue
            seen.add(id(n));kind=n.__class__.__name__;values=[];edges=[]
            if kind=="Say":values=[getattr(n,"what",None)]
            elif kind=="Menu":
                for item in (getattr(n,"items",[]) or []):
                    if item:values.append(item[0])
                    if len(item)>=3 and item[2]:edges.append(item[2][0])
            elif kind=="If":
                for item in (getattr(n,"entries",[]) or []):
                    if len(item)>=2 and item[1]:edges.append(item[1][0])
            elif kind in ("Label","Translate","TranslateBlock","While"):
                if kind.startswith("Translate") and getattr(n,"language",None) is not None:continue
                block=getattr(n,"block",[]) or []
                if block:edges.append(block[0])
            elif kind in ("Call","Jump") and not getattr(n,"expression",True):
                target=as_text(getattr(n,"label" if kind=="Call" else "target",None))
                if target:edges.append(names.get(target))
            for value in values:
                value=as_text(value)
                if eligible(value) and value not in strings:
                    strings.add(value);out.append(value)
                    if len(out)>=limit:break
            if kind!="Return" and kind!="Jump":edges.append(getattr(n,"next",None))
            work.extend(edges)
        return out
    except Exception:return []

class InitialGate(object):
    """MV-style optional first-scene preparation on a native Start action.
    The UI, the game, and the complete inventory never wait on a worker call.
    """
    WAIT_SECONDS=25.0
    def __init__(self,engine,client,original,clock=CLOCK):
        self.engine=engine;self.client=client;self.original=original;self.clock=clock
        self.pending=None;self.started=0;self.deadline=0
        self.last_reason="NONE";self.last_elapsed=0
    def scope(self):
        try:
            if not self.engine.store.main_menu:return None
            ctx=self.engine.game.context()
            if getattr(ctx,"init_phase",False):return None
            screen=self.engine.display.screen.get_screen("main_menu")
            if screen is None:return None
            # A different native menu or popup cancels any delayed Start.
            entries=ctx.scene_lists.layers.get("screens",[])
            visible=tuple((getattr(e,"tag",None),id(getattr(e,"displayable",e))) for e in entries)
            return (ctx,getattr(ctx,"current",None),screen,visible)
        except Exception:return None
    def same(self,scope):
        if self.pending is None or scope is None:return False
        old=self.pending[3]
        return scope[0] is old[0] and scope[1]==old[1] and scope[2] is old[2] and scope[3]==old[3]
    def cancel(self):
        self.pending=None;self.last_reason="CANCELLED"
    def info(self):
        if self.pending is None:return None
        return {"remaining":max(0,int(self.deadline-self.clock()+.999))}
    def finish(self,reason):
        action,args,kw,_scope=self.pending
        self.pending=None;self.last_reason=reason
        self.last_elapsed=max(0,self.clock()-self.started)
        # Native Start normally raises JumpOutException. Never catch or
        # reinterpret that control-flow exception, and invoke exactly once.
        return self.original(action,*args,**kw)
    def request(self,action,*args,**kw):
        scope=self.scope()
        label=as_text(getattr(action,"label",None))
        if self.pending is not None:
            if self.same(scope) and label==as_text(getattr(self.pending[0],"label",None)):
                return self.finish("SKIP")
            self.cancel()
        if scope is None or label is None:
            self.last_reason="BYPASS";self.last_elapsed=0
            return self.original(action,*args,**kw)
        self.client.set_initial(first_scene_texts(self.engine,label))
        p=self.client.initial_progress()
        if not p["total"] or p["finished"]>=p["total"]:
            self.last_reason="READY";self.last_elapsed=0
            return self.original(action,*args,**kw)
        self.started=self.clock();self.deadline=self.started+self.WAIT_SECONDS
        self.pending=(action,args,kw,scope)
        self.last_reason="WAITING";self.last_elapsed=0
        return None
    def poll(self):
        if self.pending is None:return
        if not self.same(self.scope()):
            self.cancel();return
        p=self.client.initial_progress()
        if p["finished"]>=p["total"]:return self.finish("READY")
        if self.clock()>=self.deadline:return self.finish("TIMEOUT")

def install_start_gate(engine,client):
    # Only the standard native Start action on the actual main_menu screen.
    # Custom launch handlers/labels without that screen are never blocked.
    cls=getattr(getattr(engine,"store",None),"Start",None)
    callbacks=getattr(engine.config,"periodic_callbacks",None)
    if cls is None or callbacks is None:return None
    original=getattr(cls,"__dict__",{}).get("__call__")
    if not callable(original):return None
    gate=InitialGate(engine,client,original)
    def start(action,*args,**kw):
        if type(action) is not cls:return original(action,*args,**kw)
        return gate.request(action,*args,**kw)
    try:
        cls.__call__=start
        callbacks.append(gate.poll)
        return gate
    except Exception:
        try:cls.__call__=original
        except Exception:pass
        client.note("IA_RENPY_ESPERA_INICIAL_NO_DISPONIBLE")
        return None

# Keep ownership on displayables, not on string subclasses. In particular,
# Ren'Py 7.4.4's Cython tokenizer requires exact native unicode.
_literal_scope=threading.local()
def native_literal_text(text_cls,value,**kwargs):
    """Construct an internal Text with plain Unicode; never send it to OPUS."""
    native=as_text(value)
    if native is None:raise TypeError("Expected literal text")
    if type(native) is not text_type:
        native=native.encode("utf-8").decode("utf-8")
    depth=getattr(_literal_scope,"depth",0)
    _literal_scope.depth=depth+1
    try:
        obj=text_cls(native,**kwargs)
        obj._ia_servidor_native_literal=True
        return obj
    finally:_literal_scope.depth=depth

def hud_lines(progress,title,expanded,gate=None):
    phase={"ESCANEO":"Escaneando", "CONECTANDO":"Iniciando OPUS",
           "ESPERANDO_MOTOR":"Esperando OPUS", "TRADUCIENDO":"Traduciendo",
           "LISTO":"Cola al dia"}.get(progress.get("phase"),"Iniciando")
    scan=progress.get("scan",{})
    files=scan.get("script_files",0)
    total=progress.get("discovered",0)
    ready=progress.get("accepted",0)
    failed=progress.get("transport_failed",0)
    skipped=progress.get("unchanged",0)
    pending=progress.get("pending",0)
    initial=progress.get("initial",{})
    if title and gate is not None:
        countdown=(u"Inicio: %d/%d | Total: %d/%d | %d s"%(initial.get("ready",0),initial.get("total",0),ready,total,gate["remaining"]),
                   u"Nueva partida otra vez: continuar sin esperar")
        if not expanded:return countdown
        return countdown+(u"Archivos: %d | Pendientes: %d | Fallos: %d"%(files,pending,failed),u"F10: cerrar diagnostico")
    if expanded:
        return (u"IA Traductora - Ren'Py | F10",
                u"%s | Archivos: %d | Listos: %d/%d"%(phase,files,ready,total),
                u"Pendientes: %d | Sin cambio: %d | Fallos: %d"%(pending,skipped,failed),
                u"Memoria inicial: %d | Aplicaciones: %d"%(progress.get("preloaded",0),progress.get("applied",0)),
                u"F10: cerrar diagnostico - Puedes jugar")
    if title:return ()  # MV: no unsolicited title monitor.
    return (u"IA Traductora | F10",)

class NativeHUD(object):
    """Native nonmodal top layer; same lifecycle as the RPG badge.
    No disk/HTTP/inference from any rendering or input callback.
    """
    def __init__(self,engine,client):
        self.engine=engine;self.client=client
        self.expanded=False;self.signature=None;self.panel=None
        self.lines=();self.rows=();self.label=None;self.title=False;self.gate=None
        self.layer="ia_servidor_renpy_hud"
        self.dynamic=engine.display.layout.DynamicDisplayable(self.build)
        self.keymap=engine.display.behavior.Keymap(**{str("K_F10"):self.toggle})
    def in_title(self):
        try:return bool(getattr(self.engine.store,"main_menu",False))
        except Exception:return False
    def toggle(self):
        self.expanded=not self.expanded
        self.signature=None
        self.engine.display.render.redraw(self.dynamic,0)
        # No return value: F10 must not end an interaction or advance dialogue.
    def build(self,st,at):
        title=self.in_title()
        if title!=self.title:self.expanded=False
        lines=hud_lines(self.client.snapshot(),title,self.expanded,self.gate.info() if self.gate is not None else None)
        signature=(title,self.expanded,lines)
        if signature!=self.signature and not lines:
            self.panel=self.engine.display.layout.Null()
            self.signature=signature;self.lines=();self.rows=();self.label=None;self.title=title
        elif signature!=self.signature:
            width=int(getattr(self.engine.config,"screen_width",800) or 800)
            size=max(12,min(22,width//48))
            # Independent native rows: no newline glyphs or game-specific
            # text layout can turn the diagnostic into one horizontal strip.
            centered=title and not self.expanded
            panel_width=max(40,min(width-18,max(260,int(width*.48))))
            rows=tuple(native_literal_text(self.engine.text.text.Text,line,slow=False,substitute=False,
                style="default",color="#ffffff",size=size,text_align=0.0,
                layout="greedy",xalign=0.0,vertical=False,
                outlines=[(1,"#000000",0,0)]) for line in lines)
            column=self.engine.display.layout.MultiBox(layout="vertical",style="default",
                box_layout="vertical",box_reverse=False,box_wrap=False,spacing=2,
                xfill=False,yfill=False,xalign=0.0)
            for row in rows:column.add(row)
            background=self.engine.display.imagelike.Solid("#17212ee8")
            self.panel=self.engine.display.layout.Window(column,style="default",background=background,
                xfill=False,yfill=False,left_padding=10,right_padding=10,top_padding=6,bottom_padding=6,
                xmaximum=panel_width,xalign=.5 if centered else 1.0,yalign=0.0,
                xoffset=0 if centered else -8,yoffset=8)
            self.signature=signature;self.lines=lines;self.rows=rows;self.label=rows[0];self.title=title
        return self.panel,.5
    def attach(self):
        # 7.3.2's native _enter_menu sets suppress_overlay=True. The HUD
        # belongs to its own transient top layer, not the game's overlay.
        # The native engine renders top layers in both title and gameplay.
        try:
            scenes=self.engine.game.context().scene_lists
            if self.layer not in scenes.layers:
                scenes.after_setstate()
            scenes.clear(self.layer)
            scenes.add(self.layer,self.dynamic,key="ia_hud_progress",zorder=0)
            scenes.add(self.layer,self.keymap,key="ia_hud_f10",zorder=1)
        except Exception:
            # The optional presentation must not break a custom game.
            self.client.note("IA_RENPY_HUD_INTERACCION_FALLO")

def install_hud(engine,client):
    cfg=engine.config
    if not all(hasattr(cfg,k) for k in ("layers","top_layers","transient_layers","interact_callbacks")):
        return None
    hud=None
    added_top=False;added_transient=False;added_callback=False
    try:
        hud=NativeHUD(engine,client)
        if hud.layer in cfg.layers or hud.layer in cfg.top_layers:
            raise ValueError("IA_RENPY_HUD_CAPA_OCUPADA")
        cfg.top_layers.append(hud.layer);added_top=True
        # The init context may predate this layer. Use Ren'Py's own scene
        # list migration hook, as it does when opening an older save.
        scenes=engine.game.context().scene_lists
        if hud.layer not in scenes.layers:scenes.after_setstate()
        # Ren'Py clears transient layers in rollback copies and after
        # interactions; no client/thread/lock objects enter saved scenes.
        cfg.transient_layers.append(hud.layer);added_transient=True
        cfg.interact_callbacks.append(hud.attach);added_callback=True
        hud.gate=install_start_gate(engine,client)
        return hud
    except Exception:
        if added_callback:cfg.interact_callbacks.remove(hud.attach)
        if added_transient:cfg.transient_layers.remove(hud.layer)
        if added_top:cfg.top_layers.remove(hud.layer)
        client.note("IA_RENPY_HUD_NO_DISPONIBLE")
        return None

_installed=False
def install(engine,client=None):
    global _installed
    if _installed:return None
    client=client or Client(engine.config.basedir)
    def foreground():
        try:
            # 7.x exposes this API via exports, unlike some newer engines.
            predicting=getattr(engine,"predicting",None)
            if not callable(predicting):
                predicting=getattr(getattr(engine,"exports",None),"predicting",None)
            if callable(predicting) and predicting():return False
            if engine.game.context().init_phase:return False
        except Exception:pass
        return True
    waiters=collections.OrderedDict()
    dialogue_scope=threading.local()
    owner_thread=threading.current_thread()
    late_views={}
    # A projection is enabled only for the exact native renderer covered by
    # the new acceptance probe. Other engines retain early resolution.
    late_supported=str(getattr(engine,"version_only",""))=="7.3.2.320"
    live_client=isinstance(client,Client)
    if live_client:client.load_prepared()
    last_refresh=[0]
    def transform(value,missing=None,live=None):
        if getattr(_literal_scope,"depth",0):return value
        source=as_text(value)
        if not eligible(source):return value
        try:
            if live is None:live=foreground()
            result=client.translate(source,live)
            if live_client and live and missing is not None and result==source and client.waiting(source):
                missing.add(source)
            return result
        except Exception:return value
    def offset_sensitive(obj):
        # Native Text.update slices at start/end before tokenization.
        return (getattr(obj,"start",None) is not None or getattr(obj,"end",None) is not None
                or bool(getattr(obj,"slow",False)) or getattr(obj,"slow_done",None) is not None
                or getattr(obj,"ctc",None) is not None)
    def dialogue_value(value):
        frames=getattr(dialogue_scope,"frames",())
        values=value if isinstance(value,(list,tuple)) else [value]
        for item in values:
            text=as_text(item)
            if text is not None and any(text in frame for frame in frames):return True
        return False
    def first_enabled():
        if not live_client or threading.current_thread() is not owner_thread or not foreground():return False
        try:
            if getattr(engine.config,"skipping",None):return False
        except Exception:pass
        return True
    def resolve_boundary(value,deadline):
        source=as_text(value)
        if not eligible(source):return value
        if deadline is None or not first_enabled():return transform(value)
        try:return client.first_view(source,deadline)
        except Exception:return transform(value)
    def filtered(value,raw):
        # The filter is also called during prediction and screen evaluation.
        # Only the exact source(s) of a currently executing native statement
        # can use the shared wait budget, at most once per occurrence.
        allowed=getattr(dialogue_scope,"allowed",None)
        deadline=None
        if allowed and raw in allowed and first_enabled():
            allowed.remove(raw)
            deadline=getattr(dialogue_scope,"deadline",None)
        return resolve_boundary(value,deadline)
    def native_statement(original,kind):
        def execute(node,*args,**kw):
            old=getattr(dialogue_scope,"deadline",None)
            old_allowed=getattr(dialogue_scope,"allowed",None)
            dialogue_scope.deadline=None;dialogue_scope.allowed=None
            if first_enabled():
                try:
                    # Publish the visible request first; otherwise the worker
                    # may take a speculative line before the actual dialogue.
                    values=[]
                    if kind=="Say" and getattr(node,"interact",True):
                        values=[as_text(getattr(node,"what",None))]
                    elif kind=="Menu":
                        values=[as_text(item[0]) for item in (getattr(node,"items",[]) or []) if item]
                    if values:
                        client.prioritize_current(values)
                        dialogue_scope.deadline=client.first_deadline()
                        dialogue_scope.allowed=list(values)
                    client.prioritize_ahead(upcoming_texts(engine,node))
                except Exception:pass
            try:return original(node,*args,**kw)
            finally:
                dialogue_scope.deadline=old;dialogue_scope.allowed=old_allowed
        return execute
    config=engine.config
    if live_client:
        ast_module=getattr(engine,"ast",None)
        for kind in ("Label","Say","Menu"):
            cls=getattr(ast_module,kind,None)
            original=getattr(cls,"__dict__",{}).get("execute")
            if callable(original):cls.execute=native_statement(original,kind)
    if hasattr(config,"say_menu_text_filter"):
        prior=config.say_menu_text_filter
        def say_filter(value):
            raw=as_text(value)
            if prior is not None:value=prior(value)
            return filtered(value,raw)
        config.say_menu_text_filter=say_filter
    elif hasattr(config,"say_menu_text_filters"):
        def plural_filter(value):return filtered(value,as_text(value))
        config.say_menu_text_filters=list(config.say_menu_text_filters)+[plural_filter]
    native=getattr(getattr(engine,"text",None),"text",None);text_cls=getattr(native,"Text",None)
    if text_cls is None or not hasattr(text_cls,"set_text"):
        raise ValueError("IA_RENPY_CLASE_TEXTO_NO_VERIFICADA")
    _installed=True
    character=getattr(engine,"character",None)
    adv=getattr(character,"ADVCharacter",None)
    if adv is not None:
        original_call=getattr(adv,"__dict__",{}).get("__call__")
        if callable(original_call):
            def character_call(obj,what,*args,**kwargs):
                # One deadline shared by the actual Say statement and
                # Character call; no extra delay for custom subclasses.
                old=getattr(dialogue_scope,"deadline",None)
                allowed=getattr(dialogue_scope,"allowed",None)
                depth=getattr(dialogue_scope,"character_depth",0)
                deadline=old
                if deadline is None and not depth and first_enabled() and kwargs.get("interact",args[0] if args else True):
                    deadline=client.first_deadline()
                value=resolve_boundary(what,deadline if not depth else None)
                # The native interaction itself must never wait again.
                dialogue_scope.deadline=None;dialogue_scope.allowed=None
                dialogue_scope.character_depth=depth+1
                try:return original_call(obj,value,*args,**kwargs)
                finally:
                    dialogue_scope.deadline=old;dialogue_scope.allowed=allowed
                    dialogue_scope.character_depth=depth
            adv.__call__=character_call
    def plain_projection(value):
        # Only ordinary single-segment prose. No control syntax, clickable
        # markup, interpolation, image tags, newlines, or embedded objects.
        return eligible(value) and len(value)<=1800 and not any(x in value for x in ("{","}","[","]","\\","\n","\r","\t","%"))
    def projection_valid(obj,record):
        try:
            return (record[0]() is obj and type(obj) is text_cls
                    and engine.game.context() is record[2]
                    and not getattr(config,"skipping",None)
                    and not getattr(engine.game.preferences,"self_voicing",False)
                    and not getattr(engine.game.preferences,"afm_enable",False)
                    and not getattr(obj,"locked",False) and not getattr(obj,"tokenized",False)
                    and not getattr(obj,"slow",False) and getattr(obj,"ctc",None) is None
                    and isinstance(obj.text,list) and len(obj.text)==1 and obj.text[0]==record[1]
                    and getattr(obj,"start",None)==0 and getattr(obj,"end",None)==len(record[1])
                    and not getattr(obj.style,"vertical",False)
                    and not getattr(config,"replace_text",None))
        except Exception:return False
    original_display=getattr(character,"display_say",None)
    if callable(original_display):
        def display_say(who,what,show_function,*args,**kwargs):
            # Native display calculates offsets against the complete input.
            # Freeze both input and the actual string passed to show_function.
            frames=getattr(dialogue_scope,"frames",None)
            if frames is None:
                frames=[];dialogue_scope.frames=frames
            frame=set();owned=[]
            raw=as_text(what)
            if raw is not None:frame.add(raw)
            frames.append(frame)
            allow_late=late_supported and first_enabled() and kwargs.get("interact",args[0] if args else False) and kwargs.get("multiple") is None and plain_projection(raw)
            def protected_show(who,what,*a,**kw):
                raw=as_text(what)
                if raw is not None:frame.add(raw)
                obj=show_function(who,what,*a,**kw)
                widget=obj
                if isinstance(obj,tuple) and len(obj)==3:
                    try:widget=engine.display.screen.get_widget(obj[0],obj[1],obj[2])
                    except Exception:widget=None
                if widget is not None:
                    waiters.pop(id(widget),None)
                    if allow_late and raw is not None and raw in frame and plain_projection(raw):
                        try:
                            if type(widget) is text_cls:
                                with client.lock:
                                    pending=raw not in client.outputs and raw not in client.negative
                                    if pending:
                                        client.prioritize_current([raw])
                                        pending=raw in client.cache or raw in client.queued
                                if pending:
                                    key=id(widget)
                                    late_views[key]=[weakref.ref(widget),raw,engine.game.context(),None,False]
                                    owned.append(key)
                        except Exception:pass
                return obj
            try:return original_display(who,what,protected_show,*args,**kwargs)
            finally:
                frames.pop()
                for key in owned:
                    record=late_views.pop(key,None)
                    obj=record[0]() if record is not None else None
                    if obj is not None and record[3] is not None:
                        try:engine.display.render.redraw(obj,0)
                        except Exception:pass
        character.display_say=display_say
    if text_cls is not None and hasattr(text_cls,"set_text"):
        previous=text_cls.set_text
        behavior=getattr(getattr(engine,"display",None),"behavior",None)
        input_cls=getattr(behavior,"Input",None)
        # Text(replaces=...) can copy old start/end AFTER its first setter.
        original_init=getattr(text_cls,"__dict__",{}).get("__init__")
        if callable(original_init):
            code=getattr(original_init,"__code__",getattr(original_init,"func_code",None))
            names=code.co_varnames[:code.co_argcount] if code is not None else ()
            replace_index=names.index("replaces")-2 if "replaces" in names else -1
            def construct(obj,text,*args,**kwargs):
                replaces=kwargs.get("replaces")
                if replaces is None and 0<=replace_index<len(args):replaces=args[replace_index]
                depth=getattr(dialogue_scope,"constructor",0)
                literal_depth=getattr(_literal_scope,"depth",0)
                if literal_depth:
                    obj._ia_servidor_native_literal=True
                    # Mark only this object, not any unrelated nested Text.
                    _literal_scope.depth=0
                if replaces is not None and offset_sensitive(replaces):dialogue_scope.constructor=depth+1
                try:return original_init(obj,text,*args,**kwargs)
                finally:
                    dialogue_scope.constructor=depth
                    _literal_scope.depth=literal_depth
            text_cls.__init__=construct
        def set_text(obj,text,*args,**kwargs):
            # No network, disk access, or waiting on the game thread.
            value=text
            object_id=id(obj);waiters.pop(object_id,None)
            # The native constructor and subsequent per_interact()/scope
            # refreshes both bypass translation for our own literal widgets.
            if getattr(obj,"_ia_servidor_native_literal",False) or getattr(_literal_scope,"depth",0):
                obj._ia_servidor_native_literal=True
                return previous(obj,value,*args,**kwargs)
            live=foreground();missing=set()
            if ((input_cls is not None and isinstance(obj,input_cls))
                or any(c.__name__=="Input" for c in type(obj).__mro__)
                or offset_sensitive(obj) or getattr(dialogue_scope,"constructor",0)
                or dialogue_value(value)):
                return previous(obj,value,*args,**kwargs)
            if getattr(obj,"tokenized",False):
                # Only an explicit native visible-text token is eligible.
                kind=getattr(engine,"TEXT_TEXT",None)
                if kind is not None and isinstance(value,(list,tuple)):
                    items=[]
                    for token in value:
                        if isinstance(token,tuple) and len(token)==2 and token[0]==kind:
                            token=(token[0],transform(token[1],missing,live))
                        items.append(token)
                    value=tuple(items) if isinstance(value,tuple) else items
            else:
                if as_text(value) is not None:value=transform(value,missing,live)
                elif isinstance(value,list):value=[transform(x,missing,live) if as_text(x) is not None else x for x in value]
            result=previous(obj,value,*args,**kwargs)
            if live_client and missing and live and kwargs.get("update",args[2] if len(args)>2 else True) and not getattr(obj,"locked",False) and not offset_sensitive(obj):
                try:
                    # Only remember the latest setter for a live native object.
                    # Weak references avoid retaining old screens and dialogue.
                    waiters[object_id]=(weakref.ref(obj),text,args,dict(kwargs),missing,getattr(obj,"text",None))
                    if len(waiters)>512:waiters.popitem(last=False)
                except TypeError:pass
            return result
        text_cls.set_text=set_text
        if late_supported and callable(getattr(text_cls,"render",None)):
            native_render=text_cls.render
            def render(obj,width,height,st,at):
                # Original native renderer still runs with its original
                # offsets, layout, typing callbacks and event state.
                base=native_render(obj,width,height,st,at)
                record=late_views.get(id(obj))
                if record is None or record[3] is None or not projection_valid(obj,record):return base
                try:
                    clone=record[3]
                    if clone.style is not obj.style:
                        clone.style=obj.style;clone.kill_layout()
                    surface=engine.display.render.render(clone,width,height,st,at)
                    w,h=surface.get_size()
                    if w>width or h>height:return base
                    if not record[4]:
                        record[4]=True
                        with client.lock:client.late_applied+=1
                    return surface
                except Exception:return base
            text_cls.render=render
        def refresh_pending():
            # Called by Ren'Py's periodic callback on the MAIN thread only.
            # Refresh the object using its real setter, not a global restart.
            now=CLOCK()
            if now-last_refresh[0]<.20 or not foreground():return
            last_refresh[0]=now
            # Presentation-only late projection. The native source text and
            # offsets remain untouched. Only the current active single-line
            # displayable can draw the separate, complete translated Text.
            for key,record in list(late_views.items()):
                obj=record[0]()
                if obj is None:
                    late_views.pop(key,None);continue
                if record[3] is None and projection_valid(obj,record):
                    with client.lock:target=client.cache.get(record[1])
                    if plain_projection(target) and prepared_pair(record[1],target):
                        try:
                            clone=native_literal_text(text_cls,target,slow=False,substitute=False)
                            clone.style=obj.style
                            record[3]=clone
                            engine.display.render.redraw(obj,0)
                        except Exception:pass
            for _ in range(min(64,len(waiters))):
                try:key,record=waiters.popitem(last=False)
                except KeyError:break
                ref,source,args,kwargs,missing,snapshot=record
                obj=ref()
                if (obj is None or getattr(obj,"locked",False) or getattr(obj,"text",None) is not snapshot
                        or offset_sensitive(obj) or dialogue_value(source)):continue
                if any(client.ready(s) for s in missing):
                    try:
                        set_text(obj,source,*args,**kwargs)
                        # Native set_text can skip scheduling a redraw when
                        # its dirty flag is already set. A changed live text
                        # still needs its own render cache invalidated.
                        if getattr(obj,"text",None) is not snapshot:
                            redraw=getattr(getattr(getattr(engine,"display",None),"render",None),"redraw",None)
                            if callable(redraw):redraw(obj,0)
                    except Exception:pass
                elif any(client.waiting(s) for s in missing):
                    waiters[key]=record
        if live_client and hasattr(config,"periodic_callbacks"):
            config.periodic_callbacks.append(refresh_pending)
        elif live_client and hasattr(config,"periodic_callback"):
            old_periodic=config.periodic_callback
            def periodic():
                if old_periodic:old_periodic()
                refresh_pending()
            config.periodic_callback=periodic
    complete=True
    if live_client:client.start_progress()
    report={}
    try:
        for text in inventory(engine,report):client.enqueue(text)
        complete=not report.get("partial",False)
    except Exception:
        complete=False
        if hasattr(client,"note"):client.note("IA_RENPY_INVENTARIO_PARCIAL")
    if live_client:
        client.scan_report=report
        client.finish_inventory(complete)
        client.set_initial(first_scene_texts(engine))
        client.hud=install_hud(engine,client)
        client.publish_progress()
    client.start_prefetch()
    if atexit is not None:atexit.register(client.close)
    return client
