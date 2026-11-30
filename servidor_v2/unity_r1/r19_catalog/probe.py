"""Real publisher catalogue + actual verified offline OPUS; no game execution."""
import argparse,json,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r8","r14"):sys.path.insert(0,str(HERE.parent/part))
from player import digest
from release_probe import download,extract
from unity_runtime import NeuralClient
from loose_catalog import PUBLISHED_PINS,DEST,read_table
from extended import prepare,make_plan,publish,restore,RULES,normalize
class Counted:
    def __init__(self,engine):self.inner=NeuralClient(engine);self.calls=0
    def infer(self,lang,text):
        if "%" in text or "{ia_dfu_" in text:raise RuntimeError("UNITY_R19_MACRO_REACHED_MODEL")
        self.calls+=1;return self.inner.infer(lang,text)
def inventory(root):
    return {p.relative_to(root).as_posix():digest(p) for p in root.rglob("*") if p.is_file() and "IA Traductora" not in p.relative_to(root).parts}
def main():
    p=argparse.ArgumentParser();p.add_argument("--engine",required=True,type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="unity-r19-catalog-") as d:
        root=Path(d);archive=download("x64",root/"release.zip")
        exe=extract(archive,"x64",root/"player");pins=dict(PUBLISHED_PINS["x64"]);before=inventory(exe.parent)
        client=Counted(a.engine);model="r19-dfu-catalog-v1-"+digest(a.engine/"models/opus_en_es/model.bin")
        candidates={}
        rows,fail=prepare(exe,pins,client,model,lambda key,answer:candidates.__setitem__(key,answer))
        for key in RULES:
            print("UNITY_R19_CATALOG_CASE "+json.dumps({"key":key,"surface":RULES[key][0],"answer":rows.get(key),"rejected_candidate":candidates.get(key) if key in fail else None,"failure":fail.get(key)},ensure_ascii=True),flush=True)
        print("UNITY_R19_CATALOG_SUMMARY "+json.dumps({"accepted":len(rows),"total":len(RULES),"failed":fail,"neural_calls":client.calls}),flush=True)
        if fail:raise RuntimeError("UNITY_R19_EXPANDED_CATALOG_HOLD")
        calls=client.calls
        if prepare(exe,pins,client,model)!=(rows,{}) or calls!=client.calls:raise RuntimeError("UNITY_R19_CACHE_REOPEN")
        plan=make_plan(exe,pins,rows)
        if publish(exe,plan)!="installed" or read_table(exe.parent/DEST)!=rows:raise RuntimeError("UNITY_R19_PUBLISH")
        if restore(exe,plan)!="restored" or inventory(exe.parent)!=before:raise RuntimeError("UNITY_R19_RESTORE")
        print("UNITY_R19_EXPANDED_CATALOG_PASS "+json.dumps({"rows":len(rows),"new_vs_r14":len(rows)-6,"neural_calls":calls,"reopen_calls":0,
              "macros_preserved":sum(bool(normalize(v)[1]) for v in rows.values()),"originals_unchanged":True,"game_executed":False}),flush=True)
if __name__=="__main__":main()
