//go:build windows

package main

import (
 _ "embed"
 "bytes"
 "debug/pe"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "unsafe"
)

//go:embed anim27.bin
var animLauncherBytes []byte
const animEntry="Anim IA.exe"
const animReceipt=".ia-anim-install-v1"
const animRevision="anim-v0.2"
const animV01SHA="feb4a4c81dccd0e68f8e34eb12e1b9d248c3fa2c6349c3807d3686597d67016c"
type animInfo struct{Resource string; Bytes int64; Graphics bool}
func animProbe(game string)(animInfo,error){
 var r animInfo
 game,e:=filepath.Abs(game);if e!=nil{return r,e};root:=filepath.Dir(game)
 if !kiriSafeDir(root)||!chimeRegular(game)||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return r,errors.New("IA_ANIM_EXE")}
 f,e:=pe.Open(game);if e!=nil{return r,errors.New("IA_ANIM_PE")};machine:=f.Machine;f.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_I386{return r,errors.New("IA_ANIM_ABI_X86")}
 stem:=strings.TrimSuffix(filepath.Base(game),filepath.Ext(game))
 for _,suffix:=range []string{"_sce.dat","_define.dat","_system.dat"}{
  p:=filepath.Join(root,stem+suffix)
  if !chimeRegular(p){return r,errors.New("IA_ANIM_RECURSO_FALTA")}
  s,e:=os.Stat(p);if e!=nil||s.Size()<28||s.Size()>32<<20{return r,errors.New("IA_ANIM_RECURSO_TAMANO")}
  h,e:=os.Open(p);if e!=nil{return r,e};b:=make([]byte,4);_,e=io.ReadFull(h,b);h.Close()
  if e!=nil||!bytes.Equal(b,[]byte{0,0,0,1}){return r,errors.New("IA_ANIM_FORMATO_NO_VERIFICADO")}
  if suffix=="_sce.dat"{r.Resource=stem+suffix;r.Bytes=s.Size()}
 }
 if !chimeRegular(filepath.Join(root,"emotedriver.dll")){return r,errors.New("IA_ANIM_E_MOTE_FALTA")}
 r.Graphics=kiriSafeDir(filepath.Join(root,"cg"))
 return r,nil
}
func animSummary(r animInfo)string{return fmt.Sprintf("ANIM V0.2 · x86 · escenario cifrado %.1f KiB · tabla nativa validada al preparar · UI grafica=%v · OPUS local",float64(r.Bytes)/1024,r.Graphics)}
func animSide(root string,create bool)(string,error){
 for _,n:=range []string{"IA Traductora",".local","ANIM"}{
  root=filepath.Join(root,n);if create{if e:=os.Mkdir(root,0700);e!=nil&&!os.IsExist(e){return "",e}}
  if !kiriSafeDir(root){return "",errors.New("IA_ANIM_SIDE")}
 };return root,nil
}
func animInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 name,_:=syscall.UTF16PtrFromString("Local\\IAAnim-"+chimeSHA([]byte(strings.ToLower(root))))
 h,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(name)));if h==0{return "",e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 if e==syscall.Errno(183){return "",errors.New("IA_ANIM_SESION_ACTIVA")};defer probeKernel32.NewProc("ReleaseMutex").Call(h)
 info,e:=animProbe(game);if e!=nil{return "",e};if e=kiriClosed(game);e!=nil{return "",errors.New("IA_ANIM_JUEGO_ABIERTO")}
 if len(animLauncherBytes)<1024||string(animLauncherBytes[:2])!="MZ"{return "",errors.New("IA_ANIM_BUILD")}
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 prepName,_:=syscall.UTF16PtrFromString("Local\\IAAnimPrepare-"+chimeSHA([]byte(strings.ToLower(root))))
 ph,_,pe:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(prepName)));if ph==0{return "",pe}
 if pe==syscall.Errno(183){probeKernel32.NewProc("CloseHandle").Call(ph);return "",errors.New("IA_ANIM_CIERRA_PREPARACION_V01_Y_REINTENTA")}
 defer func(){if ph!=0{probeKernel32.NewProc("ReleaseMutex").Call(ph);probeKernel32.NewProc("CloseHandle").Call(ph)}}()
 side,e:=animSide(root,true);if e!=nil{return "",e};msg:=filepath.Join(root,info.Resource)
 if _,x:=os.Lstat(filepath.Join(side,"active-resources-v1.json"));!os.IsNotExist(x){return "",errors.New("IA_ANIM_RESTAURAR_PRIMERO")}
 original,e:=os.ReadFile(msg);if e!=nil||len(original)>32<<20{return "",errors.New("IA_ANIM_READ")}
 pin:=chimeSHA(original);gamePin:=chimeFileHash(game);if gamePin==""{return "",errors.New("IA_ANIM_GAME_HASH")}
 rec:=map[string]any{"schema":"ia-anim-install-v1","motor":27,"revision":animRevision,"game":filepath.Base(game),"scenario":info.Resource,"launcher_sha256":chimeSHA(animLauncherBytes),"game_sha256":gamePin,"original_sha256":pin,"opus":pins}
 expected,e:=json.Marshal(rec);if e!=nil{return "",e}
 pp:=filepath.Join(root,animEntry);rp:=filepath.Join(root,animReceipt);installed,upgrade:=false,false
 if _,x:=os.Lstat(pp);x==nil{
  if !chimeRegular(pp){return "",errors.New("IA_ANIM_ENTRADA_AJENA")}
  got:=chimeFileHash(pp);if got==rec["launcher_sha256"]{installed=true}else if got==animV01SHA{upgrade=true}else{return "",errors.New("IA_ANIM_ENTRADA_AJENA")}
 }else if !os.IsNotExist(x){return "",x}
 previous:=map[string]any{};for k,v:=range rec{previous[k]=v};previous["revision"]="anim-v0.1";previous["launcher_sha256"]=animV01SHA
 previousBytes,e:=json.Marshal(previous);if e!=nil{return "",e}
 if _,x:=os.Lstat(rp);x==nil{
  if !chimeRegular(rp){return "",errors.New("IA_ANIM_RECIBO_AJENO")}
  got:=chimeFileHash(rp);if (installed&&got!=chimeSHA(expected))||(upgrade&&got!=chimeSHA(previousBytes))||(!installed&&!upgrade){return "",errors.New("IA_ANIM_RECIBO_AJENO_O_RECURSO_CAMBIADO")}
 }else if !os.IsNotExist(x)||installed||upgrade{return "",errors.New("IA_ANIM_RECIBO_INCOMPLETO")}
 backup:=filepath.Join(side,"original-"+pin+".bin")
 if _,x:=os.Lstat(backup);x==nil{
  if !chimeRegular(backup)||chimeFileHash(backup)!=pin{return "",errors.New("IA_ANIM_RESPALDO_AJENO")}
 }else if !os.IsNotExist(x)||installed||upgrade{return "",errors.New("IA_ANIM_RESPALDO_INCOMPLETO")}else{if e=cnEscribe(backup,original);e!=nil{return "",e}}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed{
  if e=kiriClosed(game);e!=nil||chimeFileHash(msg)!=pin{return "",errors.New("IA_ANIM_JUEGO_ABIERTO_O_CAMBIO")}
  if upgrade{
   old,e:=os.ReadFile(pp);if e!=nil||chimeSHA(old)!=animV01SHA{return "",errors.New("IA_ANIM_ENTRADA_AJENA")}
   oldEntry:=filepath.Join(side,"launcher-v01-"+animV01SHA+".bin")
   if _,x:=os.Lstat(oldEntry);x==nil{if !chimeRegular(oldEntry)||chimeFileHash(oldEntry)!=animV01SHA{return "",errors.New("IA_ANIM_RESPALDO_AJENO")}}else if os.IsNotExist(x){if e=cnEscribe(oldEntry,old);e!=nil{return "",e}}else{return "",x}
   if e=chimeAtomic(pp,animLauncherBytes);e!=nil{return "",errors.New("IA_ANIM_CIERRA_PREPARACION_V01_Y_REINTENTA")}
   if e=chimeAtomic(rp,expected);e!=nil{_ = chimeAtomic(pp,old);return "",e}
  }else{
   if e=cnEscribe(pp,animLauncherBytes);e!=nil{return "",e}
   if e=cnEscribe(rp,expected);e!=nil{if chimeFileHash(pp)==rec["launcher_sha256"]{os.Remove(pp)};return "",e}
  }
 }
 return pp,nil
}
func animReport(game string)string{
 r,e:=animProbe(game);if e!=nil{return "\r\n[IA_ANIM] "+iaSafeInstallCode(e.Error())}
 s:="\r\n[IA_ANIM] "+animSummary(r)
 side,e:=animSide(filepath.Dir(game),false);if e!=nil{return s}
 for _,name:=range []string{"diagnostico-prep.json","diagnostico.json"}{
  b,e:=godotRead(filepath.Join(side,name),2<<20);if e==nil{var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==animRevision{s+="\r\n[IA_ANIM] "+string(b)}}
 };return s
}
func animStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Cierra el juego. Se instalara Anim IA.exe y OPUS local. La primera apertura prepara el inicio durante 15 segundos como maximo; las siguientes abren con la memoria. Solo traduce recursos nativos verificados. El trabajo de OPUS se cierra con el juego. F10 indica cobertura. Shift abre el original. No hay cuadros de dialogo externos. Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · ANIM"))),0x24|0x100);if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando ANIM y OPUS local...")
 go func(){
  result,out:="IA_ANIM_INSTALACION_FALLO",""
  defer func(){if recover()!=nil{result="IA_ANIM_INSTALACION_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=animInstall(game);if e==nil{result="IA_ANIM_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
