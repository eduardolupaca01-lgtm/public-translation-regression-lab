"""Expand real-player identification without retesting the 20 R19 samples.
Only bounded metadata extraction of pinned public laboratory releases.
No player execution, code modification or claim of translation.
"""
import argparse,json,re,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r19"))
import real_matrix as r19
MANIFEST=HERE/"remaining_matrix.json"

def load():
    doc=json.loads(MANIFEST.read_text(encoding="utf8"))
    if doc["manifest_git_blob"]!="435dcdc1ad4d55f7987be13cdb0e44be24dd4cc5" or doc["prior_samples"]!=20:
        raise ValueError("manifest-provenance")
    rows=doc["samples"];old=r19.load_manifest()
    seen={(x["version"],x["variant"]) for x in old}
    if len(rows)!=44 or len(seen)!=20:raise ValueError("matrix-count")
    for x in rows:
        if set(x)!={"engine","version","variant","asset","size","sha256","arch","backend"}:raise ValueError("matrix-fields")
        ident=(x["version"],x["variant"])
        if ident in seen or x["engine"]!="unity" or x["arch"] not in ("x86","x64") or x["backend"] not in ("mono","il2cpp"):
            raise ValueError("matrix-identity")
        if not re.fullmatch(r"win-"+x["arch"]+"-"+x["backend"]+r"-(legacy|bdwgc|release|master)",x["variant"]):raise ValueError("matrix-variant")
        if not re.fullmatch(r"\d{1,4}\.\d{1,2}\.\d{1,4}f\d+",x["version"]):raise ValueError("matrix-version")
        expected=r19.ALLOWED_PREFIX+"unity-"+x["version"]+"/unity-"+x["version"]+"-"+x["variant"]+".zip"
        if x["asset"]!=expected or not 0<x["size"]<=r19.MAX_ARCHIVE or not re.fullmatch(r"[a-f0-9]{64}",x["sha256"]):raise ValueError("matrix-pin")
        seen.add(ident)
    return rows

def report(shard,output):
    rows=load()[shard*4:(shard+1)*4];reports=[]
    for row in rows:
        with tempfile.TemporaryDirectory(prefix="unity-r23-matrix-") as d:
            root=Path(d);archive=root/"release.zip"
            try:
                r19.download(row,archive)
                result=r19.examine(archive,root/"metadata",row)
            except Exception as e:
                result={"expected_version":row["version"],"variant":row["variant"],"pass":False,"error":type(e).__name__+":"+str(e)[:160]}
            reports.append(result)
    summary={"schema":"unity-r23-detection-v1","shard":shard,"cases":reports,"passed":sum(r["pass"] for r in reports),"total":len(rows),"native_translation_certified":False}
    output.write_text(json.dumps(summary,indent=2),encoding="utf8")
    print("UNITY_R23_MATRIX "+json.dumps(summary,sort_keys=True),flush=True)
    if len(rows)!=4 or summary["passed"]!=4:raise RuntimeError("UNITY_R23_MATRIX_HOLD")

def main():
    a=argparse.ArgumentParser();a.add_argument("--shard",type=int,choices=range(11),required=True);a.add_argument("--out",type=Path,required=True)
    v=a.parse_args();report(v.shard,v.out)

if __name__=="__main__":main()
