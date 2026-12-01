"""R35 diagnostic classification on all 64 pinned public release layouts."""
import argparse,json,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r8","r19","r23"):
    sys.path.insert(0,str(HERE.parent/part))
import real_matrix as old
import remaining_matrix as rest
from player import digest,ordinary
from r35_family import diagnose

def rows():
    result=old.load_manifest()+rest.load()
    if len(result)!=64 or len({(x["version"],x["variant"]) for x in result})!=64:
        raise ValueError("r35-matrix-scope")
    return result
def snapshot(root):
    return {x.relative_to(root).as_posix():digest(x) for x in root.rglob("*") if ordinary(x)}
def one(row,root):
    archive=root/"publisher.zip";old.download(row,archive)
    metadata=root/"metadata";base=old.examine(archive,metadata,row)
    if base["pass"] is not True:raise ValueError("r35-publisher-identity")
    candidates=[x for x in metadata.glob("*.exe") if ordinary(x.parent/(x.stem+"_Data"),True)]
    if len(candidates)!=1:raise ValueError("r35-player-identity")
    before=snapshot(metadata);d=diagnose(candidates[0])
    if (d["version"],d["arch"],d["backend"])!=(row["version"],row["arch"],row["backend"]) or d["route"]!="diagnostic-only":
        raise ValueError("r35-diagnosis-identity")
    if d["automatic_game_patch_enabled"] or d["owner_sidecar_install_enabled"] or d["native_render_certified"] or snapshot(metadata)!=before:
        raise ValueError("r35-read-only")
    return {"version":row["version"],"variant":row["variant"],"backend":row["backend"],
            "arch":row["arch"],"archive_sha256":row["sha256"],"group":d["group"],
            "family":d["family"],"route":d["route"],"candidate_surfaces":d["candidate_surfaces"],
            "metadata_only":True,"originals_unchanged":True,"native_translation_certified":False,"pass":True}
def shard(index,out):
    reports=[]
    for row in rows()[index*8:(index+1)*8]:
        try:
            with tempfile.TemporaryDirectory(prefix="r35-family-") as d:result=one(row,Path(d))
        except Exception as e:
            result={"version":row["version"],"variant":row["variant"],"pass":False,
                    "failure":type(e).__name__+":"+str(e)[:160]}
        reports.append(result);print("UNITY_R35_FAMILY "+json.dumps(result,ensure_ascii=True),flush=True)
    report={"schema":"unity-r35-family-shard-v1","shard":index,"cases":reports,
            "pass":len(reports)==8 and all(v["pass"] for v in reports)}
    out.write_text(json.dumps(report,indent=2),encoding="utf8")
    if not report["pass"]:raise RuntimeError("r35-matrix-held")
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--shard",type=int,choices=range(8),required=True)
    a.add_argument("--out",type=Path,required=True);v=a.parse_args();shard(v.shard,v.out)
