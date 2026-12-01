"""One wire contract, automatic routing of two pinned publisher profiles."""
import argparse,json,sys
from pathlib import Path
import r32_approval as a
for part in ("r10","r14","r15","r16","r18","r19_catalog","r20","r21","r22"):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/part))
from player import inspect
import integrated as mono
import r32_il2cpp as il2cpp
from r32_errors import code as diagnostic_code
SCHEMA="ia-unity-r32-pilot-v1"
MONO="dfu-2019.4.40f1-cve2025"
PROFILES={MONO:42,a.PROFILE:20}
STATES={"available","pending","installed","restored","conflict","legacy"}

def report(profile,state):
    return {"schema":SCHEMA,"profile":profile,"state":state,"rows":PROFILES.get(profile,0),
            "native_certified":False,"full_install":False}
def choose(exe):
    try:info=inspect(exe)
    except (OSError,ValueError,RuntimeError):return "none"
    if info.get("steam") or info.get("route")=="hold":return "none"
    if info.get("backend")=="mono":
        try:mono.base.old.registered(exe)
        except (OSError,ValueError,RuntimeError):return "none"
        return MONO
    if (info.get("backend"),info.get("version"),info.get("arch"),Path(exe).name)==(
        "il2cpp","2020.3.12f1","x64",a.EXE):return a.PROFILE
    return "none"
def status(exe):
    profile=choose(exe)
    if profile=="none":return report("none","unsupported")
    try:
        state=mono.status(exe)["state"] if profile==MONO else il2cpp.status(exe,a.load())
        if state not in STATES:state="conflict"
    except (OSError,ValueError,RuntimeError,KeyError,TypeError):state="conflict"
    return report(profile,state)
def execute(action,exe,source=None):
    if action=="status" and source is None:return status(exe)
    current=status(exe);profile=current["profile"]
    allowed=(("available","pending","restored","installed") if action=="install" else ("pending","installed","restored","legacy"))
    if profile=="none" or current["state"] not in allowed:raise ValueError("r32-profile-held")
    if action=="install" and source is not None:
        if profile==MONO:mono.install(exe,source)
        else:il2cpp.install(exe,source,a.load())
    elif action=="restore" and source is None:
        if profile==MONO:mono.restore(exe)
        else:il2cpp.restore(exe,a.load())
    else:raise ValueError("r32-action")
    result=status(exe)
    acceptable=("installed",) if action=="install" else (("available","restored") if current["state"]=="legacy" else ("restored",))
    if result["state"] not in acceptable:raise RuntimeError("r32-postcondition")
    return result
def main(argv):
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("status","install","restore"))
    p.add_argument("--exe",type=Path,required=True);p.add_argument("--source",type=Path)
    v=p.parse_args(argv)
    try:r=execute(v.action,v.exe,v.source)
    except Exception as e:
        fixed=str(e)
        print(fixed if fixed in ("UNITY_R15_CLOSE_GAME_FIRST","UNITY_R15_PROCESS_QUERY",
                                  "UNITY_R15_WINDOWS_REQUIRED","UNITY_SESSION_OR_OPERATION_ACTIVE")
                    else diagnostic_code(e),file=sys.stderr)
        return 2
    print(json.dumps(r,separators=(",",":")));return 0
