package unityra

const mono22="ra08-mono-x64-r22"
func pin22(p ProfilePin) bool {
 return p.ID==mono22 && p.Arch=="x64" && p.Version=="2020.3.17f1" && p.Backend=="Mono" && p.Loader=="bepinex5-mono" && validDigest(p.ArchiveSHA256) && p.AcceptanceSHA256==""
}
func match22(r Report,p ProfilePin) bool {
 return pin22(p) && r.State=="candidate-detected" && r.Specialized18=="dangan" && r.Version==p.Version && r.Backend==p.Backend && r.Architecture==p.Arch && CandidateLoader(r)==p.Loader
}
func preferred22(r Report,pins []ProfilePin)(ProfilePin,bool){
 for _,p:=range pins {if match22(r,p){return p,true}}
 return ProfilePin{},false
}
func upgradePair22(old,next ProfilePin) bool{
 return pin22(next) && old.Arch==next.Arch && old.Loader==next.Loader && old.Backend==next.Backend && (old.ID==mono21 || old.ID==mono20 || old.ID==mono19 || old.ID==mono18 || old.ID=="ra08-mono-x64")
}
