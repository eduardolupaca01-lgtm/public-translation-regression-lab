package unityra

import (
 "bytes"
 "errors"
 "os"
 "path/filepath"
 "strings"
)

const legacy14="ra08-mono-x86-legacy-r14"
const corlib14="ra08-mono-x86-corlib-r14"
const legacy15="ra08-mono-x86-legacy-r15"
const corlib15="ra08-mono-x86-corlib-r15"
const legacy16="ra08-mono-x86-legacy-r16"
const corlib16="ra08-mono-x86-corlib-r16"

// A missing name in a verified managed assembly is conclusive evidence
// of stripping. Presence alone does not certify its implementation.
func inspectCorlib(data string,r *Report){
 if r.Version!="2021.3.45f1"||r.Backend!="Mono"||r.Architecture!="x86"{return}
 managed:=filepath.Join(data,"Managed")
 for _,item:=range []struct{file string;names []string}{
  {"mscorlib.dll",[]string{"MethodBody"}},
  {"System.dll",[]string{"TraceEventCache","SortedDictionary`2","FileVersionInfo","ProcessModule"}},
  {"System.Core.dll",[]string{"IGrouping`2"}},
 }{
  p:=filepath.Join(managed,item.file)
  if !strings.HasPrefix(clrMetadataVersion(p),"v4."){return}
  st,e:=safeStat(p);if e!=nil||st.Size()>64<<20{return}
  raw,e:=os.ReadFile(p);if e!=nil{return}
  for _,name:=range item.names{if !bytes.Contains(raw,append([]byte(name),0)){r.MonoStripped=true;r.Evidence=append(r.Evidence,"Mono CLR4: tipo ausente "+item.file+"/"+name)}}
 }
 if r.MonoStripped{r.Warnings=append(r.Warnings,"UNITY_RA_MONO_CORLIB_STRIPPED: se requiere perfil de bibliotecas completas Windows.")}
}

func pin14(p ProfilePin)bool{
 return p.Backend=="Mono"&&p.Arch=="x86"&&p.Loader=="bepinex5-mono"&&validDigest(p.ArchiveSHA256)&&p.AcceptanceSHA256==""&&
  ((p.ID==legacy14||p.ID==legacy15||p.ID==legacy16)&&p.Version=="2017.2.0f3"||(p.ID==corlib14||p.ID==corlib15||p.ID==corlib16)&&p.Version=="2021.3.45f1")
}
func match14(r Report,p ProfilePin)bool{
 return pin14(p)&&r.State=="candidate-detected"&&r.Version==p.Version&&r.Backend==p.Backend&&r.Architecture==p.Arch&&
  ((p.ID==legacy14||p.ID==legacy15||p.ID==legacy16)&&r.TransitionalMono35||(p.ID==corlib14||p.ID==corlib15||p.ID==corlib16)&&r.MonoStripped)
}

// The old archives remain authorized for restore. Only installation prefers the
// new precisely selected build. Never treat an old receipt as authority.
func preferred14(r Report,pins []ProfilePin)(ProfilePin,bool){
 for _,p:=range pins{if (p.ID==legacy16||p.ID==corlib16)&&match14(r,p){return p,true}}
 for _,p:=range pins{if (p.ID==legacy15||p.ID==corlib15)&&match14(r,p){return p,true}}
 for _,p:=range pins{if match14(r,p){return p,true}}
 return ProfilePin{},false
}
func upgradePair(old,next ProfilePin)bool{
 return old.ID=="ra08-mono-x86-legacy"&&next.ID==legacy14||
        old.ID=="ra08-mono-x86"&&next.ID==corlib14||
        (old.ID=="ra08-mono-x86-legacy"||old.ID==legacy14)&&next.ID==legacy15||
        (old.ID=="ra08-mono-x86"||old.ID==corlib14)&&next.ID==corlib15||
        (old.ID=="ra08-mono-x86-legacy"||old.ID==legacy14||old.ID==legacy15)&&next.ID==legacy16||
        (old.ID=="ra08-mono-x86"||old.ID==corlib14||old.ID==corlib15)&&next.ID==corlib16
}
func CheckRevisionUpgrade(exe string,old,next *AdapterPackage)error{
 if old==nil||next==nil||!upgradePair(old.pin,next.pin)||!match14(Inspect(exe),next.pin){return errors.New("REVISION_UPGRADE_NOT_APPLICABLE")}
 if e:=authorizedAdapter(old);e!=nil{return e}
 if e:=authorizedAdapter(next);e!=nil{return e}
 if e:=gameClosed(exe);e!=nil{return e}
 state:=InspectDeployment(exe,old)
 if state.State!="files-installed"&&state.State!="restored-or-staged"&&state.State!="interrupted"{return errors.New("REVISION_UPGRADE_OLD_NOT_VERIFIED")}
 return nil
}

