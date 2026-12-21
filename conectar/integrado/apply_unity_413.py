"""Final Unity-only overlay, applied once after the pinned RA08 Fix11 composition."""
from pathlib import Path
import shutil

def edit(path, old, new):
    p=Path(path)
    data=p.read_text(encoding="utf8")
    if data.count(old)!=1:
        raise RuntimeError("UNITY_413_CONTEXT "+str(p)+" "+old[:120])
    p.write_text(data.replace(old,new,1),encoding="utf8")

def apply():
    source=Path(__file__).resolve().parent/"unity413"
    for name in ("activation.go","transitional.go","proxy_repair.go","unity413_test.go"):
        shutil.copyfile(source/name,Path("unity_ra")/name)
    edit("unity_ra/probe.go"," Installable bool", " Installable bool\n TransitionalMono4,TransitionalMono35 bool")
    edit("unity_ra/probe.go",' r.State="candidate-detected";r.Code="PROFILE_CANDIDATE"', ' inspectTransitional(data,&r)\n r.State="candidate-detected";r.Code="PROFILE_CANDIDATE"')
    edit("unity_ra/experimental.go", "func IsExperimentalPin(p ProfilePin)bool{",
         '''func IsExperimentalPin(p ProfilePin)bool{
 if p.ID=="ra08-mono-x86-legacy"{return p.Version=="2017.2.0f3"&&p.Backend=="Mono"&&p.Arch=="x86"&&p.Loader=="bepinex5-mono"&&validDigest(p.ArchiveSHA256)&&p.AcceptanceSHA256==""}''')
    edit("unity_ra/experimental.go","len(builds)>3","len(builds)>4")
    edit("unity_ra/profiles.go","func matchesPin(r Report,p ProfilePin)bool{",
         '''func matchesPin(r Report,p ProfilePin)bool{
 if p.ID=="ra08-mono-x86-legacy"{return validPin(p)&&r.State=="candidate-detected"&&r.Version=="2017.2.0f3"&&r.Backend=="Mono"&&r.Architecture=="x86"&&r.TransitionalMono35&&CandidateLoader(r)==p.Loader}
''')
    edit("tools/unity_ra_experimental.py","len(pins)!=3","len(pins) not in (3,4)")
    edit("tools/unity_ra_experimental.py",'key=backend+"-"+a','key=pin["ID"]')
    edit("tools/unity_ra_experimental.py",'if key in seen or not (mono or il2cpp):fail("PROFILE")',
         '''legacy=backend=="Mono" and a=="x86" and key=="ra08-mono-x86-legacy" and pin["Version"]=="2017.2.0f3" and pin["Loader"]=="bepinex5-mono"
        if key in seen or not (mono or il2cpp or legacy):fail("PROFILE")''')
    edit("tools/unity_ra_experimental.py","        seen.add(key)\n    return pins",
         '''        seen.add(key)
    required={"ra08-mono-x86","ra08-mono-x64","ra08-il2cpp-x64"}
    if seen not in (required,required|{"ra08-mono-x86-legacy"}):fail("PROFILE_SET")
    return pins''')
    edit("unity_ra/experimental_build_test.go",'if len(pins)!=3{t.Fatalf("want three experimental pins, got %d",len(pins))}',
         'if len(pins)!=3&&len(pins)!=4{t.Fatalf("want three or four experimental pins, got %d",len(pins))}')
    edit("cmd/servidor/ui_unity_ra_windows.go",'  if state.State!="files-installed"{',
         '''  if e:=unityra.CheckProxyRepairReady(selected,a);e==nil{
   out.install=true;out.status="Reparación de arranque disponible. Cierra el juego y pulsa Instalar."
   out.log+="\\r\\n[UNITY_RA_ALTERNATE_PROXY_AVAILABLE] winhttp.dll sin arranque; reparación verificada mediante version.dll."
   return out
  }
  if state.State!="files-installed"{''')
    edit("cmd/servidor/unity_ra_prepare.go"," sources,e:=raEngineSources(pkg);if e!=nil{return e}",
         ''' if attempted,repairErr:=unityra.TryProxyRepair(exe,a);attempted{return repairErr}
 sources,e:=raEngineSources(pkg);if e!=nil{return e}''')
    print("UNITY_413_FINAL_OVERLAY_OK",flush=True)

if __name__=="__main__":apply()
