"""Explicit owner-integrated sidecar, using this exact frozen worker and payload."""
import argparse,json,sys,tempfile
from pathlib import Path
import r35_family as family
import pilot
from opus_source import extract_models
from installer import build_package
from player import ordinary

def main(argv):
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("diagnose","install","restore","reactivate"))
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--approval-sha")
    p.add_argument("--source",type=Path);p.add_argument("--manifest-sha");p.add_argument("--package-sha")
    v=p.parse_args(argv)
    try:
        if v.action=="diagnose" and not any((v.source,v.manifest_sha,v.package_sha)):
            result=family.diagnose(v.exe,v.approval_sha)
        elif v.action=="install" and v.approval_sha and v.source and not any((v.manifest_sha,v.package_sha)):
            family.check_owner(v.exe,v.approval_sha)
            family.ensure_closed(v.exe)
            worker=Path(sys.executable)
            if not getattr(sys,"frozen",False) or not ordinary(worker):raise ValueError("R36_OWNER_FROZEN")
            with tempfile.TemporaryDirectory(prefix="unity-r36-owner-") as d:
                root=Path(d);engine=root/"engine";pkg=root/"runtime.zip"
                if extract_models(v.source,engine,None,payload_pin=pilot.PAYLOAD_PIN)!=pilot.MODEL_PIN:
                    raise ValueError("R36_OWNER_MODEL_PIN")
                pins=build_package(worker,engine,pkg)
                state=family.operate("install",v.exe,v.approval_sha,pins["manifest_sha256"],pkg,pins["package_sha256"])
            result={"schema":"ia-unity-r36-owner-v1","state":state,**pins,"native_render_certified":False}
        elif v.action in ("restore","reactivate") and v.approval_sha and v.manifest_sha and v.source is None:
            state=family.operate(v.action,v.exe,v.approval_sha,v.manifest_sha,package_sha=v.package_sha)
            result={"schema":"ia-unity-r36-owner-v1","state":state,"native_render_certified":False}
        else:raise ValueError("R36_OWNER_ARGUMENTS")
    except (OSError,ValueError,RuntimeError,TypeError,KeyError) as e:
        code=str(e)
        print(code if code in ("UNITY_RUNTIME_MOVE_BUSY","UNITY_SESSION_OR_OPERATION_ACTIVE","UNITY_R15_CLOSE_GAME_FIRST") else "UNITY_R36_OWNER_HELD",file=sys.stderr)
        return 2
    print(json.dumps(result,ensure_ascii=True,separators=(",",":")));return 0
