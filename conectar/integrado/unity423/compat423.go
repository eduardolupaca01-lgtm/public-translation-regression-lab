package unityra
import "strings"
const il2cpp23="ra08-il2cpp-x64-r23"
func pin23(p ProfilePin) bool {
 return p.ID==il2cpp23 && p.Version=="2020.3.19f1" && p.Backend=="IL2CPP" && p.Arch=="x64" && p.Loader=="bepinex6-il2cpp" && validDigest(p.ArchiveSHA256) && p.AcceptanceSHA256==""
}
func match23(r Report,p ProfilePin)bool{
 return pin23(p)&&r.State=="candidate-detected"&&strings.HasPrefix(r.Version,"2020.3.")&&experimentalReportVersion(r)&&r.Backend==p.Backend&&r.Architecture==p.Arch&&CandidateLoader(r)==p.Loader
}
func preferred23(r Report,pins []ProfilePin)(ProfilePin,bool){
 for _,p:=range pins{if match23(r,p){return p,true}}
 return ProfilePin{},false
}
func upgradePair23(old,next ProfilePin)bool{
 return pin23(next)&&old.Arch==next.Arch&&old.Backend==next.Backend&&old.Loader==next.Loader&&(old.ID==il2cpp17||old.ID==il2cppOriginal)
}
