"""Reusable, read-only family diagnosis and explicit developer-owned runtime.

Recognition never implies permission to rewrite a game. The R8 route only
publishes its verified sidecar when an independent owner approval is supplied.
"""
import argparse,json,os,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r10","r15","r27"):
    sys.path.insert(0,str(HERE.parent/part))
import player
import installer
from closed_game import ensure_closed
from catalog_graph import Catalog,MAX as CATALOG_MAX

SCHEMA="ia-unity-r35-family-v1"
GROUPS={"legacy","classic","transitional","modern"}
REASONS={"no-player-data","unrecognized-or-mixed-il2cpp-metadata","mono-runtime-unverified",
    "no-unity-resource-marker","version-conflict","version-unverified",
    "protected-launch-indicator","architecture-not-targeted"}
SURFACES={"GUIText","TextMesh","IMGUI","uGUI","TMP-if-present","UI-Toolkit-if-present"}

def family(info):
    v=info.get("profile") or {}
    return v.get("group","unknown"),v.get("family","unknown"),[x for x in v.get("candidate_surfaces",[]) if x in SURFACES]

def eligible(info):
    return (info.get("route")=="owner-adapter-required" and info.get("steam") is False and
            info.get("backend") in ("mono","il2cpp") and info.get("arch") in ("x86","x64") and
            family(info)[0] in GROUPS and (info.get("profile") or {}).get("prerelease") is False)

def catalog_summary(root,data):
    directory=data+"/StreamingAssets/aa"
    if player.exists(root,directory,True) is None:return ("not-found",0)
    p=player.exists(root,directory+"/catalog.json")
    if p is None:
        return ("binary-or-unrecognized",0)
    try:
        if not 0<p.stat().st_size<=CATALOG_MAX:raise ValueError("catalog-size")
        graph=Catalog(p.read_bytes())
        entries={i for i in range(len(graph.entries)) if graph.location(i)["type"].split(".")[-1]=="StringTable"}
        return ("local-json-stringtable-candidate" if entries else "local-json-no-stringtable",len(entries))
    except (OSError,ValueError,TypeError,KeyError,IndexError,UnicodeError):
        return ("catalog-unverified",0)

def diagnose(exe,approval=None):
    exe=Path(exe).absolute();info=player.inspect(exe);root=player.root_dir(exe.parent)
    group,version_family,surfaces=family(info)
    data=exe.stem+"_Data"
    cat,n=catalog_summary(root,data) if eligible(info) else ("not-inspected",0)
    has_receipt=player.ordinary(root/"unity-translation-owner.json")
    approved=False
    if approval is not None:
        if eligible(info):
            try:
                player.verify_owner(exe,root/"unity-translation-owner.json",approval)
                approved=True
            except (OSError,ValueError,RuntimeError):pass
    if not eligible(info):
        route="hold";reason="protected-store-or-unknown-profile"
    elif approved:
        route="verified-owner-sidecar";reason="owner-native-presentation-required"
    elif cat=="local-json-stringtable-candidate":
        route="local-stringtable-candidate";reason="typed-preflight-and-native-approval-required"
    elif has_receipt:
        route="owner-pin-required";reason="independent-owner-approval-required"
    else:
        route="diagnostic-only";reason="no-verified-installation-interface"
    return {"schema":SCHEMA,"slot":5,"version":info.get("version") or "unknown",
            "family":version_family,"group":group,"arch":info["arch"],"backend":info["backend"],
            "steam":bool(info.get("steam")),"engine_reasons":[r for r in info.get("reasons",[]) if r in REASONS],
            "candidate_surfaces":surfaces,"catalog":cat,"catalog_stringtable_locations":n,
            "owner_receipt_present":has_receipt,"owner_verified":approved,"route":route,
            "reason":reason,"owner_sidecar_install_enabled":approved,
            "automatic_game_patch_enabled":False,"native_render_certified":False}

def check_owner(exe,approval):
    exe=Path(exe).absolute()
    if not eligible(player.inspect(exe)):raise ValueError("R35_OWNER_PROFILE_HELD")
    return player.verify_owner(exe,exe.parent/"unity-translation-owner.json",approval)

def operate(action,exe,approval,manifest,package=None,package_sha=None,closed=ensure_closed):
    exe=Path(exe).absolute()
    def before_move():
        check_owner(exe,approval);closed(exe)
    before_move()
    installer.checked_hash(manifest)
    if action=="install" and package is not None and package_sha is not None:
        result=installer.install(exe,Path(package),package_sha,manifest,approval)
        installer.verify_installed(exe,approval,manifest)
        return result
    if action=="restore" and package is None and package_sha is None:
        # The underlying restore verifies the complete installed receipt.
        return installer.restore(exe.parent,manifest,approval,before_move=before_move)
    if action=="reactivate" and package is None and package_sha is not None:
        result=installer.reactivate(exe,manifest,approval,package_sha,before_move=before_move)
        installer.verify_installed(exe,approval,manifest)
        return result
    raise ValueError("R35_OWNER_ACTION_HELD")

def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("diagnose","install","restore","reactivate"))
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--approval-sha")
    p.add_argument("--manifest-sha");p.add_argument("--package",type=Path);p.add_argument("--package-sha")
    v=p.parse_args(argv)
    try:
        if v.action=="diagnose" and not any((v.manifest_sha,v.package,v.package_sha)):
            result=diagnose(v.exe,v.approval_sha)
        elif v.action!="diagnose" and v.approval_sha and v.manifest_sha:
            result={"schema":"ia-unity-r35-owner-operation-v1","state":operate(v.action,v.exe,
                v.approval_sha,v.manifest_sha,v.package,v.package_sha),"native_render_certified":False}
        else:raise ValueError("R35_ARGUMENTS")
    except (OSError,ValueError,RuntimeError,TypeError,KeyError) as error:
        code=str(error)
        fixed={"UNITY_RUNTIME_MOVE_BUSY","UNITY_RUNTIME_MOVE_POSTCONDITION",
               "UNITY_SESSION_OR_OPERATION_ACTIVE","UNITY_R15_CLOSE_GAME_FIRST",
               "UNITY_R15_PROCESS_QUERY","UNITY_R15_WINDOWS_REQUIRED"}
        print(code if code in fixed else "UNITY_R35_PROFILE_OR_OPERATION_HELD",
              file=sys.stderr);return 2
    print(json.dumps(result,ensure_ascii=True,separators=(",",":")));return 0

if __name__=="__main__":raise SystemExit(main())
