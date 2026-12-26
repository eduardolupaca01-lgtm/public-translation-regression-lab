package unityra
const mono21="ra08-mono-x64-r21a"
const il2cpp21="ra08-il2cpp-x64-r21a"
func pin21(p ProfilePin)bool{
 if p.Arch!="x64"||!validDigest(p.ArchiveSHA256)||p.AcceptanceSHA256!=""{return false}
 return p.ID==mono21&&p.Version=="2020.3.17f1"&&p.Backend=="Mono"&&p.Loader=="bepinex5-mono"||
 p.ID==il2cpp21&&p.Version=="2019.4.31f1"&&p.Backend=="IL2CPP"&&p.Loader=="bepinex6-il2cpp"
}
func match21(r Report,p ProfilePin)bool{return pin21(p)&&r.State=="candidate-detected"&&r.Version==p.Version&&r.Backend==p.Backend&&r.Architecture==p.Arch&&CandidateLoader(r)==p.Loader&&((p.ID==mono21&&r.Specialized18=="dangan")||(p.ID==il2cpp21&&r.Specialized18=="overlord"))}
func preferred21(r Report,pins []ProfilePin)(ProfilePin,bool){for _,p:=range pins{if match21(r,p){return p,true}};return ProfilePin{},false}
func upgradePair21(old,next ProfilePin)bool{
 return pin21(next)&&old.Arch==next.Arch&&old.Backend==next.Backend&&old.Loader==next.Loader&&((next.ID==mono21&&(old.ID==mono20||old.ID==mono19||old.ID==mono18||old.ID=="ra08-mono-x64"))||(next.ID==il2cpp21&&(old.ID==il2cpp20||old.ID==il2cpp19||old.ID==il2cpp18||old.ID==il2cppOriginal||old.ID==il2cpp17)))
}
