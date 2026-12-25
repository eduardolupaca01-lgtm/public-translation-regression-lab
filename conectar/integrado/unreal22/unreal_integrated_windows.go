//go:build windows
package main

import (
 _ "embed"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "unsafe"
)

//go:embed unreal22.bin
var unrealLauncherBytes []byte
const unrealEntry="Unreal IA.exe"
const unrealReceipt=".ia-unreal-install-v2"
const unrealRevision="unreal-v0.4"
var unrealProfileHashes=map[string]string{
 "GoblinSlayerNF.exe":"d5eeba21c8695fee2372766d769fe9dc9b353d5d79645722ff549641660b45cd",
 "pakchunk0-Windows.pak":"1889f77eb9d35aec4140c4d26da1bdedfc7c84a91e6d479f01dc118980f25f9d",
 "pakchunk1-Windows.pak":"63380b76518b14d5bf3fb8cc5caf70a360280a0897b948efda47d97620880a74",
 "pakchunk1-Windows.utoc":"48748fdec27371bbebf790ae90b6c7ae7af7b81191d712cb3def8565dba8c1fe",
 "global.utoc":"5a9eab75a25e446a1c59101a97801ff38fe7a40f8d30ea34a36d84cf9455bdd2",
}
func unrealProfile(exe string)(string,error){
 exe,e:=filepath.Abs(exe);if e!=nil{return "",e}
 win:=filepath.Dir(exe);bins:=filepath.Dir(win);dice:=filepath.Dir(bins);root:=filepath.Dir(dice)
 if !strings.EqualFold(filepath.Base(exe),"GoblinSlayerNF.exe")||!strings.EqualFold(filepath.Base(win),"Win64")||!strings.EqualFold(filepath.Base(bins),"Binaries")||!strings.EqualFold(filepath.Base(dice),"Dice"){return "",errors.New("IA_UNREAL_PROFILE_PATH")}
 paks:=filepath.Join(dice,"Content","Paks")
 for _,d:=range []string{root,dice,bins,win,filepath.Join(dice,"Content"),paks}{if !godotDir(d){return "",errors.New("IA_UNREAL_PROFILE_DIR")}}
 for n,h:=range unrealProfileHashes{p:=filepath.Join(paks,n);if n=="GoblinSlayerNF.exe"{p=exe};if chimeFileHash(p)!=h{return "",fmt.Errorf("IA_UNREAL_PROFILE_HASH_%s",n)}}
 for _,n:=range []string{"global.ucas","pakchunk1-Windows.ucas"}{p:=filepath.Join(paks,n);if st,e:=os.Lstat(p);e!=nil||!st.Mode().IsRegular()||st.Size()==0{return "",errors.New("IA_UNREAL_IOSTORE_MISSING")}}
 return root,nil
}
func unrealClosed()error{
 h,_,e:=probeKernel32.NewProc("CreateToolhelp32Snapshot").Call(2,0)
 if h==^uintptr(0){return e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 var p probeProcessEntry;p.Size=uint32(unsafe.Sizeof(p))
 ok,_,e:=probeKernel32.NewProc("Process32FirstW").Call(h,uintptr(unsafe.Pointer(&p)));if ok==0{return e}
 for{
  if strings.EqualFold(syscall.UTF16ToString(p.Exe[:]),"GoblinSlayerNF.exe"){return errors.New("IA_UNREAL_GAME_RUNNING")}
  p.Size=uint32(unsafe.Sizeof(p));ok,_,e=probeKernel32.NewProc("Process32NextW").Call(h,uintptr(unsafe.Pointer(&p)))
  if ok==0{if e==syscall.Errno(18){return nil};return e}
 }
}
func unrealLock(exe string)(func(),error){
 p,_:=syscall.UTF16PtrFromString("Local\\IAUnreal-"+chimeSHA([]byte(strings.ToLower(exe))))
 h,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(p)))
 if h==0{return nil,e};if e==syscall.Errno(183){probeKernel32.NewProc("CloseHandle").Call(h);return nil,errors.New("IA_UNREAL_SESSION_ACTIVE")}
 return func(){probeKernel32.NewProc("ReleaseMutex").Call(h);probeKernel32.NewProc("CloseHandle").Call(h)},nil
}
func unrealServerInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e}
 release,e:=unrealLock(game);if e!=nil{return "",e};defer release()
 if e=unrealClosed();e!=nil{return "",e}
 root,e:=unrealProfile(game);if e!=nil{return "",e}
 p:=filepath.Join(filepath.Dir(game),unrealEntry);receipt:=filepath.Join(root,unrealReceipt)
 if len(unrealLauncherBytes)<1024||string(unrealLauncherBytes[:2])!="MZ"{return "",errors.New("IA_UNREAL_LAUNCHER_BUILD")}
 pin:=chimeSHA(unrealLauncherBytes);pins,e:=chimePayloadPins();if e!=nil{return "",e}
 makeRecord:=func(rev,launcher string)([]byte,error){return json.Marshal(map[string]any{"schema":"ia-unreal-install-v2","motor":22,"revision":rev,"launcher_sha256":launcher,"opus":pins})}
 record,e:=makeRecord(unrealRevision,pin);if e!=nil{return "",e}
 prior:="";priorRev:="";var oldRecord []byte
 if st,x:=os.Lstat(p);x==nil{
  if !st.Mode().IsRegular(){return "",errors.New("IA_UNREAL_FOREIGN_LAUNCHER")}
  prior=chimeFileHash(p)
  if prior==pin{oldRecord=record}else{
   if len(unrealV01LauncherSHA)==64&&prior==unrealV01LauncherSHA{priorRev="unreal-v0.1"}else if len(unrealV02LauncherSHA)==64&&prior==unrealV02LauncherSHA{priorRev="unreal-v0.2"}else if len(unrealV03LauncherSHA)==64&&prior==unrealV03LauncherSHA{priorRev="unreal-v0.3"}else{return "",errors.New("IA_UNREAL_FOREIGN_LAUNCHER")}
   oldRecord,e=makeRecord(priorRev,prior);if e!=nil{return "",e}
  }
 }else if !os.IsNotExist(x){return "",x}
 rp:=false
 if st,x:=os.Lstat(receipt);x==nil{
  if prior==""||!st.Mode().IsRegular()||st.Size()>8192||chimeFileHash(receipt)!=chimeSHA(oldRecord){return "",errors.New("IA_UNREAL_FOREIGN_RECEIPT")};rp=true
 }else if !os.IsNotExist(x){return "",x}
 if rp!=(prior!=""){return "",errors.New("IA_UNREAL_INSTALL_INCOMPLETE")}
 ia:=filepath.Join(root,"IA Traductora");local:=filepath.Join(ia,".local");side:=filepath.Join(local,"UNREAL")
 for _,d:=range []string{ia,local,side}{if e=os.Mkdir(d,0700);e!=nil&&!os.IsExist(e){return "",e};if !godotDir(d){return "",errors.New("IA_UNREAL_SIDE_PATH")}}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if prior==pin{return p,nil}
 if e=unrealClosed();e!=nil{return "",e}
 if prior!=""{
  // Exact previous distributable and receipt only; preserve all OPUS journals.
  backup:=filepath.Join(side,strings.ReplaceAll(priorRev,".","")+"-"+prior[:16]+".bak")
  if _,x:=os.Lstat(backup);os.IsNotExist(x){if e=os.Link(p,backup);e!=nil{return "",e}}else if x!=nil||chimeFileHash(backup)!=prior{return "",errors.New("IA_UNREAL_FOREIGN_BACKUP")}
  if chimeFileHash(p)!=prior||chimeFileHash(receipt)!=chimeSHA(oldRecord){return "",errors.New("IA_UNREAL_INSTALL_CHANGED")}
  if e=chimeAtomic(p,unrealLauncherBytes);e!=nil{return "",e}
  if e=chimeAtomic(receipt,record);e!=nil{
   if old,x:=os.ReadFile(backup);x==nil&&chimeSHA(old)==prior{_ = chimeAtomic(p,old)}
   return "",e
  }
 }else{
  if e=cnEscribe(p,unrealLauncherBytes);e!=nil{return "",e}
  if chimeFileHash(p)!=pin{return "",errors.New("IA_UNREAL_LAUNCHER_VERIFY")}
  if e=cnEscribe(receipt,record);e!=nil{if chimeFileHash(p)==pin{_ = os.Remove(p)};return "",e}
 }
 if chimeFileHash(p)!=pin||chimeFileHash(receipt)!=chimeSHA(record){return "",errors.New("IA_UNREAL_INSTALL_VERIFY")}

 return p,nil
}
func unrealServerReport(game string)string{
 root:=filepath.Dir(filepath.Dir(filepath.Dir(filepath.Dir(game))))
 s:="\r\n[IA_UNREAL] Motor 22 · "+unrealRevision+" · perfil Dice, PAK reversible, IoStore solo lectura, OPUS y F10."
 if chimeFileHash(filepath.Join(filepath.Dir(game),unrealEntry))==chimeSHA(unrealLauncherBytes){s+="\r\n[IA_UNREAL_ENTRADA_LISTA] "+unrealEntry}
 path:=filepath.Join(root,"IA Traductora",".local","UNREAL","diagnostico.json")
 if st,e:=os.Lstat(path);e==nil&&st.Mode().IsRegular()&&st.Size()<65536{
  var d map[string]any
  if b,e:=os.ReadFile(path);e==nil&&json.Unmarshal(b,&d)==nil&&d["schema"]=="ia-unreal-live-v1"&&d["motor"]==float64(22){s+="\r\n[IA_UNREAL_SESION] "+string(b)}
 }
 return s
}
func unrealServerStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 question:="Motor 22: instala Unreal IA.exe con OPUS local. Cierra el juego. V0.4 repasa la tabla ADV completa, anticipa el capítulo actual y siguiente, mantiene los dos hooks de entrada ya probados y conserva la memoria y la recuperación de fallos. El adaptador temporal UE4SS sigue en prueba. Ctrl al abrir permite solo el PAK; Mayús amplía la preparación. Los archivos originales se conservan. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · UNREAL ENGINE"))),0x24|0x100)
 if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando perfil y OPUS local...")
 go func(){
  result,out:="IA_UNREAL_INSTALACION_FALLO",""
  defer func(){if recover()!=nil{result="IA_UNREAL_INSTALACION_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=unrealServerInstall(game)
  if e==nil{result="IA_UNREAL_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
