//go:build windows

package main

import (
 "bytes"
 _ "embed"
 "encoding/json"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "runtime"
 "unsafe"
)

//go:embed chime21.bin
var chimeLauncherBytes []byte

func chimeInstallEngine(side string,pkg *packageReader)error{
 pins,e:=chimePayloadPins();if e!=nil{return e}
 engine:=filepath.Join(side,"engine")
 for _,d:=range []string{engine,filepath.Join(engine,"models"),filepath.Join(engine,"models","opus_en_es"),filepath.Join(engine,"models","opus_ja_es")}{
  if e=os.Mkdir(d,0700);e!=nil&&!os.IsExist(e){return e}
  if !godotDir(d){return chimeErr("OPUS_ENGINE_PATH")}
 }
 for n,sha:=range pins{
  if pkg.manifest.Files[n]!=sha||pkg.files[n]==nil||!safeFile(n){return chimeErr("OPUS_PACKAGE_HASH")}
  dst:=chimePayloadPath(engine,n)
  if _,e=os.Lstat(dst);e==nil{if chimeFileHash(dst)!=sha{return chimeErr("OPUS_FOREIGN_FILE")};continue}else if !os.IsNotExist(e){return e}
  f,e:=pkg.files[n].Open();if e!=nil{return e}
  tmp,e:=os.CreateTemp(filepath.Dir(dst),".opus-*.tmp");if e!=nil{f.Close();return e}
  tn:=tmp.Name();_,e=io.Copy(tmp,f);f.Close();ce:=tmp.Close()
  if e!=nil||ce!=nil||chimeFileHash(tn)!=sha{os.Remove(tn);return chimeErr("OPUS_EXTRACT_HASH")}
  e=os.Link(tn,dst);os.Remove(tn);if e!=nil{return e}
 }
 _,e=chimeVerifyEngine(side);return e
}
func chimeServerInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 root:=filepath.Dir(game);release,e:=chimeLock(root);if e!=nil{return "",e};defer release()
 if e:=probeGameClosed();e!=nil{return "",e}
 if e:=chimeProbeCheckExe(game);e!=nil{return "",e}
 v,e:=chimeVariants(root);if e!=nil{return "",e}
 if _,e=chimeOwnedPack(root,v);e!=nil{return "",e}
 p:=filepath.Join(root,chimeEntryName)
 if len(chimeLauncherBytes)<1024||!bytes.Equal(chimeLauncherBytes[:2],[]byte("MZ")){return "",chimeErr("LAUNCHER_BUILD")}
 prior:=""
 if st,x:=os.Lstat(p);x==nil{
  if !st.Mode().IsRegular(){return "",chimeErr("FOREIGN_LAUNCHER")}
  prior=chimeFileHash(p)
  if prior!=chimeSHA(chimeLauncherBytes)&&(len(chimeOldLauncherSHA)!=64||prior!=chimeOldLauncherSHA)&&prior!=chimePreviousLauncherSHA&&prior!=chimeV06LauncherSHA&&prior!=chimeV07LauncherSHA&&prior!=chimeV08LauncherSHA&&prior!=chimeV09LauncherSHA&&prior!=chimeV11LauncherSHA{return "",chimeErr("FOREIGN_LAUNCHER")}
 }else if !os.IsNotExist(x){return "",x}
 if receipt,x:=chimeReadReceipt(root);x==nil{
  if !chimeReceiptAllowed(receipt,v,prior,chimeSHA(chimeLauncherBytes)){return "",chimeErr("RECEIPT_FOREIGN")}
 }else if !os.IsNotExist(x){return "",x}
 side,e:=chimeLocalDir(root,true);if e!=nil{return "",e}
 self,e:=os.Executable();if e!=nil{return "",e}
 pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if prior==chimeSHA(chimeLauncherBytes){if e=chimePublishReceipt(root,v,prior,prior);e!=nil{return "",e};return p,nil}
 if e=probeGameClosed();e!=nil{return "",e}
 if prior!=""{
  if chimeFileHash(p)!=prior{return "",chimeErr("LAUNCHER_CHANGED")}
  // Keep the exact verified V0.4 launcher as an independent backup.
  backup:=filepath.Join(side,"Chime-"+prior[:16]+".bak")
  if _,e=os.Lstat(backup);os.IsNotExist(e){if e=os.Link(p,backup);e!=nil{return "",e}
  }else if e!=nil||chimeFileHash(backup)!=prior{return "",chimeErr("FOREIGN_BACKUP")}
  if e=chimeAtomic(p,chimeLauncherBytes);e!=nil{return "",e}
 }else if e=cnEscribe(p,chimeLauncherBytes);e!=nil{return "",e}
 if chimeFileHash(p)!=chimeSHA(chimeLauncherBytes){return "",chimeErr("LAUNCHER_VERIFY")}
 if e=chimePublishReceipt(root,v,chimeSHA(chimeLauncherBytes),prior);e!=nil{
  if prior!=""{old,readErr:=os.ReadFile(filepath.Join(side,"Chime-"+prior[:16]+".bak"));if readErr==nil&&chimeSHA(old)==prior{_ = chimeAtomic(p,old)}}else if chimeFileHash(p)==chimeSHA(chimeLauncherBytes){_ = os.Remove(p)}
  return "",e
 }
 return p,nil
}
func chimeServerReport(game string)string{
 root:=filepath.Dir(game);p:=filepath.Join(root,chimeEntryName)
 s:="\r\n[IA_CHIME] Motor 21 | "+chimeRevision3+" | OPUS local, memoria por catálogo y F10; prioridad por escenas y catálogo dinámico. Insignia morada superior derecha; F10 despliega y recoge el panel en ventana o sin bordes; modo exclusivo pasa temporalmente a ventana normal y se restaura al cerrar. Mantén Ctrl al abrir para ventana normal. Inventario de recursos y pendientes en .local/CHIME."
 if chimeFileHash(p)==chimeSHA(chimeLauncherBytes){s+="\r\n[IA_CHIME_ENTRADA_LISTA] "+chimeEntryName;if v,e:=chimeVariants(root);e==nil&&chimeVerifyReceipt(root,v,chimeFileHash(p))==nil{s+="\r\n[IA_CHIME_INSTALL_VERIFIED] "+chimeReceiptName}else{s+="\r\n[IA_CHIME_INSTALL_RECEIPT_MISSING_OR_INVALID]"}}
 path:=filepath.Join(root,"IA Traductora",".local","CHIME","diagnostico.json")
 if st,e:=os.Lstat(path);e==nil&&st.Mode().IsRegular()&&st.Size()<32768{
  var data map[string]any
  if b,e:=os.ReadFile(path);e==nil&&json.Unmarshal(b,&data)==nil&&data["schema"]=="ia-chime-presentation-v12"&&data["motor"]==float64(21)&&data["revision"]==chimeRevision3{
   s+="\r\n[IA_CHIME_SESION] "+string(b)
  }
 }
 return s
}
func chimeServerStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 question:="Motor 21: instala Chime IA.exe, OPUS local y memoria. Cierra el juego. El arranque normal prepara la cola brevemente; mantén Mayús al abrir para preparar todo. Insignia morada arriba a la derecha; F10 despliega y recoge el panel, en ventana o sin bordes. Si el juego está en modo exclusivo se usa temporalmente ventana normal y se restaura al cerrar. Mantén Ctrl al abrir para ventana normal. El CFSI original no se modifica. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · CHIME CFSI"))),0x24|0x100)
 if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando y extrayendo OPUS local...")
 go func(){
  result,out:="IA_CHIME_INSTALACION_FALLO",""
  defer func(){
   if recover()!=nil{result="IA_CHIME_INSTALACION_FALLO";out=""}
   ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)
  }()
  var e error
  out,e=chimeServerInstall(game)
  if e==nil{result="IA_CHIME_ENTRADA_LISTA"}else{result=fmt.Sprintf("%s",iaSafeInstallCode(e.Error()))}
 }()
}
