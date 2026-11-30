"""Real OPUS + actual public game catalogue. No third-party binary executes."""
import argparse,json,sys,tempfile,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
for folder in ("r8","r5","r2"):sys.path.insert(0,str(HERE.parent/folder))
from unity_runtime import NeuralClient
from release_probe import download,extract,CATALOG,GAME_ASSEMBLY
from loose_catalog import prepare,publish,restore,read_table,DEST,SELECTED
from player import digest
from opus_source import REQUIRED

ANCHORS={"saveGame":r"guard|salv","loadGame":r"carg","gameSaved":r"guard|salv","gameLoaded":r"carg",
    "youHaveNoArrows":r"flecha","thingJustDied":r"muri|morir|fallec"}
class Counted:
    def __init__(self,engine):self.inner=NeuralClient(engine);self.calls=0
    def infer(self,lang,text):self.calls+=1;return self.inner.infer(lang,text)
def run(engine,player):
    # player is produced only by the pinned release downloader in this QA.
    pins={"exe":digest(player),"assembly":digest(player.parent/GAME_ASSEMBLY),"catalog":digest(player.parent/CATALOG)}
    before={p.relative_to(player.parent).as_posix():digest(p) for p in player.parent.rglob("*") if p.is_file()}
    client=Counted(engine)
    model="r14-dfu-"+digest(engine/"models/opus_en_es/model.bin")
    plan=prepare(player,pins,client,model)
    for key in SELECTED:
        if not re.search(ANCHORS[key],plan["rows"][key],re.I):raise RuntimeError("UNITY_R14_CATALOG_SEMANTIC_HOLD:"+key)
    calls=client.calls
    if prepare(player,pins,client,model)!=plan or client.calls!=calls:raise RuntimeError("UNITY_R14_CACHE_REUSE")
    if publish(player,plan)!="installed" or read_table(player.parent/DEST)!=plan["rows"]:raise RuntimeError("UNITY_R14_PUBLISH")
    if restore(player,plan)!="restored":raise RuntimeError("UNITY_R14_RESTORE")
    if {p.relative_to(player.parent).as_posix():digest(p) for p in player.parent.rglob("*") if p.is_file() and "IA Traductora" not in p.parts}!=before:
        raise RuntimeError("UNITY_R14_ORIGINAL_CHANGED")
    print("UNITY_R14_REAL_CATALOG_PASS",json.dumps({"rows":len(plan["rows"]),"neural_calls":calls,"reopen_calls":0,"native_file_added_and_restored":True,"originals_unchanged":True,"game_executed":False}),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",type=Path,required=True);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="unity-r14-real-") as d:
        root=Path(d);archive=download("x64",root/"release.zip");exe=extract(archive,"x64",root/"player");run(a.engine,exe)
