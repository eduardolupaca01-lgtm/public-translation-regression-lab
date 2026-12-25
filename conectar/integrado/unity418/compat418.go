package unityra
import ("bytes"; "path/filepath")
const mono18="ra08-mono-x64-r18"
const il2cpp18="ra08-il2cpp-x64-r18"
func pin18(p ProfilePin)bool{
 if p.Arch!="x64"||!validDigest(p.ArchiveSHA256)||p.AcceptanceSHA256!=""{return false}
 return p.ID==mono18&&p.Version=="2020.3.17f1"&&p.Backend=="Mono"&&p.Loader=="bepinex5-mono"||
 p.ID==il2cpp18&&p.Version=="2019.4.31f1"&&p.Backend=="IL2CPP"&&p.Loader=="bepinex6-il2cpp"
}
func match18(r Report,p ProfilePin)bool{
 return pin18(p)&&r.State=="candidate-detected"&&r.Version==p.Version&&r.Backend==p.Backend&&r.Architecture==p.Arch&&CandidateLoader(r)==p.Loader&&((p.ID==mono18&&r.Specialized18=="dangan")||(p.ID==il2cpp18&&r.Specialized18=="overlord"))
}
func preferred18(r Report,pins []ProfilePin)(ProfilePin,bool){for _,p:=range pins{if match18(r,p){return p,true}};return ProfilePin{},false}
func upgradePair18(old,next ProfilePin)bool{
 return pin18(next)&&old.Arch==next.Arch&&old.Backend==next.Backend&&old.Loader==next.Loader&&((next.ID==mono18&&old.ID=="ra08-mono-x64")||(next.ID==il2cpp18&&(old.ID==il2cppOriginal||old.ID==il2cpp17)))
}

func inspect18(data string,r *Report){
 if r.Architecture!="x64"{return}
 if r.Version=="2020.3.17f1"&&r.Backend=="Mono"{
  pack:=filepath.Join(data,"StreamingAssets","Initialpack","common-data.tp")
  if bytes.Equal(header(pack,3),[]byte{'T','P',1})&&isDirectory(filepath.Join(data,"StreamingAssets","Data")){
   r.Specialized18="dangan";r.Evidence=append(r.Evidence,"Unity R18: TP v1 + DAT, perfil Danganronpa")
  }
 }
 if r.Version=="2019.4.31f1"&&r.Backend=="IL2CPP"{
  matches,_:=filepath.Glob(filepath.Join(data,"StreamingAssets","aa","StandaloneWindows64","localize_assets_all_*.bundle"))
  if len(matches)==1&&bytes.Equal(header(matches[0],8),[]byte("UnityFS\x00")){
   r.Specialized18="overlord";r.Evidence=append(r.Evidence,"Unity R18: UnityFS localize_assets, perfil OVERLORD")
  }
 }
}
