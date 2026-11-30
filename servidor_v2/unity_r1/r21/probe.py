"""Real OPUS translates selected complete tutorial messages from the pinned
publisher archive, with independent control/reflow/restore checks."""
import argparse,json,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r8","r14"):sys.path.insert(0,str(HERE.parent/part))
from release_probe import download,extract
from unity_runtime import NeuralClient
from player import digest
import quest_locale as q
class Counted:
    def __init__(self,engine):self.inner=NeuralClient(engine);self.calls=0
    def infer(self,lang,text):
        if "{ia_quest_" in text:raise RuntimeError("synthetic-marker-reached-model")
        self.calls+=1;return self.inner.infer(lang,text)
def main():
    p=argparse.ArgumentParser();p.add_argument("--engine",required=True,type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="unity-r21-quest-") as d:
        root=Path(d);archive=download("x64",root/"release.zip");exe=extract(archive,"x64",root/"player");game=exe.parent
        raw=q.archive_quest(archive);src=game/q.SUFFIX;src.parent.mkdir(parents=True,exist_ok=True);src.write_bytes(raw)
        dst=game/q.DEST;dst.parent.mkdir(parents=True,exist_ok=True)
        before={p.relative_to(game).as_posix():digest(p) for p in game.rglob("*") if p.is_file()}
        client=Counted(a.engine);model="r21-quest-"+digest(a.engine/"models/opus_en_es/model.bin")
        candidates={}
        plan,fail=q.prepare(game,raw,client,model,lambda k,v:candidates.__setitem__(k,v))
        for k in q.RULES:
            print("UNITY_R21_QUEST_CASE "+json.dumps({"id":k,"paragraphs":len(candidates.get(k,[])),"answer":candidates.get(k),"failure":fail.get(str(k))},ensure_ascii=True),flush=True)
        print("UNITY_R21_QUEST_SUMMARY "+json.dumps({"accepted":len(plan["messages"]),"total":len(q.RULES),"failed":fail,"inferences":client.calls}),flush=True)
        if fail:raise RuntimeError("UNITY_R21_QUEST_QUALITY_HOLD")
        calls=client.calls
        if q.prepare(game,raw,client,model)!=(plan,{}) or client.calls!=calls:raise RuntimeError("UNITY_R21_QUEST_CACHE")
        if q.publish(game,raw,plan)!="installed" or dst.read_bytes()!=q.render(raw,plan):raise RuntimeError("UNITY_R21_QUEST_PUBLISH")
        if q.restore(game,raw,plan)!="restored":raise RuntimeError("UNITY_R21_QUEST_RESTORE")
        after={p.relative_to(game).as_posix():digest(p) for p in game.rglob("*") if p.is_file() and "IA Traductora" not in p.relative_to(game).parts}
        if before!=after:raise RuntimeError("UNITY_R21_QUEST_ORIGINAL_CHANGED")
        print("UNITY_R21_REAL_QUEST_PASS "+json.dumps({"messages":len(q.RULES),"paragraphs":sum(len(v) for v in plan["messages"].values()),"neural_calls":calls,"reopen_calls":0,"originals_unchanged":True,"logic_written":False,"native_dialogue_rendered":False}),flush=True)
if __name__=="__main__":main()
