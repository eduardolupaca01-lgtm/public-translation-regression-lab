"""Owned Unity presentation mailbox, loopback only. The host supplies the
already-authorized OPUS client; no foreign process launch or global cache.
"""
import hmac,json,re,secrets,sys,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r2"))
from unity_pipeline import Queue
from segmented_queue import run_slice,count_context

KEY=re.compile(r"[0-9a-f]{64}\Z")
class Bridge:
    def __init__(self,game_root,client,model_identity,preparation=None):
        if not isinstance(model_identity,str) or not model_identity or len(model_identity)>128:raise ValueError("model")
        self.root=Path(game_root);self.client=client;self.model=model_identity
        self.token=secrets.token_hex(32);self.stop=threading.Event()
        self.wake=threading.Event();self.failed=threading.Event()
        self.server=None;self.http=None;self.worker=None
        self.preparation=preparation
        q=Queue(self.root);q.close()
    def _read(self,key):
        q=Queue(self.root)
        try:
            row=q.db.execute("SELECT state,source,lang,context FROM queue WHERE id=? AND model=?",(key,self.model)).fetchone()
            if row is None:return {"id":key,"state":"unknown"}
            policy=count_context(row[1],row[2])
            if policy:
                try:context=json.loads(row[3])
                except ValueError:context=None
                if not isinstance(context,list) or len(context)!=3 or context[2]!=policy:
                    return {"id":key,"state":"unknown"}
            state=row[0];result={"id":key,"state":state}
            if state=="done":
                answer=q.get(key)
                if answer is None:result["state"]="rejected"
                else:result["translated"]=answer
            return result
        finally:q.close()
    def request(self,body):
        if not isinstance(body,dict) or set(body)!={"context","line_id","language","source","priority"}:raise ValueError("shape")
        ctx,id,lang,text,priority=(body[k] for k in ("context","line_id","language","source","priority"))
        if not all(isinstance(s,str) and 0<len(s)<=512 and "\0" not in s for s in (ctx,id)) or not isinstance(text,str) or not 0<len(text)<=100000:
            raise ValueError("line")
        if type(priority) is not int or not 0<=priority<=2:raise ValueError("priority")
        q=Queue(self.root)
        policy=count_context(text,lang)
        if self.preparation is not None:
            allow=getattr(self.preparation,"allow_request",None)
            if callable(allow) and not allow(ctx,id,lang,text):
                raise ValueError("not-prepared")
        # Namespace only affected templates; keep all other completed entries
        # and older bytes intact, but do not expose a stale contextless result.
        identity=[ctx,id]+([policy] if policy else [])
        try:key=q.enqueue(json.dumps(identity,ensure_ascii=False,separators=(",",":")),lang,text,self.model,priority)
        finally:q.close()
        self.wake.set()
        return self._read(key)
    def result(self,body):
        if not isinstance(body,dict) or set(body)!={"id"} or not isinstance(body["id"],str) or not KEY.fullmatch(body["id"]):raise ValueError("id")
        return self._read(body["id"])
    def status(self):
        q=Queue(self.root)
        try:
            result={"schema":"ia-unity-mailbox-v1","active":not self.stop.is_set() and not self.failed.is_set(),"counts":dict(q.db.execute("SELECT state,count(*) FROM queue WHERE model=? GROUP BY state",(self.model,)))}
            if self.preparation is not None:result["preparation"]=self.preparation.snapshot()
            return result
        finally:q.close()
    def skip_preparation(self):
        if self.preparation is None:raise ValueError("preparation-unavailable")
        return self.preparation.skip()
    def _work(self):
        q=None
        try:
            q=Queue(self.root)
            while not self.stop.is_set():
                state=run_slice(q,self.client,model=self.model)
                if self.preparation is not None:self.preparation.refresh(q)
                if state=="idle":self.wake.wait(.1);self.wake.clear()
                elif state=="retry":self.stop.wait(.25)
        except Exception:
            self.failed.set() # no user paths, source text or secrets in diagnostics
            if self.preparation is not None:
                try:self.preparation.fail()
                except Exception:pass
        finally:
            if q is not None:q.close()
    def start(self):
        if self.server is not None or self.stop.is_set():raise RuntimeError("already-started")
        bridge=self
        class Handler(BaseHTTPRequestHandler):
            timeout=5
            def log_message(self,*_):pass
            def send(self,status,data):
                raw=json.dumps(data,ensure_ascii=False,separators=(",",":")).encode("utf8")
                self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8")
                self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
            def allowed(self):
                # A browser Origin is never a native client.
                return self.headers.get("Origin") is None and hmac.compare_digest(self.headers.get("X-IA-Token","").encode("utf8"),bridge.token.encode("ascii"))
            def do_GET(self):
                if not self.allowed():return self.send(403,{"error":"forbidden"})
                if self.path!="/v1/status":return self.send(404,{"error":"route"})
                return self.send(200,bridge.status())
            def do_POST(self):
                if not self.allowed():return self.send(403,{"error":"forbidden"})
                if self.path not in ("/v1/request","/v1/result","/v1/preparation/skip"):return self.send(404,{"error":"route"})
                if self.path=="/v1/preparation/skip" and bridge.preparation is None:return self.send(404,{"error":"route"})
                if self.headers.get("Transfer-Encoding") is not None:return self.send(400,{"error":"request"})
                try:
                    length=int(self.headers.get("Content-Length","0"))
                    if not 0<length<=1024*1024:raise ValueError("size")
                    raw=self.rfile.read(length)
                    if len(raw)!=length:raise ValueError("size")
                    body=json.loads(raw)
                    if bridge.failed.is_set() or bridge.stop.is_set():return self.send(503,{"error":"worker-unavailable"})
                    if self.path=="/v1/request":response=bridge.request(body)
                    elif self.path=="/v1/result":response=bridge.result(body)
                    else:
                        if body!={}:raise ValueError("shape")
                        response=bridge.skip_preparation()
                    self.send(200,response)
                except (ValueError,TypeError,UnicodeError):self.send(400,{"error":"invalid-request"})
                except Exception:self.send(503,{"error":"mailbox-unavailable"})
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.daemon_threads=False
        self.worker=threading.Thread(target=self._work,name="unity-queue-worker",daemon=True);self.worker.start()
        self.http=threading.Thread(target=self.server.serve_forever,name="unity-loopback",daemon=True);self.http.start()
        return self.server.server_port
    def close(self,timeout=15):
        self.stop.set();self.wake.set()
        if self.server is not None:
            self.server.shutdown();self.server.server_close();self.http.join(timeout)
        if self.worker is not None:
            self.worker.join(timeout)
            if self.worker.is_alive():raise RuntimeError("UNITY_WORKER_DRAIN_TIMEOUT")
        if self.http is not None and self.http.is_alive():raise RuntimeError("UNITY_HTTP_DRAIN_TIMEOUT")
