from pathlib import Path
import importlib.util,shutil
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("r20overlay",HERE.parent/"unity420"/"overlay20.py")
r20=importlib.util.module_from_spec(spec);spec.loader.exec_module(r20)
edit=r20.edit
def apply():
 r20.apply()
 for n in ("compat421.go","compat421_test.go"):shutil.copyfile(HERE/n,Path("unity_ra")/n)
 edit("unity_ra/experimental.go"," if pin20(p){return true}"," if pin21(p){return true}\n if pin20(p){return true}")
 edit("unity_ra/experimental.go","len(builds)>17","len(builds)>19")
 edit("unity_ra/experimental.go"," if next,ok:=preferred20(r,experimentalPins);ok{return next,nil}"," if next,ok:=preferred21(r,experimentalPins);ok{return next,nil}\n if next,ok:=preferred20(r,experimentalPins);ok{return next,nil}")
 edit("unity_ra/profiles.go"," if pin20(p){return match20(r,p)}"," if pin21(p){return match21(r,p)}\n if pin20(p){return match20(r,p)}")
 edit("cmd/servidor/main.go","raCount>17","raCount>19")
 edit("unity_ra/compat414.go"," if upgradePair20(old,next){return true}"," if upgradePair21(old,next){return true}\n if upgradePair20(old,next){return true}")
 edit("unity_ra/compat414.go","!match20(Inspect(exe),next.pin))","!match20(Inspect(exe),next.pin)&&!match21(Inspect(exe),next.pin))")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin){return inspectR17Loader","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin)||pin21(next.pin){return inspectR17Loader")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin){return upgradeR17","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin)||pin21(next.pin){return upgradeR17")
 print("R21_PROFILE_POLICY_OK")
