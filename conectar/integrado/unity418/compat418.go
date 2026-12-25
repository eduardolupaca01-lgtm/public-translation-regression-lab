package unityra
const mono18="ra08-mono-x64-r18"
const il2cpp18="ra08-il2cpp-x64-r18"
func pin18(p ProfilePin)bool{
 if p.Arch!="x64"||!validDigest(p.ArchiveSHA256)||p.AcceptanceSHA256!=""{return false}
 return p.ID==mono18&&p.Version=="2020.3.17f1"&&p.Backend=="Mono"&&p.Loader=="bepinex5-mono"||
 p.ID==il2cpp18&&p.Version=="2019.4.31f1"&&p.Backend=="IL2CPP"&&p.Loader=="bepinex6-il2cpp"
}
func match18(r Report,p ProfilePin)bool{
 return pin18(p)&&r.State=="candidate-detected"&&r.Version==p.Version&&r.Backend==p.Backend&&r.Architecture==p.Arch&&CandidateLoader(r)==p.Loader
}
func preferred18(r Report,pins []ProfilePin)(ProfilePin,bool){for _,p:=range pins{if match18(r,p){return p,true}};return ProfilePin{},false}
func upgradePair18(old,next ProfilePin)bool{
 return pin18(next)&&old.Arch==next.Arch&&old.Backend==next.Backend&&old.Loader==next.Loader&&((next.ID==mono18&&old.ID=="ra08-mono-x64")||(next.ID==il2cpp18&&(old.ID==il2cppOriginal||old.ID==il2cpp17)))
}
