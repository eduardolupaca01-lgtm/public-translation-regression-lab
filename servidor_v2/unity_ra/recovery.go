package unityra

import (
 "bytes"
 "crypto/sha256"
 "encoding/hex"
 "errors"
 "io"
 "io/fs"
 "os"
 "path/filepath"
 "strings"
)

// A published file is either absent or complete. A crash during the write
// may leave a uniquely named temporary file, but never a partial destination.
func publishVerified(dest string,source io.Reader,size int64,want string)error{
 if size<=0||!validDigest(want)||!isDirectory(filepath.Dir(dest)){return errors.New("PUBLICATION_INVALID")}
 if _,e:=os.Lstat(dest);!os.IsNotExist(e){return errors.New("PUBLICATION_EXISTS")}
 f,e:=os.CreateTemp(filepath.Dir(dest),".ra-staging-*.tmp");if e!=nil{return errors.New("PUBLICATION_TEMP_FAILED")}
 temp:=f.Name();defer os.Remove(temp)
 h:=sha256.New()
 n,e:=io.Copy(io.MultiWriter(f,h),io.LimitReader(source,size+1))
 if e==nil{e=f.Sync()};ce:=f.Close()
 if e!=nil||ce!=nil||n!=size||hex.EncodeToString(h.Sum(nil))!=want{return errors.New("PUBLICATION_SHA_FAILED")}
 if e=os.Link(temp,dest);e!=nil{return errors.New("PUBLICATION_LINK_FAILED")}
 return nil
}
func publishBytes(dest string,b []byte)error{return publishVerified(dest,bytes.NewReader(b),int64(len(b)),sha(b))}
func verifiedExisting(dest,want string,size,cap int64)(bool,error){
 if _,e:=os.Lstat(dest);os.IsNotExist(e){return false,nil}else if e!=nil{return false,e}
 got,st,e:=digestFile(dest,cap);if e!=nil||st.Size()!=size||got!=want{return false,errors.New("EXISTING_FILE_CHANGED")}
 return true,nil
}
func publishOrVerify(dest string,b []byte,cap int64)error{
 ok,e:=verifiedExisting(dest,sha(b),int64(len(b)),cap);if e!=nil{return e};if ok{return nil}
 return publishBytes(dest,b)
}
func ensureDirectory(dir string)error{
 if !isDirectory(filepath.Dir(dir)){return errors.New("DIRECTORY_PARENT_UNSAFE")}
 if e:=os.Mkdir(dir,0700);e!=nil&&!os.IsExist(e){return e}
 if !isDirectory(dir){return errors.New("DIRECTORY_UNSAFE")}
 return nil
}

// Recovery recognizes only the exact receipt and package. Missing staging
// bytes are recoverable if, and only if, the corresponding destination is
// absent. Existing destinations require a verified physical hardlink.
func recoveryFiles(exe string,a *AdapterPackage)([]bool,int,error){
 if _,e:=validateReceipt(exe,a);e!=nil{return nil,0,e}
 root:=filepath.Dir(exe);stage:=stagePath(root);present:=make([]bool,len(a.files));missing:=0
 for i,f:=range a.files{
  exists,e:=targetPresence(root,f.Name);if e!=nil{return nil,0,e}
  src:=stagedFile(stage,i)
  ok,e:=verifiedExisting(src,f.SHA256,f.Size,maxAdapterFile)
  if e!=nil{return nil,0,errors.New("STAGED_PAYLOAD_CHANGED")}
  if !ok{
   if exists{return nil,0,errors.New("DESTINATION_OWNERSHIP_UNKNOWN")}
   missing++;continue
  }
  if !exists{continue}
  st,e:=safeStat(src);if e!=nil{return nil,0,e}
  h,dst,e:=digestFile(destination(root,f.Name),maxAdapterFile)
  if e!=nil||h!=f.SHA256||!os.SameFile(st,dst){return nil,0,errors.New("DESTINATION_NOT_OWNED_OR_CHANGED")}
  present[i]=true
 }
 return present,missing,nil
}
func allowedRuntimeLog(rel string)bool{return rel=="BepInEx/LogOutput.txt"||rel=="BepInEx/LogOutput.log"}

