from pathlib import Path
import shutil
from overlay22 import edit
HERE=Path(__file__).resolve().parent
def apply23():
 shutil.copyfile(HERE/"compat423.go",Path("unity_ra")/"compat423.go")
 shutil.copyfile(HERE/"compat423_test.go",Path("unity_ra")/"compat423_test.go")
 edit("unity_ra/experimental.go"," if pin22(p){return true}"," if pin23(p){return true}\n if pin22(p){return true}")
 edit("unity_ra/experimental.go","len(builds)>20","len(builds)>21")
 edit("unity_ra/experimental.go"," if next,ok:=preferred17(r,experimentalPins);ok{return next,nil}"," if next,ok:=preferred23(r,experimentalPins);ok{return next,nil}\n if next,ok:=preferred17(r,experimentalPins);ok{return next,nil}")
 edit("unity_ra/profiles.go"," if pin22(p){return match22(r,p)}"," if pin23(p){return match23(r,p)}\n if pin22(p){return match22(r,p)}")
 edit("cmd/servidor/main.go","raCount>20","raCount>21")
 edit("unity_ra/compat414.go"," if upgradePair22(old,next){return true}"," if upgradePair23(old,next){return true}\n if upgradePair22(old,next){return true}")
 edit("unity_ra/compat414.go","!match22(Inspect(exe),next.pin))","!match22(Inspect(exe),next.pin)&&!match23(Inspect(exe),next.pin))")
 edit("unity_ra/compat414.go","||pin22(next.pin){return inspectR17Loader","||pin22(next.pin)||pin23(next.pin){return inspectR17Loader")
 edit("unity_ra/compat414.go","||pin22(next.pin){return upgradeR17","||pin22(next.pin)||pin23(next.pin){return upgradeR17")
 edit("unity_ra/boot_report.go",'r.Revision!="0.8.17"','r.Revision!="0.8.17"&&r.Revision!="0.8.23"')
 print("R23_PROFILE_POLICY_OK")
