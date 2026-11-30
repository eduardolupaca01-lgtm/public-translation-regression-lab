"""Real OPUS verifies R12's template path through the R11 production mailbox."""
import argparse,json,sys,tempfile,contextlib,sqlite3
from pathlib import Path
HERE=Path(__file__).resolve().parent
for folder in ("r11","r8","r5","r2"):
    sys.path.insert(0,str(HERE.parent/folder))
from probe_corpus import Counted,request,wait
from unity_bridge import Bridge
from unity_pipeline import valid
from template_cases import CASES,semantic

class Audited(Counted):
    def infer(self,lang,text):
        if "{" in text or "}" in text:raise RuntimeError("UNITY_R12_VARIABLE_REACHED_OPUS")
        return super().infer(lang,text)

def probe(engine):
    client=Audited(engine);passed=[];failed=[]
    with tempfile.TemporaryDirectory(prefix="unity-r12-templates-") as d:
        root=Path(d);original=root/"save.dat";original.write_bytes(b"original")
        bridge=Bridge(root,client,"r12-authored-template-opus")
        try:
            port=bridge.start()
            for case in CASES:
                response=request(port,bridge,case);response=wait(port,bridge,response["id"])
                answer=response.get("translated")
                ok=response["state"]=="done" and valid(case.source,answer) and semantic(case,answer)
                (passed if ok else failed).append(case)
                print("UNITY_R12_TEMPLATE "+json.dumps({"id":case.key,"state":response["state"],"semantic":ok,"answer":answer},ensure_ascii=True),flush=True)
        finally:bridge.close(timeout=90)
        calls=client.calls
        bridge=Bridge(root,client,"r12-authored-template-opus")
        try:
            port=bridge.start()
            for case in passed:
                result=request(port,bridge,case)
                if result["state"]!="done" or not semantic(case,result.get("translated")):raise RuntimeError("UNITY_R12_REOPEN")
            if client.calls!=calls:raise RuntimeError("UNITY_R12_REOPEN_INFERRED")
        finally:bridge.close(timeout=90)
        with contextlib.closing(sqlite3.connect(root/"IA Traductora"/".local"/"Unity"/"unity-r2.sqlite3")) as db:
            if db.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise RuntimeError("UNITY_R12_DB")
            expected={c.source for c in CASES}
            actual={row[0] for row in db.execute("SELECT source FROM queue")}
            if actual!=expected:raise RuntimeError("UNITY_R12_UNEXPECTED_QUEUE_TEXT")
        if original.read_bytes()!=b"original":raise RuntimeError("UNITY_R12_ORIGINAL")
        print("UNITY_R12_TEMPLATE_SUMMARY "+json.dumps({"passed":len(passed),"total":len(CASES),"failed_ids":[c.key for c in failed],"actual_inference_calls":calls,"reopen_inference_calls":0,"only_templates_in_memory":True}),flush=True)
    if failed:raise RuntimeError("UNITY_R12_TEMPLATE_QUALITY_HOLD")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",type=Path,required=True);probe(p.parse_args().engine)
