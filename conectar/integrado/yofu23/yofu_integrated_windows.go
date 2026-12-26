//go:build windows

package main

import (
 _ "embed"
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "errors"
 "io"
 "os"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "unsafe"
)

//go:embed yofu20.bin
var yofuLauncherBytes []byte
const yofuEntry = "JavaScript IA.exe"
const yofuReceipt = ".ia-yofu-install-v1"
const yofuRevision = "yofu-v1"
const yofuHeaderSHA = "afd015fbc59836442a71f355f9e87f177a20c3c1ad36bea649000322f7bd57af"
const yofuExeSHA = "aca85121d94e385b2d6dac8ca11dc8c811dc7757d69185957da62200a5a9df5a"
const yofuBundleEN = "f5cd05b9d7d3d53daf427bcff3d9d7aafaa8140a34ebbd3bbb79c18da3ea4d21"
const yofuBundleJA = "2c3ccb2e27e260882b4c0869a9d7e4068a53abe4dd4d264b110644c3aa002520"
func yofuCandidate(game string) bool {
 if game=="" {return false}
 root:=filepath.Dir(game);res:=filepath.Join(root,"resources");p:=filepath.Join(res,"app.asar")
 if !godotDir(root)||!godotDir(res)||!godotFile(p){return false}
 st,e:=os.Lstat(p);if e!=nil||st.Size()!=1713722301{return false}
 f,e:=os.Open(p);if e!=nil{return false};defer f.Close()
 h:=sha256.New();if _,e=io.CopyN(h,f,1170400);e!=nil{return false}
 return hex.EncodeToString(h.Sum(nil))==yofuHeaderSHA
}
func yofuProfile(game string)(string,error){
 if !yofuCandidate(game)||!godotFile(game){return "",errors.New("IA_YOFU_PROFILE_ASAR")}
 st,e:=os.Lstat(game);if e!=nil||st.Size()!=246342656||chimeFileHash(game)!=yofuExeSHA{return "",errors.New("IA_YOFU_PROFILE_EXE")}
 root:=filepath.Dir(game);patch:=filepath.Join(root,"resources","patch")
 if _,e=os.Lstat(patch);os.IsNotExist(e){return "ja",nil}else if e!=nil||!godotDir(patch){return "",errors.New("IA_YOFU_PATCH_DIR")}
 assets:=filepath.Join(patch,"assets")
 if _,e=os.Lstat(assets);os.IsNotExist(e){return "ja",nil}else if e!=nil||!godotDir(assets){return "",errors.New("IA_YOFU_ASSETS_DIR")}
 js:=filepath.Join(assets,"index-CRb7ILt1.js")
 if _,e=os.Lstat(js);os.IsNotExist(e){return "ja",nil}else if e!=nil||!godotFile(js){return "",errors.New("IA_YOFU_BUNDLE_PATH")}
 switch chimeFileHash(js){case yofuBundleEN:return "en",nil;case yofuBundleJA:return "ja",nil}
 return "",errors.New("IA_YOFU_BUNDLE_UNVERIFIED")
}
func yofuClosed(game string)error{
 h,_,e:=probeKernel32.NewProc("CreateToolhelp32Snapshot").Call(2,0)
 if h==^uintptr(0){return e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 var p probeProcessEntry;p.Size=uint32(unsafe.Sizeof(p))
 ok,_,e:=probeKernel32.NewProc("Process32FirstW").Call(h,uintptr(unsafe.Pointer(&p)));if ok==0{return e}
 for{
  if strings.EqualFold(syscall.UTF16ToString(p.Exe[:]),filepath.Base(game)){return errors.New("IA_YOFU_CLOSE_GAME")}
  p.Size=uint32(unsafe.Sizeof(p));ok,_,e=probeKernel32.NewProc("Process32NextW").Call(h,uintptr(unsafe.Pointer(&p)))
  if ok==0{if e==syscall.Errno(18){return nil};return e}
 }
}
func yofuServerInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 name,_:=syscall.UTF16PtrFromString("Local\\IAYofu-"+chimeSHA([]byte(strings.ToLower(root))))
 lock,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(name)));if lock==0{return "",e};defer probeKernel32.NewProc("CloseHandle").Call(lock)
 if e==syscall.Errno(183){return "",errors.New("IA_YOFU_SESSION_ACTIVE")};defer probeKernel32.NewProc("ReleaseMutex").Call(lock)
 if e=yofuClosed(game);e!=nil{return "",e}
 if _,e=yofuProfile(game);e!=nil{return "",e}
 if len(yofuLauncherBytes)<1024||string(yofuLauncherBytes[:2])!="MZ"{return "",errors.New("IA_YOFU_BUILD")}
 out:=filepath.Join(root,yofuEntry);receipt:=filepath.Join(root,yofuReceipt)
 pin:=chimeSHA(yofuLauncherBytes);pins,e:=chimePayloadPins();if e!=nil{return "",e}
 record,e:=json.Marshal(map[string]any{"schema":yofuReceipt[1:],"revision":yofuRevision,"profile":"YOFU","engine":"JavaScript","game":filepath.Base(game),"game_sha256":yofuExeSHA,"launcher_sha256":pin,"opus":pins});if e!=nil{return "",e}
 installed:=false
 if st,x:=os.Lstat(out);x==nil{
  if !st.Mode().IsRegular()||!godotFile(out)||chimeFileHash(out)!=pin{return "",errors.New("IA_YOFU_FOREIGN_LAUNCHER")}
  installed=true
 }else if !os.IsNotExist(x){return "",x}
 if st,x:=os.Lstat(receipt);x==nil{
  if !installed||!st.Mode().IsRegular()||!godotFile(receipt)||st.Size()>16384||chimeFileHash(receipt)!=chimeSHA(record){return "",errors.New("IA_YOFU_FOREIGN_RECEIPT")}
 }else if !os.IsNotExist(x)||installed{return "",errors.New("IA_YOFU_INCOMPLETE_INSTALL")}
 ia:=filepath.Join(root,"IA Traductora");local:=filepath.Join(ia,".local");side:=filepath.Join(local,"YOFU")
 for _,d:=range []string{ia,local,side}{if e=os.Mkdir(d,0700);e!=nil&&!os.IsExist(e){return "",e};if !godotDir(d){return "",errors.New("IA_YOFU_SIDE_PATH")}}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if installed{return out,nil}
 if e=yofuClosed(game);e!=nil{return "",e}
 if e=cnEscribe(out,yofuLauncherBytes);e!=nil{return "",e}
 if chimeFileHash(out)!=pin{return "",errors.New("IA_YOFU_LAUNCHER_VERIFY")}
 if e=cnEscribe(receipt,record);e!=nil{if chimeFileHash(out)==pin{_ = os.Remove(out)};return "",e}
 if chimeFileHash(receipt)!=chimeSHA(record){return "",errors.New("IA_YOFU_RECEIPT_VERIFY")}
 return out,nil
}
func yofuServerReport(game string)string{
 root:=filepath.Dir(game)
 s:="\r\n[IA_YOFU] JavaScript · perfil YOFU V1 · Electron / React · ASAR inalterado · OPUS local · 15 s · F10 morado."
 if chimeFileHash(filepath.Join(root,yofuEntry))==chimeSHA(yofuLauncherBytes){s+="\r\n[IA_YOFU_ENTRADA_LISTA] "+yofuEntry}
 p:=filepath.Join(root,"IA Traductora",".local","YOFU","diagnostico.json")
 if st,e:=os.Lstat(p);e==nil&&godotFile(p)&&st.Size()<65536{
  var d map[string]any
  if b,e:=os.ReadFile(p);e==nil&&json.Unmarshal(b,&d)==nil&&d["schema"]=="ia-yofu-live-v1"&&d["revision"]==yofuRevision{s+="\r\n[IA_YOFU_SESION] "+string(b)}
 }
 return s
}
func yofuServerStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 question:="Perfil YOFU: instala JavaScript IA.exe. Traducción local OPUS con inicio automático en 15 segundos, texto original hasta disponer de traducción y F10 dentro del juego. No cambia ASAR, ejecutable original, partidas ni parche inglés. Cierra el juego. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · JavaScript / YOFU"))),0x24|0x100)
 if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando YOFU y OPUS local…")
 go func(){
  result,out:="IA_YOFU_INSTALL_FAILED",""
  defer func(){if recover()!=nil{result="IA_YOFU_INSTALL_FAILED";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=yofuServerInstall(game)
  if e==nil{result="IA_YOFU_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
