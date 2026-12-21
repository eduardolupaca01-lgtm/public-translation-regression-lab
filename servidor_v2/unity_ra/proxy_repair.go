package unityra

import (
 "bytes"
 "encoding/json"
 "errors"
 "os"
 "path/filepath"
 "reflect"
)

const repairJournalName="activation-repair-v1.json"
type proxyRepairJournal struct{
 Schema string
 OldReceipt,NewReceipt,OldOwner,NewOwner []byte
}
func absent(path string)bool{_,e:=os.Lstat(path);return os.IsNotExist(e)}
func versionImported(exe string)bool{
 for _,p:=range []string{exe,filepath.Join(filepath.Dir(exe),"UnityPlayer.dll")}{
  if p!=exe&&!isRegular(p){continue}
  names,e:=importedProxyNames(p);if e!=nil{return false}
  if names["version.dll"]{return true}
 }
 return false
}
func repairRead(stage,name string,limit int64)([]byte,error){return readPreparationFile(filepath.Join(stage,name),limit)}
func repairOwner(stage string,raw []byte,r deploymentReceipt,dep []byte)(preparationOwner,error){
 var o preparationOwner
 if json.Unmarshal(raw,&o)!=nil||o.Schema!="unity-ra-translation-owner-v1"||o.GameSHA!=r.GameSHA256||o.Profile!=r.Profile||o.DeploymentSHA!=sha(dep)||!validDigest(o.PlanSHA)||len(o.Engine)==0||len(o.Engine)>128{return o,errors.New("ACTIVATION_OWNER_INVALID")}
 b,e:=repairRead(stage,"preparation-v1.json",maxPlanBytes);if e!=nil||sha(b)!=o.PlanSHA{return o,errors.New("ACTIVATION_PLAN_CHANGED")}
 if e=verifyEngineTree(filepath.Join(stage,"engine"),o.Engine);e!=nil{return o,e}
 for n,want:=range o.Engine{
  if !IsEngineAssetName(n)||!validDigest(want){return o,errors.New("ACTIVATION_ENGINE_INVALID")}
  h,_,e:=digestFile(destination(filepath.Join(stage,"engine"),n),maxEngineBytes)
  if e!=nil||h!=want{return o,errors.New("ACTIVATION_ENGINE_CHANGED")}
 }
 return o,nil
}
func newRepairJournal(exe string,a *AdapterPackage)(proxyRepairJournal,error){
 var j proxyRepairJournal
 root:=filepath.Dir(exe);stage:=stagePath(root)
 r,e:=validateReceipt(exe,a);if e!=nil{return j,e}
 if activationName(a)!="winhttp.dll"||!versionImported(exe)||!absent(filepath.Join(root,"version.dll")){return j,errors.New("ACTIVATION_ALTERNATIVE_UNAVAILABLE")}
 present,missing,e:=recoveryFiles(exe,a);if e!=nil||missing!=0{return j,errors.New("ACTIVATION_FILES_NOT_VERIFIED")}
 for _,v:=range present{if !v{return j,errors.New("ACTIVATION_FILES_NOT_VERIFIED")}}
 // The target must be free of foreign loaders. Never overwrite an existing DLL.
 if e=checkResumeRoot(root,a);e!=nil{return j,e}
 if !absent(filepath.Join(stage,"native-boot-v1.json"))||!absent(filepath.Join(stage,"translation-status-v1.json")){return j,errors.New("ACTIVATION_BOOT_ALREADY_OBSERVED")}
 before,e:=repairRead(stage,receiptName,maxReceipt);if e!=nil{return j,e}
 oldOwner,e:=repairRead(stage,"translation-owner-v1.json",maxReceipt);if e!=nil{return j,e}
 owner,e:=repairOwner(stage,oldOwner,r,before);if e!=nil{return j,e}
 next,e:=bindActivationName(a,"version.dll");if e!=nil{return j,e}
 r.Files=next.files;after,e:=json.Marshal(r);if e!=nil{return j,e}
 owner.DeploymentSHA=sha(after);newOwner,e:=json.Marshal(owner);if e!=nil{return j,e}
 return proxyRepairJournal{"unity-ra-proxy-repair-v1",before,after,oldOwner,newOwner},nil
}
func readRepairJournal(exe string,a *AdapterPackage)(proxyRepairJournal,error){
 stage:=stagePath(filepath.Dir(exe));p:=filepath.Join(stage,repairJournalName)
 if absent(p){
  bound,e:=bindActivation(exe,a);if e!=nil{return proxyRepairJournal{},e}
  return newRepairJournal(exe,bound)
 }
 var j proxyRepairJournal
 raw,e:=repairRead(stage,repairJournalName,4*maxReceipt);if e!=nil||json.Unmarshal(raw,&j)!=nil||j.Schema!="unity-ra-proxy-repair-v1"{return j,errors.New("ACTIVATION_JOURNAL_INVALID")}
 return j,nil
}
func checkRepairJournal(exe string,a *AdapterPackage,j proxyRepairJournal)(*AdapterPackage,error){
 // Re-derive both manifests from the pinned package; a journal is not authority.
 root:=filepath.Dir(exe);stage:=stagePath(root)
 old,e:=bindActivationName(a,"winhttp.dll");if e!=nil{return nil,e}
 next,e:=bindActivationName(old,"version.dll");if e!=nil{return nil,e}
 var r0,r1 deploymentReceipt
 if json.Unmarshal(j.OldReceipt,&r0)!=nil||json.Unmarshal(j.NewReceipt,&r1)!=nil||r0.Schema!="unity-ra-deployment-v1"||r0.Profile!=a.pin.ID||r0.ArchiveSHA256!=a.pin.ArchiveSHA256||r0.EXE!=filepath.Base(exe)||!reflect.DeepEqual(r0.Files,old.files){return nil,errors.New("ACTIVATION_JOURNAL_INVALID")}
 expected:=r0;expected.Files=next.files
 if !reflect.DeepEqual(expected,r1)||!versionImported(exe){return nil,errors.New("ACTIVATION_JOURNAL_INVALID")}
 h,_,e:=digestFile(exe,maxGameEXE);if e!=nil||h!=r0.GameSHA256{return nil,errors.New("ACTIVATION_GAME_CHANGED")}
 o,e:=repairOwner(stage,j.OldOwner,r0,j.OldReceipt);if e!=nil{return nil,e}
 o.DeploymentSHA=sha(j.NewReceipt)
 var after preparationOwner
 if json.Unmarshal(j.NewOwner,&after)!=nil||!reflect.DeepEqual(o,after){return nil,errors.New("ACTIVATION_OWNER_INVALID")}
 for _,rec:=range []struct{name string;before,after []byte}{{receiptName,j.OldReceipt,j.NewReceipt},{"translation-owner-v1.json",j.OldOwner,j.NewOwner}}{
  b,e:=repairRead(stage,rec.name,maxReceipt);if e!=nil||(!bytes.Equal(b,rec.before)&&!bytes.Equal(b,rec.after)){return nil,errors.New("ACTIVATION_RECEIPT_CHANGED")}
 }
 // All other active links and staged payload bytes must still be exact. The
 // old and alternative proxy are inspected above and below as a single slot.
 for i,f:=range old.files{
  src:=stagedFile(stage,i);ok,e:=verifiedExisting(src,f.SHA256,f.Size,maxAdapterFile)
  if e!=nil||!ok{return nil,errors.New("ACTIVATION_PAYLOAD_CHANGED")}
  names:=[]string{f.Name};if f.Name=="winhttp.dll"{names=append(names,"version.dll")}
  count:=0
  for _,n:=range names{
   exists,e:=targetPresence(root,n);if e!=nil{return nil,e}
   if !exists{continue}
   count++;s,e:=safeStat(src);if e!=nil{return nil,e}
   hs,d,e:=digestFile(destination(root,n),maxAdapterFile)
   if e!=nil||hs!=f.SHA256||!os.SameFile(s,d){return nil,errors.New("ACTIVATION_FOREIGN_DLL")}
  }
  if f.Name=="winhttp.dll"{if count>1{return nil,errors.New("ACTIVATION_TWO_PROXIES")}}else if count!=1{return nil,errors.New("ACTIVATION_FILES_NOT_VERIFIED")}
 }
 return next,nil
}
func replaceRepairRecord(stage,name string,before,after []byte)error{
 path:=filepath.Join(stage,name);raw,e:=repairRead(stage,name,maxReceipt)
 if e!=nil{return e};if bytes.Equal(raw,after){return nil}
 if !bytes.Equal(raw,before){return errors.New("ACTIVATION_RECEIPT_CHANGED")}
 f,e:=os.CreateTemp(stage,".ra-staging-repair-*.tmp");if e!=nil{return e}
 tmp:=f.Name();defer os.Remove(tmp)
 _,e=f.Write(after);if e==nil{e=f.Sync()};ce:=f.Close()
 if e!=nil||ce!=nil{return errors.New("ACTIVATION_RECORD_WRITE")}
 current,e:=repairRead(stage,name,maxReceipt);if e!=nil||!bytes.Equal(current,before){return errors.New("ACTIVATION_RECEIPT_CHANGED")}
 if e=os.Rename(tmp,path);e!=nil{return errors.New("ACTIVATION_RECORD_REPLACE")}
 return nil
}
func proxyRepairCandidate(exe string,a *AdapterPackage)bool{
 if a==nil||a.pin.Backend!="Mono"||activationName(a)!="winhttp.dll"||!versionImported(exe){return false}
 stage:=stagePath(filepath.Dir(exe))
 if !isDirectory(stage){return false}
 if !absent(filepath.Join(stage,repairJournalName)){return true}
 r,e:=readReceipt(stage);if e!=nil{return false}
 for _,f:=range r.Files{if f.Name=="winhttp.dll"{
  return isRegular(filepath.Join(filepath.Dir(exe),"winhttp.dll"))&&absent(filepath.Join(stage,"native-boot-v1.json"))&&absent(filepath.Join(stage,"translation-status-v1.json"))&&absent(filepath.Join(filepath.Dir(exe),"version.dll"))
 }}
 return false
}
func CheckProxyRepairReady(exe string,a *AdapterPackage)error{
 if !proxyRepairCandidate(exe,a){return errors.New("ACTIVATION_ALTERNATIVE_UNAVAILABLE")}
 if e:=authorizedAdapter(a);e!=nil{return e}
 if e:=gameClosed(exe);e!=nil{return e}
 j,e:=readRepairJournal(exe,a);if e!=nil{return e}
 _,e=checkRepairJournal(exe,a,j);return e
}
func repairProxyWithGuard(exe string,a *AdapterPackage,guard closeGuard)error{
 if e:=guard(exe);e!=nil{return e}
 root:=filepath.Dir(exe);stage:=stagePath(root)
 unlock,e:=lockDeployment(stage);if e!=nil{return e};defer unlock()
 if e=guard(exe);e!=nil{return e}
 j,e:=readRepairJournal(exe,a);if e!=nil{return e}
 next,e:=checkRepairJournal(exe,a,j);if e!=nil{return e}
 journal:=filepath.Join(stage,repairJournalName)
 raw,e:=json.Marshal(j);if e!=nil{return e}
 if absent(journal){if e=publishBytes(journal,raw);e!=nil{return e}}
 // Deactivate first, change the two linked records, activate last. An
 // interruption leaves a verified journal with zero active proxy, retryable.
 if e=guard(exe);e!=nil{return e}
 if _,e=checkRepairJournal(exe,a,j);e!=nil{return e}
 old:=filepath.Join(root,"winhttp.dll")
 if !absent(old){if e=os.Remove(old);e!=nil{return errors.New("ACTIVATION_REMOVE_OWNED_PROXY")}}
 if e=replaceRepairRecord(stage,receiptName,j.OldReceipt,j.NewReceipt);e!=nil{return e}
 if e=replaceRepairRecord(stage,"translation-owner-v1.json",j.OldOwner,j.NewOwner);e!=nil{return e}
 if e=guard(exe);e!=nil{return e}
 if _,e=checkRepairJournal(exe,a,j);e!=nil{return e}
 dest:=filepath.Join(root,"version.dll")
 if absent(dest){if e=os.Link(stagedFile(stage,len(next.files)-1),dest);e!=nil{return errors.New("ACTIVATION_NEW_PROXY_LINK")}}
 if state:=InspectDeployment(exe,a);state.State!="files-installed"||activationName(next)!="version.dll"{return errors.New("ACTIVATION_REPAIR_VERIFICATION")}
 return os.Remove(journal)
}
func TryProxyRepair(exe string,a *AdapterPackage)(bool,error){
 if !proxyRepairCandidate(exe,a){return false,nil}
 if e:=authorizedAdapter(a);e!=nil{return true,e}
 return true,repairProxyWithGuard(exe,a,gameClosed)
}
