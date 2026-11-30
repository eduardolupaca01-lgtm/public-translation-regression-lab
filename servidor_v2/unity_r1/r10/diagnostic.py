"""R10 read-only diagnostic for the integrated Windows menu. No writes in game.
The native certification hold cannot be lifted by a local receipt or by flags.
"""
import argparse,json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for directory in ("r8","r5","r2"):
    sys.path.insert(0,str(HERE.parent/directory))
from player import inspect,ordinary,root_dir,SHA
from installer import verify_installed

REASONS={"no-player-data","unrecognized-or-mixed-il2cpp-metadata","mono-runtime-unverified",
         "no-unity-resource-marker","version-conflict","version-unverified","protected-launch-indicator",
         "architecture-not-targeted"}
def diagnostic(exe,approval=None,manifest=None):
    path=Path(exe).absolute()
    if bool(approval)!=bool(manifest) or (approval and (not SHA.fullmatch(approval) or not SHA.fullmatch(manifest))):
        raise ValueError("pins")
    info=inspect(path)
    root=root_dir(path.parent)
    receipt=root/"unity-translation-owner.json"
    side=root
    valid_side=True
    for part in ("IA Traductora",".local","Unity"):
        side=side/part
        if not ordinary(side,True):
            valid_side=False
            break
    runtime=valid_side and ordinary(side/"r8-runtime",True)
    cache=valid_side and ordinary(side/"unity-r2.sqlite3")
    runtime_state="present-unverified" if runtime else "absent"
    if approval and manifest:
        try:
            verify_installed(path,approval,manifest)
            runtime_state="verified"
        except (OSError,ValueError,RuntimeError):
            runtime_state="verification-failed"
    return {"schema":"ia-unity-r10-diagnostic-v1","slot":5,"arch":info["arch"],"backend":info["backend"],
        "version":info.get("version") or "unknown","steam":bool(info["steam"]),"route":info["route"],
        "reasons":[x for x in info["reasons"] if x in REASONS],"owner_receipt":ordinary(receipt),
        "runtime":runtime_state,"cache_present":bool(cache),"native_certified":False,
        "install_enabled":False,"release_hold":"IA_UNITY_R9_NATIVE_CERTIFICATION_PENDING"}
def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--exe",required=True,type=Path)
    p.add_argument("--approval-sha")
    p.add_argument("--manifest-sha")
    a=p.parse_args(argv)
    try:result=diagnostic(a.exe,a.approval_sha,a.manifest_sha)
    except Exception:
        # Deliberately no source path, traceback, credentials or original text.
        print("IA_UNITY_DIAGNOSTICO_NO_VERIFICADO",file=sys.stderr);return 2
    print(json.dumps(result,ensure_ascii=True,separators=(",",":")));return 0
if __name__=="__main__":raise SystemExit(main())
