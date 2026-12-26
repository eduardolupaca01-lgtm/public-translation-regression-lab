from pathlib import Path
import importlib.util,shutil
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("r19overlay",HERE.parent/"unity419"/"overlay19.py")
r19=importlib.util.module_from_spec(spec);spec.loader.exec_module(r19)
edit=r19.edit
def apply():
 r19.apply()
 for n in ("compat420.go","compat420_test.go"):shutil.copyfile(HERE/n,Path("unity_ra")/n)
 edit("unity_ra/experimental.go"," if pin19(p){return true}"," if pin20(p){return true}\n if pin19(p){return true}")
 edit("unity_ra/experimental.go","len(builds)>15","len(builds)>17")
 edit("unity_ra/experimental.go"," if next,ok:=preferred19(r,experimentalPins);ok{return next,nil}"," if next,ok:=preferred20(r,experimentalPins);ok{return next,nil}\n if next,ok:=preferred19(r,experimentalPins);ok{return next,nil}")
 edit("unity_ra/profiles.go"," if pin19(p){return match19(r,p)}"," if pin20(p){return match20(r,p)}\n if pin19(p){return match19(r,p)}")
 edit("cmd/servidor/main.go","raCount>15","raCount>17")
 edit("unity_ra/compat414.go"," if upgradePair19(old,next){return true}"," if upgradePair20(old,next){return true}\n if upgradePair19(old,next){return true}")
 edit("unity_ra/compat414.go","!match19(Inspect(exe),next.pin))","!match19(Inspect(exe),next.pin)&&!match20(Inspect(exe),next.pin))")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin){return inspectR17Loader","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin){return inspectR17Loader")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin){return upgradeR17","if next.pin.ID==il2cpp17||pin18(next.pin)||pin19(next.pin)||pin20(next.pin){return upgradeR17")
 print("R20_PROFILE_POLICY_OK")
