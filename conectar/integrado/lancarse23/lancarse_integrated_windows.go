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

//go:embed lancarse23.bin
var lancarseLauncherBytes []byte
const lancarseEntry="Lancarse IA.exe"
const lancarseReceipt=".ia-lancarse-install-v2"
const lancarseRevision="lancarse-v0.4.1"
const lancarseV03SHA="9306faf94919f5b69c00248eedddfd2c5b49bad42035dbe97ea498aff57ec16a"
const lancarseV02SHA="8ac0cdc445f1e25305cf58dad205ba2a15c51ef88e00bdf3e6aaccf14012f228"
const lancarseV01SHA="acf95f746e15595a25c4a668b532a74b423aca5fe8c22f03ebe1ee2f8bc174e2"
var lancarsePins=map[string]string{
 "MT.exe":"4c68f93de8e0570a45f08c4318ca4f7cbbaa9ccb333778615562378797c0d1e5",
 "app/data.lpkg":"21c65f60c85ef6ad4be1aac4b839bb955881068d74df84f373d49beb217c3f1c",
 "app/data.lpkg.8":"9f1f9f25c5fd6745c812a4624e2dc3949f90e5eea1284112aabed6f34adc1cfd",
 "app/data.lpkg.11":"40150660e6c1522c85eb8c597f9dd93557c41db67de3d673f84f3c4054b8813c",
 "app/data.lpkg.16":"97f55c3fa76e05d11f55e1211c3bab21372dba26396ac017774850f05d91eff3",
}
var lancarseSizes=[]int64{448574,294632,758469908,817837296,45677248,1025544,96542,32781376,2020688,506147475,6805060,454256,114651144,176307444,3536,706707386,842880,75809584,2374993096,2392382527,67623683}
func lancarseProfile(game string)(string,error){
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 if !strings.EqualFold(filepath.Base(game),"MT.exe")||!godotDir(root)||!godotDir(filepath.Join(root,"app")){return "",errors.New("IA_LANCARSE_PROFILE_DIR")}
 for n,h:=range lancarsePins{p:=filepath.Join(root,filepath.FromSlash(n));if n=="MT.exe"{p=game};if chimeFileHash(p)!=h{return "",fmt.Errorf("IA_LANCARSE_PROFILE_HASH_%s",n)}}
 for i,size:=range lancarseSizes{p:=filepath.Join(root,"app",fmt.Sprintf("data.lpkg.%d",i));if st,e:=os.Lstat(p);e!=nil||!st.Mode().IsRegular()||st.Size()!=size{return "",fmt.Errorf("IA_LANCARSE_PACKAGE_%d",i)}}
 return root,nil
}
func lancarseClosed()error{
 h,_,e:=probeKernel32.NewProc("CreateToolhelp32Snapshot").Call(2,0)
 if h==^uintptr(0){return e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 var p probeProcessEntry;p.Size=uint32(unsafe.Sizeof(p))
 ok,_,e:=probeKernel32.NewProc("Process32FirstW").Call(h,uintptr(unsafe.Pointer(&p)));if ok==0{return e}
 for{
  if strings.EqualFold(syscall.UTF16ToString(p.Exe[:]),"MT.exe"){return errors.New("IA_LANCARSE_GAME_RUNNING")}
  p.Size=uint32(unsafe.Sizeof(p));ok,_,e=probeKernel32.NewProc("Process32NextW").Call(h,uintptr(unsafe.Pointer(&p)))
  if ok==0{if e==syscall.Errno(18){return nil};return e}
 }
}
func lancarseServerInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 name,_:=syscall.UTF16PtrFromString("Local\\IALancarse-"+chimeSHA([]byte(strings.ToLower(root))))
 lock,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(name)));if lock==0{return "",e};defer probeKernel32.NewProc("CloseHandle").Call(lock)
 if e==syscall.Errno(183){return "",errors.New("IA_LANCARSE_SESSION_ACTIVE")};defer probeKernel32.NewProc("ReleaseMutex").Call(lock)
 if e=lancarseClosed();e!=nil{return "",e}
 root,e=lancarseProfile(game);if e!=nil{return "",e}
 p:=filepath.Join(root,lancarseEntry);receipt:=filepath.Join(root,lancarseReceipt)
 if len(lancarseLauncherBytes)<1024||string(lancarseLauncherBytes[:2])!="MZ"{return "",errors.New("IA_LANCARSE_BUILD")}
 pin:=chimeSHA(lancarseLauncherBytes);pins,e:=chimePayloadPins();if e!=nil{return "",e}
 record,e:=json.Marshal(map[string]any{"schema":"ia-lancarse-install-v2","motor":23,"revision":lancarseRevision,"launcher_sha256":pin,"opus":pins});if e!=nil{return "",e}
 installed:=false;upgrade:=false;prior:="";priorRev:=""
 if st,x:=os.Lstat(p);x==nil{
  oldPin:=chimeFileHash(p);if !st.Mode().IsRegular()||(oldPin!=pin&&oldPin!=lancarseV01SHA&&oldPin!=lancarseV02SHA&&oldPin!=lancarseV03SHA){return "",errors.New("IA_LANCARSE_FOREIGN_LAUNCHER")}
  installed=true;upgrade=oldPin!=pin;prior=oldPin;if oldPin==lancarseV01SHA{priorRev="lancarse-v0.1"}else if oldPin==lancarseV02SHA{priorRev="lancarse-v0.2"}else if oldPin==lancarseV03SHA{priorRev="lancarse-v0.3"}
 }else if !os.IsNotExist(x){return "",x}
 expected:=record;if upgrade{expected,e=json.Marshal(map[string]any{"schema":"ia-lancarse-install-v2","motor":23,"revision":priorRev,"launcher_sha256":prior,"opus":pins});if e!=nil{return "",e}}
 if st,x:=os.Lstat(receipt);x==nil{if !installed||!st.Mode().IsRegular()||st.Size()>8192||chimeFileHash(receipt)!=chimeSHA(expected){return "",errors.New("IA_LANCARSE_FOREIGN_RECEIPT")}}else if !os.IsNotExist(x)||installed{return "",errors.New("IA_LANCARSE_INCOMPLETE_INSTALL")}
 ia:=filepath.Join(root,"IA Traductora");local:=filepath.Join(ia,".local");side:=filepath.Join(local,"LANCARSE")
 for _,d:=range []string{ia,local,side}{if e=os.Mkdir(d,0700);e!=nil&&!os.IsExist(e){return "",e};if !godotDir(d){return "",errors.New("IA_LANCARSE_SIDE_PATH")}}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if installed&&!upgrade{return p,nil}
 if e=lancarseClosed();e!=nil{return "",e}
 if upgrade{
  backup:=filepath.Join(side,"Lancarse-"+priorRev+"-"+prior[:16]+".bak")
  old,x:=os.ReadFile(p);if x!=nil||chimeSHA(old)!=prior{return "",errors.New("IA_LANCARSE_UPGRADE_HASH")}
  if st,x:=os.Lstat(backup);os.IsNotExist(x){if e=cnEscribe(backup,old);e!=nil{return "",e}}else if x!=nil||!st.Mode().IsRegular()||chimeFileHash(backup)!=prior{return "",errors.New("IA_LANCARSE_FOREIGN_BACKUP")}
  if e=chimeAtomic(p,lancarseLauncherBytes);e!=nil{return "",e}
  if e=chimeAtomic(receipt,record);e!=nil{_ = chimeAtomic(p,old);return "",e}
  if chimeFileHash(p)!=pin||chimeFileHash(receipt)!=chimeSHA(record){return "",errors.New("IA_LANCARSE_UPGRADE_VERIFY")}
  return p,nil
 }
 if e=cnEscribe(p,lancarseLauncherBytes);e!=nil{return "",e}
 if chimeFileHash(p)!=pin{return "",errors.New("IA_LANCARSE_LAUNCHER_VERIFY")}
 if e=cnEscribe(receipt,record);e!=nil{if chimeFileHash(p)==pin{_ = os.Remove(p)};return "",e}
 if chimeFileHash(receipt)!=chimeSHA(record){return "",errors.New("IA_LANCARSE_RECEIPT_VERIFY")}
 return p,nil
}
func lancarseServerReport(game string)string{
 root:=filepath.Dir(game);s:="\r\n[IA_LANCARSE] Motor 23 · Lancarse V0.4.1 · MTBL UTF-16 · preparación 15 s y sustitución durante la partida · OPUS local · F10."
 if chimeFileHash(filepath.Join(root,lancarseEntry))==chimeSHA(lancarseLauncherBytes){s+="\r\n[IA_LANCARSE_ENTRADA_LISTA] "+lancarseEntry}
 path:=filepath.Join(root,"IA Traductora",".local","LANCARSE","diagnostico.json")
 if st,e:=os.Lstat(path);e==nil&&st.Mode().IsRegular()&&st.Size()<65536{
  var d map[string]any
  if b,e:=os.ReadFile(path);e==nil&&json.Unmarshal(b,&d)==nil&&d["schema"]=="ia-lancarse-live-v1"&&d["motor"]==float64(23){s+="\r\n[IA_LANCARSE_SESION] "+string(b)}
 }
 return s
}
func lancarseServerStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 question:="Motor 23: instala Lancarse IA.exe con OPUS local. Selecciona inglés dentro del juego. Prepara durante un máximo de 15 segundos y sigue traduciendo durante la partida. No reescribe los paquetes originales. Conserva la memoria local y actualiza una instalación V0.1/V0.2/V0.3 verificada. Cierra MT.exe. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · LANCARSE"))),0x24|0x100)
 if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando perfil y OPUS local...")
 go func(){
  result,out:="IA_LANCARSE_INSTALACION_FALLO",""
  defer func(){if recover()!=nil{result="IA_LANCARSE_INSTALACION_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=lancarseServerInstall(game)
  if e==nil{result="IA_LANCARSE_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
