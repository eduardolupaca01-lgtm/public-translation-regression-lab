package unityra

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "reflect"
 "sort"
 "strings"
)

const deploymentDir="UnityRA"
const receiptName="deployment.json"
const maxGameEXE=int64(2<<30)
const maxReceipt=1<<20

type deploymentReceipt struct{
 Schema, Profile, ArchiveSHA256, EXE, GameSHA256 string
 Files []adapterFile
}
type DeploymentState struct{State,Code,Profile string;Present,Expected int}
func (s DeploymentState) Summary()string{
 return fmt.Sprintf("[UNITY_RA_%s] %s | Perfil: %s | Archivos propios: %d/%d",s.Code,s.State,s.Profile,s.Present,s.Expected)
}
func digestFile(p string,limit int64)(string,os.FileInfo,error){
 st,e:=safeStat(p);if e!=nil||!st.Mode().IsRegular()||st.Size()>limit{return "",nil,errors.New("FILE_UNSAFE_OR_LIMIT")}
 f,e:=os.Open(p);if e!=nil{return "",nil,e};defer f.Close()
 opened,e:=f.Stat();if e!=nil||!os.SameFile(st,opened)||st.Size()!=opened.Size(){return "",nil,errors.New("FILE_CHANGED")}
 h:=sha256.New();n,e:=io.Copy(h,io.LimitReader(f,limit+1));if e!=nil||n!=st.Size(){return "",nil,errors.New("FILE_CHANGED_OR_READ")}
 end,e:=f.Stat();if e!=nil||end.Size()!=st.Size()||!end.ModTime().Equal(st.ModTime()){return "",nil,errors.New("FILE_CHANGED")}
 return hex.EncodeToString(h.Sum(nil)),st,nil
}
func stagePath(root string)string{return filepath.Join(root,deploymentDir)}
func stagedFile(stage string,i int)string{return filepath.Join(stage,"payload",fmt.Sprintf("%04d.bin",i))}
func destination(root,name string)string{return filepath.Join(root,filepath.FromSlash(name))}
func targetPresence(root,relative string)(bool,error){
 if !safeAdapterName(relative)||!isDirectory(root){return false,errors.New("DESTINATION_UNSAFE")}
 parts:=strings.Split(relative,"/");current:=root
 for j,part:=range parts{
  entries,e:=os.ReadDir(current);if e!=nil{return false,errors.New("DESTINATION_UNREADABLE")}
  exists:=false
  for _,entry:=range entries{
   if !strings.EqualFold(entry.Name(),part){continue}
   if exists||entry.Name()!=part{return false,errors.New("DESTINATION_CASE_COLLISION")}
   exists=true
  }
  if !exists{return false,nil}
  current=filepath.Join(current,part)
  st,e:=safeStat(current);if e!=nil{return false,errors.New("DESTINATION_UNSAFE")}
  if j==len(parts)-1{if !st.Mode().IsRegular(){return false,errors.New("DESTINATION_NOT_FILE")};return true,nil}
  if !st.IsDir(){return false,errors.New("DESTINATION_PARENT_NOT_DIR")}
 }
 return false,nil
}
func freshRoot(root string)error{
 entries,e:=os.ReadDir(root);if e!=nil{return errors.New("GAME_ROOT_UNREADABLE")}
 for _,d:=range entries{if !permittedRoot(d.Name())||strings.EqualFold(d.Name(),deploymentDir){return errors.New("FOREIGN_LOADER_OR_PREVIOUS_STAGE")}}
 return nil
}
func ensureParents(root,name string)error{
 current:=root
 for _,s:=range strings.Split(relParent(name),"/"){
  if s=="."{continue}
  if !isDirectory(current){return errors.New("DESTINATION_PARENT_UNSAFE")}
  // Reject case aliases before creating or reusing the directory.
  entries,e:=os.ReadDir(current);if e!=nil{return e}
  for _,d:=range entries{if strings.EqualFold(d.Name(),s)&&d.Name()!=s{return errors.New("DESTINATION_CASE_COLLISION")}}
  current=filepath.Join(current,s)
  if e=os.Mkdir(current,0700);e!=nil&&!os.IsExist(e){return e}
  if !isDirectory(current){return errors.New("DESTINATION_PARENT_UNSAFE")}
 }
 return nil
}
func writeNew(p string,b []byte)error{
 f,e:=os.OpenFile(p,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return e}
 _,e=f.Write(b);if e==nil{e=f.Sync()};ce:=f.Close();if e==nil{e=ce}
 return e
}
func checkGame(exe string,p ProfilePin)(string,error){
 if !matchesPin(Inspect(exe),p){return "",errors.New("GAME_PROFILE_MISMATCH")}
 h,_,e:=digestFile(exe,maxGameEXE);return h,e
}
func readReceipt(stage string)(deploymentReceipt,error){
 var r deploymentReceipt
 f:=filepath.Join(stage,receiptName);st,e:=safeStat(f);if e!=nil||!st.Mode().IsRegular()||st.Size()>maxReceipt{return r,errors.New("RECEIPT_MISSING_OR_UNSAFE")}
 b,e:=os.ReadFile(f);if e!=nil||int64(len(b))!=st.Size(){return r,errors.New("RECEIPT_READ")}
 if json.Unmarshal(b,&r)!=nil||r.Schema!="unity-ra-deployment-v1"||!profileID.MatchString(r.Profile)||!validDigest(r.GameSHA256)||!validDigest(r.ArchiveSHA256)||len(r.Files)>maxAdapterEntries{return r,errors.New("RECEIPT_INVALID")}
 return r,nil
}
// ReadDeploymentID is a hint only. Never trust receipt data for deletion
// or approval before the exact trusted adapter package is reopened.
func ReadDeploymentID(exe string)(string,error){
 r,e:=readReceipt(stagePath(filepath.Dir(exe)));if e!=nil{return "",e};return r.Profile,nil
}
func validateReceipt(exe string,a *AdapterPackage)(deploymentReceipt,error){
 stage:=stagePath(filepath.Dir(exe));r,e:=readReceipt(stage);if e!=nil{return r,e}
 if r.Profile!=a.pin.ID||r.ArchiveSHA256!=a.pin.ArchiveSHA256||r.EXE!=filepath.Base(exe)||!reflect.DeepEqual(r.Files,a.files){return r,errors.New("RECEIPT_PACKAGE_MISMATCH")}
 // Restoration deliberately permits a changed resource tree but not a
 // replaced EXE; this prevents applying a journal to a different game.
 h,_,e:=digestFile(exe,maxGameEXE);if e!=nil||h!=r.GameSHA256{return r,errors.New("RECEIPT_GAME_MISMATCH")}
 return r,nil
}
// Verify every staged file and every existing destination before removing
// even one link. SHA alone is insufficient: require the same physical file.
func verifyDeployment(exe string,a *AdapterPackage)([]bool,error){
 if _,e:=validateReceipt(exe,a);e!=nil{return nil,e}
 root:=filepath.Dir(exe);stage:=stagePath(root);present:=make([]bool,len(a.files))
 for i,f:=range a.files{
  h,source,e:=digestFile(stagedFile(stage,i),maxAdapterFile)
  if e!=nil||h!=f.SHA256||source.Size()!=f.Size{return nil,errors.New("STAGED_PAYLOAD_CHANGED")}
  exists,e:=targetPresence(root,f.Name);if e!=nil{return nil,e}
  if !exists{continue}
  h,dst,e:=digestFile(destination(root,f.Name),maxAdapterFile)
  if e!=nil||h!=f.SHA256||!os.SameFile(source,dst){return nil,errors.New("DESTINATION_NOT_OWNED_OR_CHANGED")}
  present[i]=true
 }
 return present,nil
}
func InspectDeployment(exe string,a *AdapterPackage)DeploymentState{
 s:=DeploymentState{State:"blocked",Code:"DEPLOYMENT_UNVERIFIED"}
 if a==nil{return s};s.Profile=a.pin.ID;s.Expected=len(a.files)
 if _,e:=os.Lstat(stagePath(filepath.Dir(exe)));os.IsNotExist(e){s.State="not-installed";s.Code="NO_RECEIPT";return s}
 p,e:=verifyDeployment(exe,a);if e!=nil{s.Code=deploymentCode(e);return s}
 for _,v:=range p{if v{s.Present++}}
 switch s.Present{case 0:s.State="restored-or-staged";s.Code="NO_ACTIVE_FILES";case s.Expected:s.State="files-installed";s.Code="FILES_VERIFIED_RUNTIME_NOT_PROVEN";default:s.State="interrupted";s.Code="RECOVERY_AVAILABLE"}
 return s
}
func deploymentCode(e error)string{
 if e==nil{return "OK"}
 // Never copy OS paths or contents to user diagnostics.
 s:=e.Error();if len(s)>80{return "IO_OPERATION_FAILED"}
 for _,c:=range s{if !(c>='A'&&c<='Z'||c>='0'&&c<='9'||c=='_'){return "IO_OPERATION_FAILED"}}
 return s
}
type closeGuard func(string)error

