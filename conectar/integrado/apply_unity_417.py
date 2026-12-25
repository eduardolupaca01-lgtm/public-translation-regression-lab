"""Apply only the new IL2CPP profile after the current integrated 20-motor overlays."""
from pathlib import Path
import shutil
from apply_unity_413 import edit
from unity417.native_overlay import one, il2cpp_hud, packaging, retry_build_downloads

SRC=Path(__file__).resolve().parent/"unity417"
ID="ra08-il2cpp-x64-r17"

def apply():
    shutil.copyfile(SRC/"compat.go",Path("unity_ra")/"compat417.go")
    shutil.copyfile(SRC/"compat_test.go",Path("unity_ra")/"compat417_test.go")

    edit("unity_ra/experimental.go","func IsExperimentalPin(p ProfilePin)bool{",
         "func IsExperimentalPin(p ProfilePin)bool{\n if pin17(p){return true}")
    edit("unity_ra/experimental.go","len(builds)>10","len(builds)>11")
    edit("unity_ra/experimental.go"," if next,ok:=preferred14(r,experimentalPins);ok{return next,nil}",
         " if next,ok:=preferred17(r,experimentalPins);ok{return next,nil}\n if next,ok:=preferred14(r,experimentalPins);ok{return next,nil}")
    edit("unity_ra/profiles.go","func matchesPin(r Report,p ProfilePin)bool{",
         "func matchesPin(r Report,p ProfilePin)bool{\n if pin17(p){return match17(r,p)}")
    edit("cmd/servidor/main.go","raCount>10","raCount>11")
    edit("unity_ra/experimental_build_test.go","len(pins)!=10","len(pins)!=10&&len(pins)!=11")
    edit("unity_ra/compat414.go","func upgradePair(old,next ProfilePin)bool{\n return ",
         "func upgradePair(old,next ProfilePin)bool{\n if upgradePair17(old,next){return true}\n return ")
    edit("unity_ra/compat414.go","!match14(Inspect(exe),next.pin)",
         "(!match14(Inspect(exe),next.pin)&&!match17(Inspect(exe),next.pin))")
    edit("unity_ra/compat414.go",
         ' if state.State!="files-installed"&&state.State!="restored-or-staged"&&state.State!="interrupted"{return errors.New("REVISION_UPGRADE_OLD_NOT_VERIFIED")}\n return nil',
         ' if state.State!="files-installed"&&state.State!="restored-or-staged"&&state.State!="interrupted"{return errors.New("REVISION_UPGRADE_OLD_NOT_VERIFIED")}\n if next.pin.ID==il2cpp17{return inspectR17Loader(filepath.Dir(exe),old)}\n return nil')
    edit("unity_ra/compat414.go"," if e:=CheckRevisionUpgrade(exe,old,next);e!=nil{return \"\",e}\n root:=filepath.Dir(exe)",
         " if e:=CheckRevisionUpgrade(exe,old,next);e!=nil{return \"\",e}\n if next.pin.ID==il2cpp17{return upgradeR17(exe,old)}\n root:=filepath.Dir(exe)")
    edit("unity_ra/boot_report.go",'r.Revision!="0.8.16"', 'r.Revision!="0.8.16"&&r.Revision!="0.8.17"')

    edit("tools/unity_ra_experimental.py","len(pins) not in (3,4,5,6,8,10)","len(pins) not in (3,4,5,6,8,10,11)")
    edit("tools/unity_ra_experimental.py",'pin["ID"]=="ra08-il2cpp-x64"',
         'pin["ID"] in ("ra08-il2cpp-x64","ra08-il2cpp-x64-r17")')
    prev='required|{"ra08-mono-x86-legacy","ra08-mono-x86-legacy-r14","ra08-mono-x86-corlib-r14","ra08-mono-x86-legacy-r15","ra08-mono-x86-corlib-r15","ra08-mono-x86-legacy-r16","ra08-mono-x86-corlib-r16"}'
    edit("tools/unity_ra_experimental.py",prev+")",prev+","+prev+'|{"ra08-il2cpp-x64-r17"})')

    # Only the new genuine IL2CPP build uses these modified native sources.
    # Earlier packages (including all Mono variants) are retained byte-for-byte.
    shutil.copyfile(SRC/"build_unity_ra12_interop.py",Path("tools")/"build_unity_ra12_interop.py")
    shutil.copyfile(SRC/"pinned_github.py",Path("tools")/"pinned_github.py")
    p=Path("unity_ra_native/il2cpp/DynamicIl2Cpp.cs")
    p.write_text(il2cpp_hud(p.read_text("utf8")),encoding="utf8")
    edit("unity_ra_native/il2cpp/Il2CppPlugin.cs",'"0.8.11"','"0.8.17"')
    edit("unity_ra_native/common/BootRecord.cs",r'\"0.8.11\"',r'\"0.8.17\"')
    edit("unity_ra_native/common/LiveState.cs","IA Traductora - Unity RA08 Fix11 | F10","IA Traductora | Unity R17 | F10")
    p=Path("tools/build_unity_ra10_il2cpp.py")
    s=packaging(p.read_text("utf8"))
    s=one(s,'ident="ra08-il2cpp-x64"','ident="ra08-il2cpp-x64-r17"')
    p.write_text(s,encoding="utf8")
    p=Path("tools/build_unity_ra08.py")
    p.write_text(retry_build_downloads(p.read_text("utf8")),encoding="utf8")
    print("UNITY_417_INTEGRATED_OVERLAY_OK",flush=True)

if __name__=="__main__":apply()
