"""Unity only. Apply after Fix11 and the v4.13 overlay; preserve prior pins."""
from pathlib import Path
import shutil
from apply_unity_413 import edit

def apply():
    src=Path(__file__).resolve().parent/"unity414"
    shutil.copyfile(src/"compat.go",Path("unity_ra")/"compat414.go")
    shutil.copyfile(src/"compat_test.go",Path("unity_ra")/"compat414_test.go")
    edit("unity_ra/probe.go"," TransitionalMono4,TransitionalMono35 bool"," TransitionalMono4,TransitionalMono35,MonoStripped bool")
    edit("unity_ra/probe.go"," inspectTransitional(data,&r)"," inspectTransitional(data,&r)\n inspectCorlib(data,&r)")
    edit("unity_ra/experimental.go","func IsExperimentalPin(p ProfilePin)bool{","func IsExperimentalPin(p ProfilePin)bool{\n if pin14(p){return true}")
    edit("unity_ra/experimental.go","len(builds)>4","len(builds)>10")
    # R16 adds two authorized archives; keep the bounded package expansion guard.
    edit("cmd/servidor/main.go","raCount>8","raCount>10")
    edit("unity_ra/experimental.go"," p,e=resolveProfile(r,experimentalPins)"," if next,ok:=preferred14(r,experimentalPins);ok{return next,nil}\n if r.MonoStripped{return ProfilePin{},errors.New(\"PROFILE_CORLIB_NOT_AVAILABLE\")}\n p,e=resolveProfile(r,experimentalPins)")
    edit("unity_ra/profiles.go","func matchesPin(r Report,p ProfilePin)bool{","func matchesPin(r Report,p ProfilePin)bool{\n if pin14(p){return match14(r,p)}")
    edit("unity_ra/profiles.go","func adapterPathAllowed(name string,p ProfilePin)bool{","func adapterPathAllowed(name string,p ProfilePin)bool{\n if allowedCorlib(name,p){return true}")
    edit("tools/unity_ra_experimental.py","len(pins) not in (3,4)","len(pins) not in (3,4,5,6,8,10)")
    edit("tools/unity_ra_experimental.py","if key in seen or not (mono or il2cpp or legacy):fail(\"PROFILE\")",'''revision=backend=="Mono" and a=="x86" and pin["Loader"]=="bepinex5-mono" and ((key in ("ra08-mono-x86-legacy-r14","ra08-mono-x86-legacy-r15","ra08-mono-x86-legacy-r16") and pin["Version"]=="2017.2.0f3") or (key in ("ra08-mono-x86-corlib-r14","ra08-mono-x86-corlib-r15","ra08-mono-x86-corlib-r16") and pin["Version"]=="2021.3.45f1"))
        if key in seen or not (mono or il2cpp or legacy or revision):fail("PROFILE")''')
    edit("tools/unity_ra_experimental.py",'seen not in (required,required|{"ra08-mono-x86-legacy"})','seen not in (required,required|{"ra08-mono-x86-legacy"},required|{"ra08-mono-x86-legacy","ra08-mono-x86-legacy-r14"},required|{"ra08-mono-x86-legacy","ra08-mono-x86-legacy-r14","ra08-mono-x86-corlib-r14"},required|{"ra08-mono-x86-legacy","ra08-mono-x86-legacy-r14","ra08-mono-x86-corlib-r14","ra08-mono-x86-legacy-r15","ra08-mono-x86-corlib-r15"},required|{"ra08-mono-x86-legacy","ra08-mono-x86-legacy-r14","ra08-mono-x86-corlib-r14","ra08-mono-x86-legacy-r15","ra08-mono-x86-corlib-r15","ra08-mono-x86-legacy-r16","ra08-mono-x86-corlib-r16"})')
    edit("unity_ra/experimental_build_test.go","len(pins)!=3&&len(pins)!=4","len(pins)!=3&&len(pins)!=4&&len(pins)!=5&&len(pins)!=6&&len(pins)!=8&&len(pins)!=10")
    edit("cmd/servidor/ui_unity_ra_windows.go",'  if e:=unityra.CheckProxyRepairReady(selected,a);e==nil{','''  if next,ne:=unityra.InstallProfile(r);ne==nil&&next.ID!=id{
   if b,be:=iaRAOpenAdapter(next);be==nil{
    if ue:=unityra.CheckRevisionUpgrade(selected,a,b);ue==nil{
     out.install=true;out.status="Actualización Unity disponible. Se conservará la instalación anterior en un respaldo."
     out.log+="\\r\\n[UNITY_RA_REVISION_UPGRADE_AVAILABLE] "+next.ID
     return out
    }
   }
  }
  if e:=unityra.CheckProxyRepairReady(selected,a);e==nil{''')
    edit("cmd/servidor/unity_ra_prepare.go"," if attempted,repairErr:=unityra.TryProxyRepair(exe,a);attempted{return repairErr}",''' var revisionBackup string
 if exists,xe:=unityra.DeploymentExists(exe);xe!=nil{return xe}else if exists{
  id,ie:=unityra.ReadDeploymentID(exe);if ie!=nil{return ie}
  if id!=pin.ID{
   old,oe:=unityra.InstallProfileByID(id);if oe!=nil{return oe}
   prior,pe:=raAdapterFromPackage(pkg,old);if pe!=nil{return pe}
   var ue error;revisionBackup,ue=unityra.UpgradeRevision(exe,prior,a);if ue!=nil{return ue}
  }
 }
 if attempted,repairErr:=unityra.TryProxyRepair(exe,a);attempted{return repairErr}''')
    edit("cmd/servidor/unity_ra_prepare.go"," return unityra.InstallPrepared(exe,a,sources)"," if e:=unityra.InstallPrepared(exe,a,sources);e!=nil{return e}\n unityra.CarryRevisionMemory(exe,revisionBackup);return nil")
    edit("unity_ra/boot_report.go",'r.Revision!="0.8.10"&&r.Revision!="0.8.11"','r.Revision!="0.8.10"&&r.Revision!="0.8.11"&&r.Revision!="0.8.14"&&r.Revision!="0.8.15"&&r.Revision!="0.8.16"')
    p=Path("worker/unity_ra_runtime.py");t=p.read_text("utf8")
    mark='        if not allowed:\n            fail("DEPLOYMENT_FILES")'
    assert t.count(mark)==1
    names=("mscorlib.dll","System.dll","System.Core.dll","System.Configuration.dll","System.Xml.dll","System.Numerics.dll","System.Drawing.dll","Mono.Security.dll","System.Runtime.Serialization.dll","System.Xml.Linq.dll","System.Data.dll","System.Security.dll","netstandard.dll","MONO-LICENSE.txt","SOURCE.txt")
    t=t.replace(mark,'        if dep["Profile"] in ("ra08-mono-x86-corlib-r14","ra08-mono-x86-corlib-r15","ra08-mono-x86-corlib-r16") and n in '+repr(tuple("BepInEx/unstripped_corlib/"+n for n in names))+':allowed=True\n'+mark)
    migration=(src.parent/"unity416"/"memory.py").read_text("utf8")
    namespace={};exec(migration,namespace)
    t=namespace["edit_memory"](t)
    p.write_text(t,encoding="utf8")
    print("UNITY_414_COMPAT_OVERLAY_OK",flush=True)
if __name__=="__main__":apply()