// The original fresh-root guard rejects existing loader roots. On an
// exact-receipt retry, accept only known payload paths and ordinary logs.
// Preserve unfamiliar files but do not activate a loader around them.
func checkResumeRoot(root string,a *AdapterPackage)error{
 expected:=map[string]bool{};dirs:=map[string]bool{}
 for _,f:=range a.files{
  expected[f.Name]=true
  for dir:=relParent(f.Name);dir!=".";dir=relParent(dir){dirs[dir]=true}
 }
 entries,e:=os.ReadDir(root);if e!=nil{return errors.New("GAME_ROOT_UNREADABLE")}
 for _,item:=range entries{
  name:=item.Name()
  if permittedRoot(name){continue}
  if expected[name]{continue} // identity already verified by recoveryFiles
  if !dirs[name]{return errors.New("FOREIGN_LOADER_CONFLICT")}
  if !isDirectory(filepath.Join(root,name)){return errors.New("FOREIGN_LOADER_CONFLICT")}
  n:=0
  e=filepath.WalkDir(filepath.Join(root,name),func(file string,d fs.DirEntry,err error)error{
   if err!=nil{return errors.New("LOADER_TREE_UNREADABLE")}
   n++;if n>20000{return errors.New("LOADER_TREE_LIMIT")}
   rel,e:=filepath.Rel(root,file);if e!=nil{return e};rel=filepath.ToSlash(rel)
   st,e:=safeStat(file);if e!=nil{return errors.New("LOADER_TREE_UNSAFE")}
   if st.IsDir(){if dirs[rel]{return nil};return errors.New("FOREIGN_LOADER_DIRECTORY")}
   if !st.Mode().IsRegular()||(!expected[rel]&&!allowedRuntimeLog(rel)){return errors.New("FOREIGN_LOADER_FILE")}
   return nil
  })
  if e!=nil{return e}
 }
 return nil
}
func checkInstallRoot(exe string,a *AdapterPackage)error{
 root:=filepath.Dir(exe);if !isDirectory(root){return errors.New("GAME_ROOT_UNSAFE")}
 staged,e:=DeploymentExists(exe);if e!=nil{return e}
 if !staged{return freshRoot(root)}
 present,_,e:=recoveryFiles(exe,a);if e!=nil{return e}
 if e=checkResumeRoot(root,a);e!=nil{return e}
 if present[len(present)-1]{for _,v:=range present{if !v{return errors.New("ACTIVE_LOADER_INCOMPLETE_RESTORE_FIRST")}}}
 return nil
}

// Reject extra executable/model files before publishing the translation
// receipt. Ignore only harmless unpublished temp records in known dirs;
// they cannot be picked up by the verified worker or its model loader.
func verifyEngineTree(root string,expected map[string]string)error{
 allowedDirs:=map[string]bool{".":true}
 for name:=range expected{for dir:=relParent(name);dir!=".";dir=relParent(dir){allowedDirs[dir]=true}}
 count:=0
 return filepath.WalkDir(root,func(file string,d fs.DirEntry,e error)error{
  if e!=nil{return errors.New("PREPARATION_ENGINE_TREE_UNREADABLE")}
  count++;if count>4096{return errors.New("PREPARATION_ENGINE_TREE_LIMIT")}
  rel,e:=filepath.Rel(root,file);if e!=nil{return e};rel=filepath.ToSlash(rel)
  st,e:=safeStat(file);if e!=nil{return errors.New("PREPARATION_ENGINE_TREE_UNSAFE")}
  if st.IsDir(){if !allowedDirs[rel]{return errors.New("PREPARATION_ENGINE_EXTRA_DIRECTORY")};return nil}
  if !st.Mode().IsRegular(){return errors.New("PREPARATION_ENGINE_TREE_UNSAFE")}
  if _,ok:=expected[rel];ok{return nil}
  if allowedDirs[relParent(rel)]&&strings.HasPrefix(filepath.Base(rel),".ra-staging-")&&strings.HasSuffix(rel,".tmp"){return nil}
  return errors.New("PREPARATION_ENGINE_EXTRA_FILE")
 })
}
