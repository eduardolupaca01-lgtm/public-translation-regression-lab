"""Authorized existing OPUS payload, independent cache reopening."""
import argparse,json,tempfile
from pathlib import Path
import plan as p
import quest_extension as mono
import inventory_extension as il
from pilot import verified_client,MODEL_PIN
class Counted:
    def __init__(self,client):self.client=client;self.calls=0
    def infer(self,lang,text):
        self.calls+=1;return self.client.infer(lang,text)
def main():
    a=argparse.ArgumentParser()
    for name in ("source","discovery","out"):a.add_argument("--"+name,type=Path,required=True)
    v=a.parse_args();doc=p.discovery(p.read(v.discovery))
    mono.validate_rows(doc["mono"]);il.validate_rows(doc["il2cpp"])
    with verified_client(v.source) as (client,model):
        if model!="r15-file-"+MODEL_PIN:raise ValueError("r34-model-pin")
        counted=Counted(client)
        with tempfile.TemporaryDirectory(prefix="r34-neural-") as d:
            root=Path(d);q=root/"mono";q.mkdir();i=root/"il2cpp";i.mkdir()
            first=mono.translate(q,doc["mono"],counted,model);mc=counted.calls
            second=il.translate(i,doc["il2cpp"],counted,model);ic=counted.calls-mc
            total=counted.calls
            if mono.translate(q,doc["mono"],counted,model)!=first or il.translate(i,doc["il2cpp"],counted,model)!=second or counted.calls!=total:
                raise ValueError("r34-cache-reopen")
    plan=p.translated(doc,{"schema":"unity-r34-opus-v1","discovery_sha256":p.sha(doc),"model":model,
        "mono":first,"il2cpp":second,"neural_calls":{"mono":mc,"il2cpp":ic},"cache_reopen_calls":0})
    p.write(v.out,plan);print("UNITY_R34_OPUS "+json.dumps({"mono_calls":mc,"il2cpp_calls":ic,"cache_reopen_calls":0}),flush=True)
if __name__=="__main__":main()
