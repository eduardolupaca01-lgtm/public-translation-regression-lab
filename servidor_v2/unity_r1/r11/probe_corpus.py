"""Genuine OPUS through the actual R11 authenticated Unity mailbox.
All test texts are the neutral fixtures in corpus.py, never game/user data.
"""
import argparse,json,re,sys,tempfile,time,urllib.request,sqlite3,contextlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
for folder in ("r8","r5","r2"):
    sys.path.insert(0,str(HERE.parent/folder))
from unity_runtime import NeuralClient
from unity_bridge import Bridge
from unity_pipeline import valid
from corpus import CASES,semantic

class Counted:
    def __init__(self,engine):self.inner=NeuralClient(engine);self.calls=0
    def infer(self,lang,text):
        self.calls+=1
        return self.inner.infer(lang,text)
def post(port,token,route,body):
    req=urllib.request.Request("http://127.0.0.1:%d%s"%(port,route),
        data=json.dumps(body,ensure_ascii=False).encode(),headers={"X-IA-Token":token,"Content-Type":"application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=20) as response:
        return json.load(response)
def request(port,b,case):
    return post(port,b.token,"/v1/request",{"context":case.surface,"line_id":case.key,"language":case.lang,"source":case.source,"priority":0})
def wait(port,b,key):
    end=time.monotonic()+180
    while time.monotonic()<end:
        answer=post(port,b.token,"/v1/result",{"id":key})
        if answer["state"] in ("done","rejected"):return answer
        time.sleep(.08)
    raise RuntimeError("UNITY_R11_CORPUS_TIMEOUT")
def probe(engine):
    client=Counted(engine)
    passed=[];failed=[]
    with tempfile.TemporaryDirectory(prefix="unity-r11-corpus-") as d:
        root=Path(d);save=root/"original.dat";save.write_bytes(b"unchanged")
        b=Bridge(root,client,"r11-genuine-verified")
        try:
            port=b.start()
            for case in CASES:
                item=request(port,b,case)
                item=wait(port,b,item["id"])
                out=item.get("translated")
                ok=item["state"]=="done" and valid(case.source,out) and semantic(case,out)
                # Print only synthetic test text and its real output, never tokens/paths.
                record={"id":case.key,"surface":case.surface,"language":case.lang,"state":item["state"],"semantic":bool(ok),"answer":out}
                print("UNITY_R11_CASE "+json.dumps(record,ensure_ascii=True,separators=(",",":")),flush=True)
                (passed if ok else failed).append(case)
        finally:b.close(timeout=90)
        calls=client.calls
        b=Bridge(root,client,"r11-genuine-verified")
        try:
            port=b.start()
            for case in passed:
                item=request(port,b,case)
                if item["state"]!="done" or not semantic(case,item.get("translated")):
                    raise RuntimeError("UNITY_R11_REOPEN_MISSING")
            if client.calls!=calls or save.read_bytes()!=b"unchanged":raise RuntimeError("UNITY_R11_REOPEN_MUTATED")
        finally:b.close(timeout=90)
        with contextlib.closing(sqlite3.connect(root/"IA Traductora"/".local"/"Unity"/"unity-r2.sqlite3")) as db:
            if db.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise RuntimeError("UNITY_R11_CACHE_CORRUPT")
        print("UNITY_R11_CORPUS_SUMMARY "+json.dumps({"passed":len(passed),"failed":len(failed),"total":len(CASES),"actual_inference_calls":calls,
          "english":sum(c.lang=="en" for c in passed),"japanese":sum(c.lang=="ja" for c in passed),"reopen_inference_calls":0,"failed_ids":[c.key for c in failed]}),flush=True)
    if failed:raise RuntimeError("UNITY_R11_CORPUS_SEMANTIC_HOLD")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",type=Path,required=True);probe(p.parse_args().engine)
