from pathlib import Path
import importlib.util,shutil
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("r21overlay",HERE.parent/"unity421"/"overlay21.py")
r21=importlib.util.module_from_spec(spec);spec.loader.exec_module(r21)
edit=r21.edit
def apply():
 r21.apply()
 for n in ("compat422.go","compat422_test.go"):shutil.copyfile(HERE/n,Path("unity_ra")/n)
 edit("unity_ra/experimental.go"," if pin21(p){return true}"," if pin22(p){return true}\n if pin21(p){return true}")
 edit("unity_ra/experimental.go","len(builds)>19","len(builds)>20")
 edit("unity_ra/experimental.go"," if next,ok:=preferred21(r,experimentalPins);ok{return next,nil}"," if next,ok:=preferred22(r,experimentalPins);ok{return next,nil}\n if next,ok:=preferred21(r,experimentalPins);ok{return next,nil}")
 edit("unity_ra/profiles.go"," if pin21(p){return match21(r,p)}"," if pin22(p){return match22(r,p)}\n if pin21(p){return match21(r,p)}")
 edit("cmd/servidor/main.go","raCount>19","raCount>20")
 edit("unity_ra/compat414.go"," if upgradePair21(old,next){return true}"," if upgradePair22(old,next){return true}\n if upgradePair21(old,next){return true}")
 edit("unity_ra/compat414.go","!match21(Inspect(exe),next.pin))","!match21(Inspect(exe),next.pin)&&!match22(Inspect(exe),next.pin))")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin)||pin21(next.pin){return inspectR17Loader","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin)||pin21(next.pin)||pin22(next.pin){return inspectR17Loader")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin)||pin21(next.pin){return upgradeR17","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin)||pin21(next.pin)||pin22(next.pin){return upgradeR17")
 print("R22_PROFILE_POLICY_OK")

