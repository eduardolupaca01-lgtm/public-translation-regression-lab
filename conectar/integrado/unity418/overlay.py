from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def edit(file,a,b):
 p=Path(file);s=p.read_text("utf8")
 if s.count(a)!=1:raise ValueError("R18_CONTEXT "+file+" "+a)
 p.write_text(s.replace(a,b,1),"utf8")
def apply():
 shutil.copyfile(HERE/"compat418.go",Path("unity_ra/compat418.go"))
 shutil.copyfile(HERE/"compat418_test.go",Path("unity_ra/compat418_test.go"))
 edit("unity_ra/probe.go"," TransitionalMono4,TransitionalMono35,MonoStripped bool"," TransitionalMono4,TransitionalMono35,MonoStripped bool\n Specialized18 string")
 edit("unity_ra/probe.go"," inspectCorlib(data,&r)"," inspectCorlib(data,&r)\n inspect18(data,&r)")
 edit("unity_ra/experimental.go","func IsExperimentalPin(p ProfilePin)bool{","func IsExperimentalPin(p ProfilePin)bool{\n if pin18(p){return true}")
 edit("unity_ra/experimental.go","len(builds)>11","len(builds)>13")
 edit("unity_ra/experimental.go"," if next,ok:=preferred17(r,experimentalPins);ok{return next,nil}"," if next,ok:=preferred18(r,experimentalPins);ok{return next,nil}\n if next,ok:=preferred17(r,experimentalPins);ok{return next,nil}")
 edit("unity_ra/profiles.go","func matchesPin(r Report,p ProfilePin)bool{","func matchesPin(r Report,p ProfilePin)bool{\n if pin18(p){return match18(r,p)}")
 edit("cmd/servidor/main.go","raCount>11","raCount>13")
 edit("unity_ra/compat414.go"," if upgradePair17(old,next){return true}"," if upgradePair18(old,next){return true}\n if upgradePair17(old,next){return true}")
 edit("unity_ra/compat414.go","(!match14(Inspect(exe),next.pin)&&!match17(Inspect(exe),next.pin))","(!match14(Inspect(exe),next.pin)&&!match17(Inspect(exe),next.pin)&&!match18(Inspect(exe),next.pin))")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17{return inspectR17Loader","if next.pin.ID==il2cpp17||pin18(next.pin){return inspectR17Loader")
 edit("unity_ra/compat414.go","if next.pin.ID==il2cpp17{return upgradeR17","if next.pin.ID==il2cpp17||pin18(next.pin){return upgradeR17")
 print("R18_PROFILE_POLICY")