// Only new files and verified hard links are created. The receipt exists
// before any activation link. A crash can leave a recoverable partial state.
func installWithGuard(exe string,a *AdapterPackage,guard closeGuard,after func(string)error)error{
 return installCore(exe,a,guard,after,nil)
}
func installCore(exe string,a *AdapterPackage,guard closeGuard,after func(string)error,before func(stage,gameSHA string)error)error{
 if a==nil||guard==nil{return errors.New("ADAPTER_NOT_AVAILABLE")}
 root:=filepath.Dir(exe);if !isDirectory(root){return errors.New("GAME_ROOT_UNSAFE")}
 gameSHA,e:=checkGame(exe,a.pin);if e!=nil{return e}
 if e=guard(exe);e!=nil{return e}
 if e=freshRoot(root);e!=nil{return e}
 stage:=stagePath(root)
 if e=os.Mkdir(stage,0700);e!=nil{return errors.New("STAGE_ALREADY_EXISTS")}
 lock,e:=lockDeployment(stage);if e!=nil{return e};defer lock()
 if e=os.Mkdir(filepath.Join(stage,"payload"),0700);e!=nil{return e}
 for i,f:=range a.files{
  raw,e:=a.read(f.Name);if e!=nil||sha(raw)!=f.SHA256{return errors.New("ADAPTER_ENTRY_SHA")}
  if e=writeNew(stagedFile(stage,i),raw);e!=nil{return errors.New("STAGE_WRITE_FAILED")}
 }
 receipt:=deploymentReceipt{"unity-ra-deployment-v1",a.pin.ID,a.pin.ArchiveSHA256,filepath.Base(exe),gameSHA,a.files}
 data,e:=json.Marshal(receipt);if e!=nil{return e};if len(data)>maxReceipt{return errors.New("RECEIPT_LIMIT")}
 if e=writeNew(filepath.Join(stage,receiptName),data);e!=nil{return errors.New("RECEIPT_WRITE_FAILED")}
 if before!=nil{
  if e=guard(exe);e!=nil{return e}
  if e=before(stage,gameSHA);e!=nil{return e}
 }
 // If interrupted after this point, keep the receipt and staged bytes.
 // The restore command can remove the exact links even after process exit.
 for i,f:=range a.files{
  if e=guard(exe);e!=nil{return e}
  if f.Name=="winhttp.dll"{if h,e:=checkGame(exe,a.pin);e!=nil||h!=gameSHA{return errors.New("GAME_CHANGED_DURING_INSTALL")}}
  exists,e:=targetPresence(root,f.Name);if e!=nil||exists{return errors.New("DESTINATION_CONFLICT")}
  if e=ensureParents(root,f.Name);e!=nil{return e}
  h,_,e:=digestFile(stagedFile(stage,i),maxAdapterFile);if e!=nil||h!=f.SHA256{return errors.New("STAGED_PAYLOAD_CHANGED")}
  if e=os.Link(stagedFile(stage,i),destination(root,f.Name));e!=nil{return errors.New("CREATE_ONLY_LINK_FAILED")}
  if after!=nil{if e=after(f.Name);e!=nil{return e}}
 }
 if s:=InspectDeployment(exe,a);s.State!="files-installed"{return errors.New("INSTALL_VERIFICATION_FAILED")}
 return nil
}
func InstallVerified(exe string,a *AdapterPackage)error{
 if e:=certifiedAdapter(a);e!=nil{return e}
 return errors.New("PREPARATION_ENGINE_REQUIRED")
}
func CheckInstallReady(exe string,a *AdapterPackage)error{
 if e:=certifiedAdapter(a);e!=nil{return e}
 if !matchesPin(Inspect(exe),a.pin){return errors.New("GAME_PROFILE_MISMATCH")}
 if e:=gameClosed(exe);e!=nil{return e}
 root:=filepath.Dir(exe);if !isDirectory(root){return errors.New("GAME_ROOT_UNSAFE")}
 return freshRoot(root)
}
func DeploymentExists(exe string)(bool,error){
 root:=filepath.Dir(exe);if !isDirectory(root){return false,errors.New("GAME_ROOT_UNSAFE")}
 entries,e:=os.ReadDir(root);if e!=nil{return false,errors.New("GAME_ROOT_UNREADABLE")}
 for _,entry:=range entries{if strings.EqualFold(entry.Name(),deploymentDir){
  if entry.Name()!=deploymentDir||!isDirectory(stagePath(root)){return false,errors.New("STAGE_UNSAFE")}
  return true,nil
 }}
 return false,nil
}
func CheckRestoreReady(exe string,a *AdapterPackage)error{
 if e:=certifiedAdapter(a);e!=nil{return e}
 if e:=gameClosed(exe);e!=nil{return e}
 if s:=InspectDeployment(exe,a);s.State!="files-installed"&&s.State!="interrupted"{return errors.New(s.Code)}
 return nil
}

