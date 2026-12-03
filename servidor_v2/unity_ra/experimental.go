package unityra

import (
 "bytes"
 "encoding/json"
 "errors"
 _ "embed"
 "io"
 "regexp"
)

// Build authorization is separate from runtime certification. An ordinary
// source build has an empty catalog, so cannot activate an experimental loader.
//go:embed experimental_profiles.json
var experimentalCatalog []byte
var experimentalPins=readExperimentalPins(experimentalCatalog)
var experimentalVersion=regexp.MustCompile("^(2019\\.4|2020\\.3|2021\\.3|2022\\.3)\\.[0-9]{1,4}f[0-9]{1,5}$")

// These two Unity 6 revisions were reported by the owner as Mono x64.
// Authorize a trial with the verified native package, not a compatibility
// certificate or an open-ended exception for future Unity releases.
func experimentalReportVersion(r Report)bool{
 if experimentalVersion.MatchString(r.Version){return true}
 switch r.Version{
 case "6000.0.85f2","6000.3.17f1":
  return r.Backend=="Mono"&&r.Architecture=="x64"&&r.Family=="unity-6-and-later"
 default:return false
 }
}

type experimentalBuild struct{
 ID,Version,Backend,Arch,Loader,ArchiveSHA256,BuildEvidenceSHA256 string
}
func IsExperimentalPin(p ProfilePin)bool{
 return (p.Arch=="x86"||p.Arch=="x64")&&p.ID=="ra08-mono-"+p.Arch&&p.Version=="2019.4.40f1"&&p.Backend=="Mono"&&p.Loader=="bepinex5-mono"&&validDigest(p.ArchiveSHA256)&&p.AcceptanceSHA256==""
}
func readExperimentalPins(raw []byte)[]ProfilePin{
 var builds []experimentalBuild
 d:=json.NewDecoder(bytes.NewReader(raw));d.DisallowUnknownFields()
 if d.Decode(&builds)!=nil||builds==nil||len(builds)>2{return nil}
 var extra any;if d.Decode(&extra)!=io.EOF{return nil}
 out:=make([]ProfilePin,0,len(builds));seen:=map[string]bool{}
 for _,b:=range builds{
  p:=ProfilePin{b.ID,b.Version,b.Backend,b.Arch,b.Loader,b.ArchiveSHA256,""}
  if !IsExperimentalPin(p)||!validDigest(b.BuildEvidenceSHA256)||seen[p.ID]{return nil}
  seen[p.ID]=true;out=append(out,p)
 }
 return out
}
func InstallProfiles()([]ProfilePin,error){
 if releasePins==nil||experimentalPins==nil{return nil,errors.New("PROFILE_CATALOG_INVALID")}
 out:=append([]ProfilePin{},releasePins...)
 return append(out,experimentalPins...),nil
}
func InstallProfile(r Report)(ProfilePin,error){
 if _,e:=InstallProfiles();e!=nil{return ProfilePin{},e}
 p,e:=CertifiedProfile(r);if e==nil{return p,nil}
 if e.Error()!="PROFILE_NOT_CERTIFIED"{return ProfilePin{},e}
 p,e=resolveProfile(r,experimentalPins);if e==nil{return p,nil}
 if e.Error()=="PROFILE_NOT_CERTIFIED"{return ProfilePin{},errors.New("PROFILE_NOT_AVAILABLE")}
 return ProfilePin{},e
}
func InstallProfileByID(id string)(ProfilePin,error){
 pins,e:=InstallProfiles();if e!=nil{return ProfilePin{},e}
 for _,p:=range pins{if p.ID==id{return p,nil}}
 return ProfilePin{},errors.New("PROFILE_NOT_AVAILABLE")
}
func authorizedAdapter(a *AdapterPackage)error{
 if a==nil{return errors.New("ADAPTER_NOT_AVAILABLE")}
 p,e:=InstallProfileByID(a.pin.ID);if e!=nil{return e}
 if p!=a.pin{return errors.New("ADAPTER_PROFILE_NOT_AUTHORIZED")}
 return nil
}
