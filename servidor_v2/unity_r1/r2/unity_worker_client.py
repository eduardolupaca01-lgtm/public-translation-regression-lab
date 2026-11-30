"""Connect R2's durable queue to the existing authorized loopback worker.
No startup of foreign executables, credentials or model downloads.
"""
import json, urllib.error, urllib.request
from unity_pipeline import valid, translate_complete

class PermanentError(Exception): pass
class TemporaryError(Exception): pass
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class WorkerClient:
    def __init__(self,port,token,timeout=3):
        if type(port) is not int or not 1024<=port<=65535 or not isinstance(token,str) or not token or len(token)>256 or any(c in token for c in "\r\n"):
            raise ValueError("worker-session")
        self.port=port;self.token=token;self.timeout=timeout
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def infer(self,lang,source):
        if lang not in ("en","ja") or not 0<len(source)<=1800:raise PermanentError("invalid-text")
        body=json.dumps({"source":lang,"target":"es","text":source},ensure_ascii=False).encode("utf8")
        if len(body)>8192:raise PermanentError("request-too-large")
        request=urllib.request.Request("http://127.0.0.1:%d/translate"%self.port,data=body,
            headers={"X-IA-Token":self.token,"Content-Type":"application/json"})
        try:
            with self.opener.open(request,timeout=self.timeout) as response:
                raw=response.read(65537)
        except urllib.error.HTTPError as exc:
            if exc.code in (408,429,500,502,503,504):raise TemporaryError("worker-temporary") from None
            raise PermanentError("worker-rejected") from None
        except (urllib.error.URLError,TimeoutError,OSError):
            raise TemporaryError("worker-unavailable") from None
        if len(raw)>65536:raise PermanentError("response-too-large")
        try:result=json.loads(raw)
        except (ValueError,UnicodeError):raise PermanentError("invalid-response") from None
        if not isinstance(result,dict) or result.get("source")!=lang or result.get("target")!="es" or not isinstance(result.get("translated"),str):
            raise PermanentError("invalid-response")
        return result["translated"]

def run_one(queue,client,model=None):
    """One claimed source at a time, allowing foreground priority between sources."""
    claimed=queue.claim(1,lease_seconds=300,model=model)
    if not claimed:return "idle"
    key,lease,lang,source,_=claimed[0]
    try:
        answer=translate_complete(source,lang,client.infer)
        if not queue.complete(key,lease,answer):
            queue.fail(key,lease,"stale-or-invalid")
            return "not-committed"
        return "done"
    except TemporaryError:
        queue.fail(key,lease,"worker-temporary",retry=True);return "retry"
    except (PermanentError,ValueError):
        queue.fail(key,lease,"invalid-or-incomplete",retry=False);return "rejected"
