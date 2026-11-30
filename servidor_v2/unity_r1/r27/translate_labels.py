"""Actual integrated OPUS model on only the approved public UI label data."""
import argparse,hashlib,json,os,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r8","r2"):sys.path.insert(0,str(HERE.parent/part))
from unity_runtime import NeuralClient
from unity_pipeline import Queue,valid
from segmented_queue import run_slice
from player import digest
import labels

class Counted:
    def __init__(self,client):self.client=client;self.calls=0
    def infer(self,lang,text):
        self.calls+=1
        return self.client.infer(lang,text)

def prepare(root,doc,client,model):
    q=Queue(root)
    try:
        ids=[q.enqueue(json.dumps(["r27-ui",row["table"],row["id"]],separators=(",",":")),
            "en",row["source"],model=model,priority=0) for row in doc["labels"]]
        for _ in range(100):
            if run_slice(q,client,model=model)=="idle":break
        results=[]
        for row,i in zip(doc["labels"],ids):
            value=q.get(i)
            if value is None or not valid(row["source"],value):raise ValueError("neural-label-hold:"+row["source"])
            results.append({**row,"answer":labels.answer(row,value)})
        return results
    finally:q.close()

def main():
    a=argparse.ArgumentParser()
    for name in ("engine","discovery","out"):a.add_argument("--"+name,required=True,type=Path)
    v=a.parse_args()
    doc=labels.validate_discovery(labels.read(v.discovery),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
    model=digest(v.engine/"models/opus_en_es/model.bin")
    client=Counted(NeuralClient(v.engine))
    with tempfile.TemporaryDirectory(prefix="unity-r27-opus-") as d:
        root=Path(d)
        rows=prepare(root,doc,client,"r27-labels-"+model)
        calls=client.calls
        if calls<=0 or prepare(root,doc,client,"r27-labels-"+model)!=rows or client.calls!=calls:
            raise ValueError("neural-cache-reopen")
        plan={"schema":labels.PLAN_SCHEMA,"discovery_sha256":labels.sha(labels.encode(doc)),
            "model_sha256":model,"rows":rows,"neural_calls":calls,"cache_reopen_calls":0}
        labels.validate_plan(plan,doc);labels.write(v.out,plan)
        print("UNITY_R27_OPUS_LABELS "+json.dumps({"accepted":len(rows),"neural_calls":calls,
            "cache_reopen_calls":0,"labels":[{"source":r["source"],"answer":r["answer"]} for r in rows]},ensure_ascii=True),flush=True)
if __name__=="__main__":main()