// Keep sidecar, receipt, stage and any new runtime/user data. No RemoveAll,
// backup overwrites, process termination, or guessed ownership.
func restoreWithGuard(exe string,a *AdapterPackage,guard closeGuard)error{
 if a==nil||guard==nil{return errors.New("ADAPTER_NOT_AVAILABLE")}
 if e:=guard(exe);e!=nil{return e}
 root:=filepath.Dir(exe);stage:=stagePath(root)
 if !isDirectory(stage){return errors.New("STAGE_MISSING_OR_UNSAFE")}
 lock,e:=lockDeployment(stage);if e!=nil{return e};defer lock()
 present,e:=verifyDeployment(exe,a);if e!=nil{return e}
 dirs:=map[string]bool{}
 for i:=len(a.files)-1;i>=0;i--{
  f:=a.files[i]
  if present[i]{
   if e=guard(exe);e!=nil{return e}
   // Recheck the same owned link directly before unlinking.
   h,src,e:=digestFile(stagedFile(stage,i),maxAdapterFile);if e!=nil||h!=f.SHA256{return errors.New("STAGED_PAYLOAD_CHANGED")}
   h,dst,e:=digestFile(destination(root,f.Name),maxAdapterFile);if e!=nil||h!=f.SHA256||!os.SameFile(src,dst){return errors.New("DESTINATION_NOT_OWNED_OR_CHANGED")}
   if e=os.Remove(destination(root,f.Name));e!=nil{return errors.New("REMOVE_OWNED_LINK_FAILED")}
  }
  for dir:=filepath.Dir(destination(root,f.Name));dir!=root;dir=filepath.Dir(dir){dirs[dir]=true}
 }
 ordered:=make([]string,0,len(dirs));for d:=range dirs{ordered=append(ordered,d)}
 sort.Slice(ordered,func(i,j int)bool{return len(ordered[i])>len(ordered[j])})
 for _,d:=range ordered{if isDirectory(d){_ = os.Remove(d)}} // only empty directories
 if s:=InspectDeployment(exe,a);s.State!="restored-or-staged"{return errors.New("RESTORE_VERIFICATION_FAILED")}
 return nil
}
func RestoreVerified(exe string,a *AdapterPackage)error{
 if e:=certifiedAdapter(a);e!=nil{return e}
 return restoreWithGuard(exe,a,gameClosed)
}
func SafeDeploymentError(e error)string{return deploymentCode(e)}
