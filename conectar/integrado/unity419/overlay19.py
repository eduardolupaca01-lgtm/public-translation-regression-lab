from pathlib import Path
import importlib.util,shutil
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("r18overlay",HERE.parent/"unity418"/"overlay.py")
r18=importlib.util.module_from_spec(spec);spec.loader.exec_module(r18)
edit=r18.edit
def apply():
 r18.apply()
 for n in ("compat419.go","compat419_test.go"):shutil.copyfile(HERE/n,Path("unity_ra")/n)
 edit("unity_ra/experimental.go"," if pin18(p){return true}"," if pin19(p){return true}\n if pin18(p){return true}")
 edit("unity_ra/experimental.go","len(builds)>13","len(builds)>15")
 edit("unity_ra/experimental.go"," if next,ok:=preferred18(r,experimentalPins);ok{return next,nil}"," if next,ok:=preferred19(r,experimentalPins);ok{return next,nil}\n if next,ok:=preferred18(r,experimentalPins);ok{return next,nil}")
 edit("unity_ra/profiles.go"," if pin18(p){return match18(r,p)}"," if pin19(p){return match19(r,p)}\n if pin18(p){return match18(r,p)}")
 edit("cmd/servidor/main.go","raCount>13","raCount>15")
 edit("unity_ra/compat414.go"," if upgradePair18(old,next){return true}"," if upgradePair19(old,next){return true}\n if upgradePair18(old,next){return true}")
 edit("unity_ra/compat414.go","!match18(Inspect(exe),next.pin))","!match18(Inspect(exe),next.pin)&&!match19(Inspect(exe),next.pin))")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin){return inspectR17Loader","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin){return inspectR17Loader")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin){return upgradeR17","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin){return upgradeR17")
 edit("unity_ra/compat417.go",'case "BepInEx/LogOutput.log","BepInEx/LogOutput.txt"','case "BepInEx/LogOutput.1.log","BepInEx/LogOutput.2.log","BepInEx/LogOutput.3.log","BepInEx/LogOutput.4.log","BepInEx/LogOutput.5.log","BepInEx/LogOutput.log","BepInEx/LogOutput.txt"')
 print("R19_PROFILE_POLICY_OK")