// Keep old sidecar and generated loader files intact, but do not move unknown
// plugins or unmanaged paths out of the game. Restoration proves every link.
func UpgradeRevision(exe string,old,next *AdapterPackage)(string,error){
 if e:=CheckRevisionUpgrade(exe,old,next);e!=nil{return "",e}
 root:=filepath.Dir(exe)
 if e:=RestoreVerified(exe,old);e!=nil{return "",e}
 if e:=gameClosed(exe);e!=nil{return "",e}
 loader:=filepath.Join(root,"BepInEx")
 if !absent(loader){
  if !isDirectory(loader){return "",errors.New("REVISION_UPGRADE_LOADER_UNSAFE")}
  e:=filepath.WalkDir(loader,func(p string,d os.DirEntry,err error)error{
   if err!=nil{return err}
   st,e:=safeStat(p);if e!=nil{return e}
   rel,e:=filepath.Rel(loader,p);if e!=nil{return e}
   rel=filepath.ToSlash(rel)
   if st.IsDir(){switch rel{case ".","core","patchers","plugins","plugins/UnityRA","config","cache","unstripped_corlib":return nil};return errors.New("REVISION_UPGRADE_FOREIGN_DIRECTORY")}
   if !st.Mode().IsRegular(){return errors.New("REVISION_UPGRADE_FOREIGN_FILE")}
   switch rel{case "LogOutput.log","LogOutput.txt","config/BepInEx.cfg","config/pe.servidor.unityra.cfg","cache/chainloader_typeloader.dat","cache/chainloader_typeloader.cache","cache/harmony_interop_cache.dat":return nil}
   return errors.New("REVISION_UPGRADE_FOREIGN_FILE")
  })
  if e!=nil{return "",e}
 }
 backup,e:=os.MkdirTemp(root,"IA Traductora respaldo Unity-");if e!=nil{return "",errors.New("REVISION_UPGRADE_BACKUP_FAILED")}
 if e=gameClosed(exe);e!=nil{return "",e}
 if !absent(loader){if e=os.Rename(loader,filepath.Join(backup,"BepInEx"));e!=nil{return "",errors.New("REVISION_UPGRADE_LOADER_BACKUP_FAILED")}}
 if e=os.Rename(stagePath(root),filepath.Join(backup,deploymentDir));e!=nil{return "",errors.New("REVISION_UPGRADE_STAGE_BACKUP_FAILED")}
 return backup,nil
}

func allowedCorlib(name string,p ProfilePin)bool{
 if (p.ID!=corlib14&&p.ID!=corlib15&&p.ID!=corlib16)||!strings.HasPrefix(name,"BepInEx/unstripped_corlib/"){return false}
 switch strings.TrimPrefix(name,"BepInEx/unstripped_corlib/"){
 case "mscorlib.dll","System.dll","System.Core.dll","System.Configuration.dll","System.Xml.dll","System.Numerics.dll","System.Drawing.dll","Mono.Security.dll","System.Runtime.Serialization.dll","System.Xml.Linq.dll","System.Data.dll","System.Security.dll","netstandard.dll","MONO-LICENSE.txt","SOURCE.txt":return true
 }
 return false
}


// Copy only the read-only verified snapshot candidate; the worker independently
// validates its SQLite schema, game identity and integrity before loading it.
func CarryRevisionMemory(exe,backup string){
 if backup==""||!isDirectory(backup){return}
 oldStage:=filepath.Join(backup,deploymentDir);newStage:=stagePath(filepath.Dir(exe))
 if !isDirectory(oldStage)||!isDirectory(newStage){return}
 oldReceipt,e:=readReceipt(oldStage);if e!=nil{return}
 newReceipt,e:=readReceipt(newStage);if e!=nil||oldReceipt.GameSHA256!=newReceipt.GameSHA256{return}
 source:=filepath.Join(oldStage,"translation-memory-v1.backup.sqlite3")
 st,e:=safeStat(source);if e!=nil||!st.Mode().IsRegular()||st.Size()<100||st.Size()>64<<20{return}
 raw,e:=os.ReadFile(source);if e!=nil||int64(len(raw))!=st.Size()||!bytes.HasPrefix(raw,[]byte("SQLite format 3\x00")){return}
 _=writeNew(filepath.Join(newStage,"translation-memory-v1.migration.sqlite3"),raw)
}
