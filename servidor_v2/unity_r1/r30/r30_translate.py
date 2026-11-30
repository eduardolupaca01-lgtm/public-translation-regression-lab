"""Use genuine Servidor OPUS, preserving segments and game-local SQLite.
Only authored public display rows; runtime values never enter this corpus."""
import argparse,json,tempfile
from pathlib import Path
import r30_assets as a
from unity_runtime import NeuralClient
from unity_pipeline import Queue
from segmented_queue import run_slice
from player import digest

class Counted:
    def __init__(self,client):self.client=client;self.calls=0
    def infer(self,lang,text):
        self.calls+=1
        return self.client.infer(lang,text)

def prepare(root,doc,client,model):
    q=Queue(root);order=[]
    try:
        ids=[]
        for row in reversed(doc["rows"]):
            # Enqueue speculative inventory first, but the worker must service
            # the currently requested modal and next-scene work before it.
            context=json.dumps(["r30-surface",row["table"],row["id"]],separators=(",",":"))
            ids.append((row,q.enqueue(context,"en",row["source"],model=model,priority=row["priority"])))
        for _ in range(120):
            next_row=q.db.execute("SELECT priority FROM queue WHERE state='pending' AND model=? ORDER BY priority,attempts,id LIMIT 1",(model,)).fetchone()
            result=run_slice(q,client,model=model)
            if result=="idle":break
            if next_row is not None:order.append(next_row[0])
        results=[]
        for row,ident in reversed(ids):
            answer=q.get(ident)
            results.append({**row,"answer":a.check_answer(row,answer)})
        return results,order
    finally:q.close()

def main():
    p=argparse.ArgumentParser()
    for key in ("engine","discovery","baseline","out"):p.add_argument("--"+key,type=Path,required=True)
    v=p.parse_args()
    baseline=a.labels.read(v.baseline);doc=a.validate_doc(a.labels.read(v.discovery),baseline)
    model=digest(v.engine/"models/opus_en_es/model.bin")
    if model!=baseline["model_sha256"]:raise ValueError("r30-model-drift")
    client=Counted(NeuralClient(v.engine))
    with tempfile.TemporaryDirectory(prefix="r30-opus-") as d:
        root=Path(d)
        rows,order=prepare(root,doc,client,"r30-surfaces-"+model)
        calls=client.calls
        repeat,again=prepare(root,doc,client,"r30-surfaces-"+model)
        if repeat!=rows or again or client.calls!=calls:raise ValueError("r30-cache-reopen")
        plan={"schema":a.PLAN,"discovery_sha256":a.labels.sha(a.labels.encode(doc)),
              "model_sha256":model,"rows":rows,"neural_calls":calls,"cache_reopen_calls":0,"priority_order":order}
        a.validate_plan(plan,doc,baseline);a.labels.write(v.out,plan)
        print("UNITY_R30_OPUS "+json.dumps({"rows":len(rows),"calls":calls,"reopen_calls":0,"priority_order":order}),flush=True)
if __name__=="__main__":main()
