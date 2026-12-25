package unityra

import (
 "errors"
 "os"
 "path/filepath"
 "strings"
)

const il2cpp17 = "ra08-il2cpp-x64-r17"
const il2cppOriginal = "ra08-il2cpp-x64"

// Retain the original profile for verified restoration; new installations
// prefer the new IL2CPP adapter. The runtime itself scopes its safety fix
// to Unity 2023.2. The earlier supported version policy is unchanged.
func pin17(p ProfilePin) bool {
 return p.ID==il2cpp17 && p.Version=="6000.0.0f1" && p.Backend=="IL2CPP" &&
   p.Arch=="x64" && p.Loader=="bepinex6-il2cpp" &&
   validDigest(p.ArchiveSHA256) && p.AcceptanceSHA256==""
}
func match17(r Report,p ProfilePin) bool {
 return pin17(p) && r.State=="candidate-detected" && experimentalReportVersion(r) &&
   r.Backend==p.Backend && r.Architecture==p.Arch && CandidateLoader(r)==p.Loader
}
func preferred17(r Report,pins []ProfilePin)(ProfilePin,bool) {
 for _,p:=range pins { if match17(r,p) { return p,true } }
 return ProfilePin{},false
}
func upgradePair17(old,next ProfilePin)bool {
 return old.ID==il2cppOriginal && old.Backend=="IL2CPP" && old.Arch=="x64" &&
   old.Loader=="bepinex6-il2cpp" && pin17(next)
}

// Only owned original files or recognisable loader-generated paths may be
// backed up. Foreign plugins/configuration or reparse points block the
// upgrade before owned links are removed. Nothing in these trees is deleted.
func inspectR17Loader(root string,old *AdapterPackage)error{
 if old==nil {return errors.New("REVISION_UPGRADE_OLD_NOT_VERIFIED")}
 owned:=map[string]bool{}
 parents:=map[string]bool{}
 for _,f:=range old.files{
  owned[f.Name]=true
  for d:=filepath.ToSlash(filepath.Dir(filepath.FromSlash(f.Name)));d!=".";d=filepath.ToSlash(filepath.Dir(filepath.FromSlash(d))){parents[d]=true}
 }
 generated:=func(n string)bool {
  for _,d:=range []string{"BepInEx/interop","BepInEx/unity-libs","BepInEx/cache"} {
   if n==d||strings.HasPrefix(n,d+"/"){return true}
  }
  return false
 }
 count:=0
 for _,head:=range []string{"BepInEx","dotnet"}{
  start:=filepath.Join(root,head)
  if absent(start){continue}
  if !isDirectory(start){return errors.New("REVISION_UPGRADE_LOADER_UNSAFE")}
  e:=filepath.WalkDir(start,func(p string,d os.DirEntry,err error)error{
   if err!=nil{return err}
   count++;if count>20000{return errors.New("REVISION_UPGRADE_LOADER_LIMIT")}
   st,e:=safeStat(p);if e!=nil{return e}
   rel,e:=filepath.Rel(root,p);if e!=nil{return e};n:=filepath.ToSlash(rel)
   if st.IsDir(){
    if n==head||parents[n]||generated(n)||n=="BepInEx/config"||n=="BepInEx/patchers"{return nil}
    return errors.New("REVISION_UPGRADE_FOREIGN_DIRECTORY")
   }
   if !st.Mode().IsRegular(){return errors.New("REVISION_UPGRADE_FOREIGN_FILE")}
   if owned[n]||generated(n){return nil}
   switch n{
   case "BepInEx/LogOutput.log","BepInEx/LogOutput.txt","BepInEx/ErrorLog.log","BepInEx/ErrorLog.txt","BepInEx/config/BepInEx.cfg","BepInEx/config/pe.servidor.unityra.cfg":return nil
   }
   return errors.New("REVISION_UPGRADE_FOREIGN_FILE")
  })
  if e!=nil{return e}
 }
 return nil
}
func upgradeR17(exe string,old *AdapterPackage)(string,error){
 root:=filepath.Dir(exe)
 if e:=inspectR17Loader(root,old);e!=nil{return "",e}
 backup,e:=os.MkdirTemp(root,"IA Traductora respaldo Unity-")
 if e!=nil{return "",errors.New("REVISION_UPGRADE_BACKUP_FAILED")}
 // Remove only verified owned hardlinks, keeping their sidecar payload.
 if e=RestoreVerified(exe,old);e!=nil{return "",e}
 if e=gameClosed(exe);e!=nil{return "",e}
 if e=inspectR17Loader(root,old);e!=nil{return "",e}
 moved:=[]string{}
 // The old loader caches and .NET folder are kept intact in the backup.
 // If a rename fails, restore any folders already moved.
 rollback:=func(){
  for i:=len(moved)-1;i>=0;i--{n:=moved[i];_ = os.Rename(filepath.Join(backup,n),filepath.Join(root,n))}
 }
 for _,n:=range []string{"BepInEx","dotnet",deploymentDir}{
  if e=gameClosed(exe);e!=nil{rollback();return "",e}
  from:=filepath.Join(root,n)
  if absent(from){if n==deploymentDir{rollback();return "",errors.New("REVISION_UPGRADE_STAGE_BACKUP_FAILED")};continue}
  if !isDirectory(from){rollback();return "",errors.New("REVISION_UPGRADE_LOADER_UNSAFE")}
  if e=os.Rename(from,filepath.Join(backup,n));e!=nil{rollback();return "",errors.New("REVISION_UPGRADE_LOADER_BACKUP_FAILED")}
  moved=append(moved,n)
 }
 return backup,nil
}
