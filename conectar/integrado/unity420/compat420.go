package unityra
const mono20="ra08-mono-x64-r20"
const il2cpp20="ra08-il2cpp-x64-r20"
func pin20(p ProfilePin)bool{
 if p.Arch!="x64"||!validDigest(p.ArchiveSHA256)||p.AcceptanceSHA256!=""{return false}
 return p.ID==mono20&&p.Version=="2020.3.17f1"&&p.Backend=="Mono"&&p.Loader=="bepinex5-mono"||
 p.ID==il2cpp20&&p.Version=="2019.4.31f1"&&p.Backend=="IL2CPP"&&p.Loader=="bepinex6-il2cpp"
}
func match20(r Report,p ProfilePin)bool{return pin20(p)&&r.State=="candidate-detected"&&r.Version==p.Version&&r.Backend==p.Backend&&r.Architecture==p.Arch&&CandidateLoader(r)==p.Loader&&((p.ID==mono20&&r.Specialized18=="dangan")||(p.ID==il2cpp20&&r.Specialized18=="overlord"))}
func preferred20(r Report,pins []ProfilePin)(ProfilePin,bool){for _,p:=range pins{if match20(r,p){return p,true}};return ProfilePin{},false}
func upgradePair20(old,next ProfilePin)bool{
 return pin20(next)&&old.Arch==next.Arch&&old.Backend==next.Backend&&old.Loader==next.Loader&&((next.ID==mono20&&(old.ID==mono19||old.ID==mono18||old.ID=="ra08-mono-x64"))||(next.ID==il2cpp20&&(old.ID==il2cpp19||old.ID==il2cpp18||old.ID==il2cppOriginal||old.ID==il2cpp17)))
}
