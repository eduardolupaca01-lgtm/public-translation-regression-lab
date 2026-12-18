//go:build windows
package main
import("os";"path/filepath";"strings";"time";"unsafe")
func iaCreateQLIEControls(ui *iaUI){
 h:=ui.hwnd
 ui.qlieInfo=iaControl(h,"STATIC","1. Selecciona el EXE principal del juego QLIE cerrado:",0,230,187,780,34,0)
 ui.qlieInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.qlieBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdQLIEBrowse)
 ui.qlieInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdQLIEInstall)
 ui.qlieCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdQLIEStatus)
 ui.qlieLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.qlieStatus=iaControl(h,"STATIC","Motor 13 · QLIE · OPUS en segundo plano",0,230,664,773,39,0)
 iaQLIELog(ui,"[IA_QLIE] Motor 13 · Perfil qlie-ansi-draw-v1 · revisión literal-quotes-v3. Instala o actualiza IA Traductora; luego abre QLIE IA.exe. El juego abre normalmente, OPUS prepara diálogos completos, citas y líneas de continuación en segundo plano. F10 muestra diagnóstico. Solo edición inglesa verificada; originales y partidas intactos.")
 iaRefreshQLIE(ui)
}
func iaQLIELog(ui *iaUI,s string){if ui.qlieLogText!=""{ui.qlieLogText+="\r\n"};ui.qlieLogText+=s;iaSet(ui.qlieLogs,ui.qlieLogText);iaSendMessage.Call(ui.qlieLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.qlieLogs,0x00B7,0,0)}
func iaRefreshQLIE(ui *iaUI){
 for _,v:=range []struct{h uintptr;ready bool}{{ui.qlieBrowse,true},{ui.qlieInstall,ui.qlieReady},{ui.qlieCheck,ui.qlieFile!=""}}{
  if v.h==0{continue};enabled:=uintptr(0);if ui.qlieActive&&v.ready&&!ui.busy{enabled=1};iaEnableWindow.Call(v.h,enabled);iaInvalidateRect.Call(v.h,0,1)
 }
}
func iaQLIESelect(ui *iaUI){
 if !ui.qlieActive||ui.busy{return}
 p,e:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona el EXE principal de una copia cerrada de QLIE");if e!=nil||p==""{return}
 ui.qlieFile="";ui.qlieReady=false;ui.qlieInstalled=false;iaSet(ui.qlieInput,"")
 d,e:=detectQLIE(p);if e!=nil{iaQLIELog(ui,"["+iaSafeInstallCode(e.Error())+"]");iaSet(ui.qlieStatus,"Motor o archivos no reconocidos.");iaRefreshQLIE(ui);return}
 ui.qlieFile=d.Executable;ui.qlieReady=d.Verified
 _,e=qlieVerifyInstall(d.Root);ui.qlieInstalled=e==nil;iaSet(ui.qlieInput,p);iaQLIELog(ui,"[IA_QLIE_DETECTADO] "+d.summary())
 if !d.Verified{iaSet(ui.qlieStatus,"QLIE detectado, edición no verificada. No se instalará.")}else if ui.qlieInstalled{iaSet(ui.qlieStatus,"QLIE instalado. Puede actualizarse sin borrar memoria.")}else{iaSet(ui.qlieStatus,"Edición reconocida. Lista para instalar.")}
 iaRefreshQLIE(ui)
}
func iaQLIEReport(ui *iaUI)string{if ui.qlieFile==""||!ui.qlieInstalled{return ui.qlieLogText};seen:=map[string]bool{};var lines []string;for _,l:=range strings.Split(ui.qlieLogText,"\r\n"){if !seen[l]&&l!=""{seen[l]=true;lines=append(lines,l)}};return strings.Join(lines,"\r\n")+"\r\n"+qlieDiagnostic(filepath.Dir(ui.qlieFile))}
func iaQLIEStatus(ui *iaUI){iaSet(ui.qlieLogs,iaQLIEReport(ui))}
func iaQLIEStart(ui *iaUI){
 if !ui.qlieActive||!ui.qlieReady||ui.busy{return}
 q:="Instalar o actualizar QLIE IA.exe y OPUS en esta copia cerrada. No se modificará el juego original. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · QLIE"))),0x24|0x100);if yes!=6{return}
 ui.busy=true;iaRefreshQLIE(ui);iaSet(ui.qlieStatus,"Instalando IA Traductora...")
 game:=ui.qlieFile
 go func(){
  result:="IA_QLIE_OPERACION_FALLO";defer func(){if recover()!=nil{result="IA_QLIE_OPERACION_FALLO"};ui.mu.Lock();ui.qlieResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMQLIEDone,0,0)}()
  exe,e:=os.Executable();if e==nil{var pkg *packageReader;pkg,e=readPackage(exe);if e==nil{defer pkg.Close();e=qlieInstallPackage(game,pkg)}}
  if e==nil{result="IA_QLIE_INSTALADO"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
func iaQLIEFinish(ui *iaUI){ui.mu.Lock();r:=ui.qlieResult;ui.qlieResult="";ui.mu.Unlock();ui.busy=false;_,e:=qlieVerifyInstall(filepath.Dir(ui.qlieFile));ui.qlieInstalled=e==nil;iaQLIELog(ui,"["+r+"]");iaRefreshQLIE(ui);iaQLIEStatus(ui);if r=="IA_QLIE_INSTALADO"{iaSet(ui.qlieStatus,"Listo. Abre QLIE IA.exe; F10: diagnóstico.")}else{iaSet(ui.qlieStatus,"Operación detenida. Copia el diagnóstico.")}}
func iaQLIECopyDiagnostic(ui *iaUI,hwnd uintptr)error{report:=iaQLIEReport(ui);iaSet(ui.qlieLogs,report);var e error;for i:=0;i<4;i++{e=iaCopyDiagnostics(hwnd,report);if e==nil||e.Error()!="IA_PORTAPAPELES_OCUPADO"{return e};time.Sleep(40*time.Millisecond)};return e}
