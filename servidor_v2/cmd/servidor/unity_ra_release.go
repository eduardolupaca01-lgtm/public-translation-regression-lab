package main

import (
 "archive/zip"
 "context"
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "errors"
 "io"
 "os"
 "time"
 "servidor-v2/unity_ra"
)

type raPackageAudit struct{
 Schema string `json:"schema"`
 Mode string `json:"mode"`
 VerifiedFiles int `json:"verified_files"`
 SharedEngineFiles int `json:"shared_engine_files"`
 MonoProfiles int `json:"mono_profiles"`
 IL2CPPProfiles int `json:"il2cpp_profiles"`
 UnityEnabled bool `json:"unity_enabled"`
 ExperimentalProfiles int `json:"experimental_profiles,omitempty"`
}
func raVerifyZipFile(z *zip.File,want string)error{
 if z==nil||!z.Mode().IsRegular()||z.UncompressedSize64>uint64(maxArchive){return errors.New("AUDIT_ENTRY_INVALID")}
 r,e:=z.Open();if e!=nil{return errors.New("AUDIT_ENTRY_OPEN")};defer r.Close()
 h:=sha256.New();n,e:=io.Copy(h,io.LimitReader(r,int64(z.UncompressedSize64)+1))
 if e!=nil||n!=int64(z.UncompressedSize64)||hex.EncodeToString(h.Sum(nil))!=want{return errors.New("AUDIT_ENTRY_SHA")}
 return nil
}
// Audit the same appended ZIP reader used by all five panel routes. This
// does not execute a worker, loader, or game; it is not runtime acceptance.
func raAuditPackage(pkg *packageReader,requireUnity bool)(raPackageAudit,error){
 a:=raPackageAudit{Schema:"unity-ra-package-audit-v1",Mode:"integration-only"}
 if pkg==nil{return a,errors.New("AUDIT_PACKAGE_UNAVAILABLE")}
 sources,e:=raEngineSources(pkg);if e!=nil{return a,e};a.SharedEngineFiles=len(sources)
 required:=[]string{"IATraductora.exe","IATraductora.js","vxace-helper.exe","vxace/IATraductoraVXACE.rb",xpLauncherAsset,xpPluginAsset}
 for _,n:=range webHostFiles{required=append(required,"webhost/"+n)}
 for _,name:=range required{z:=pkg.files[name];if z==nil||z.UncompressedSize64==0{return a,errors.New("AUDIT_EXISTING_ENGINE_ASSET_MISSING")}}
 for _,name:=range mvJSONRequiredRuntime{z:=pkg.jsonFiles[name];if z==nil||z.UncompressedSize64==0{return a,errors.New("AUDIT_JSON_RUNTIME_MISSING")}}
 for name,h:=range pkg.manifest.Files{if e=raVerifyZipFile(pkg.files[name],h);e!=nil{return a,e};a.VerifiedFiles++}
 for name,h:=range pkg.jsonSHA{if e=raVerifyZipFile(pkg.jsonFiles[name],h);e!=nil{return a,e};a.VerifiedFiles++}
 pins,e:=unityra.InstallProfiles();if e!=nil{return a,e}
 for _,pin:=range pins{
  if _,e=raAdapterFromPackage(pkg,pin);e!=nil{return a,e}
  if unityra.IsExperimentalPin(pin){a.ExperimentalProfiles++}else if pin.Backend=="Mono"{a.MonoProfiles++}else if pin.Backend=="IL2CPP"{a.IL2CPPProfiles++}
 }
 a.UnityEnabled=len(pins)>0
 if requireUnity{
  if a.ExperimentalProfiles>0||a.MonoProfiles==0||a.IL2CPPProfiles==0{return a,errors.New("AUDIT_UNITY_CERTIFICATION_INCOMPLETE")}
  a.Mode="certified-catalog-package"
 }else if a.ExperimentalProfiles>0{a.Mode="experimental-catalog-package"}else if a.UnityEnabled{a.Mode="certified-profiles-present"}
 return a,nil
}
func raCommand(action,exe,packagePath string,requireUnity bool)(string,error){
 if action=="unity-ra-inspect"{
  r:=unityra.Inspect(exe);out:=r.Summary()
  if r.State=="candidate-detected"{
   ctx,cancel:=context.WithTimeout(context.Background(),30*time.Second);defer cancel()
   out+="\r\n"+unityra.ScanResources(ctx,exe).Summary()
  }
  return out,nil
 }
 var e error
 if packagePath==""{packagePath,e=os.Executable();if e!=nil{return "",errors.New("PACKAGE_EXE_UNAVAILABLE")}}
 pkg,e:=readPackage(packagePath);if e!=nil{return "",errors.New("PACKAGE_INVALID")};defer pkg.Close()
 if action=="unity-ra-package-audit"{r,e:=raAuditPackage(pkg,requireUnity);if e!=nil{return "",e};b,e:=json.Marshal(r);return string(b),e}
 var pin unityra.ProfilePin
 switch action{
 case "unity-ra-install":pin,e=unityra.InstallProfile(unityra.Inspect(exe))
 case "unity-ra-status","unity-ra-restore":
  var id string;id,e=unityra.ReadDeploymentID(exe);if e==nil{pin,e=unityra.InstallProfileByID(id)}
 default:return "",errors.New("COMMAND_INVALID")
 }
 if e!=nil{return "",e}
 if action=="unity-ra-install"{if e=raInstallFromPackage(exe,pkg,pin);e!=nil{return "",e};return "IA_UNITY_RA_INSTALACION_ARCHIVOS_VERIFICADA",nil}
 a,e:=raAdapterFromPackage(pkg,pin);if e!=nil{return "",e}
 if action=="unity-ra-restore"{if e=unityra.RestoreVerified(exe,a);e!=nil{return "",e};return "IA_UNITY_RA_RESTAURACION_VERIFICADA",nil}
 return unityra.InspectDeployment(exe,a).Summary()+"\r\n"+unityra.PreparationSummary(exe),nil
}
