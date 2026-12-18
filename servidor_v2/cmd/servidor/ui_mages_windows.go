//go:build windows
package main
import("os";"path/filepath";"strings";"time";"unsafe")
func iaCreateMAGESControls(ui *iaUI){
 h:=ui.hwnd
 ui.magesInfo=iaControl(h,"STATIC","1. Selecciona Launcher.exe o Game.exe con el juego cerrado:",0,230,187,780,34,0)
 ui.magesInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.magesBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdMAGESBrowse)
 ui.magesInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdMAGESInstall)
 ui.magesCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdMAGESStatus)
 ui.magesLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.magesStatus=iaControl(h,"STATIC","Motor 14 · MAGES · OPUS en segundo plano",0,230,664,773,39,0)
 iaMAGESLog(ui,"[IA_MAGES] Motor 14 · Perfil mages-sc3-native-v1. Instala o actualiza IA Traductora; luego abre MAGES IA.exe. Revisión inicio normal v4: abre Launcher.exe sin depuración; pulsa Start Game. Gestiona la notificación de nombre de hilo de Windows sin tratarla como cierre del juego. OPUS inicia en segundo plano y la conexión SC3 se intenta cuando el juego ya muestra su ventana. F10 muestra diagnóstico. Solo edición inglesa y parche CoZ verificados; originales y partidas intactos.")
 iaRefreshMAGES(ui)
}
func iaMAGESLog(ui *iaUI,s string){if ui.magesLogText!=""{ui.magesLogText+="\r\n"};ui.magesLogText+=s;iaSet(ui.magesLogs,ui.magesLogText);iaSendMessage.Call(ui.magesLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.magesLogs,0x00B7,0,0)}
func iaRefreshMAGES(ui *iaUI){
 for _,v:=range []struct{h uintptr;ready bool}{{ui.magesBrowse,true},{ui.magesInstall,ui.magesReady},{ui.magesCheck,ui.magesFile!=""}}{
  if v.h==0{continue};enabled:=uintptr(0);if ui.magesActive&&v.ready&&!ui.busy{enabled=1};iaEnableWindow.Call(v.h,enabled);iaInvalidateRect.Call(v.h,0,1)
 }
}
func iaMAGESSelect(ui *iaUI){
 if !ui.magesActive||ui.busy{return}
 p,e:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona Launcher.exe o Game.exe de una copia cerrada de MAGES");if e!=nil||p==""{return}
 ui.magesFile="";ui.magesReady=false;ui.magesInstalled=false;iaSet(ui.magesInput,"")
 d,e:=detectMAGES(p);if e!=nil{iaMAGESLog(ui,"["+iaSafeInstallCode(e.Error())+"]");iaSet(ui.magesStatus,"Motor o archivos no reconocidos.");iaRefreshMAGES(ui);return}
 ui.magesFile=d.Executable;ui.magesReady=d.Verified
 _,e=magesVerifyInstall(d.Root);ui.magesInstalled=e==nil;iaSet(ui.magesInput,p);iaMAGESLog(ui,"[IA_MAGES_DETECTADO] "+d.summary())
 if !d.Verified{iaSet(ui.magesStatus,"Edición o Launcher.exe no verificados. No se instalará.")}else if ui.magesInstalled{iaSet(ui.magesStatus,"MAGES instalado. Puede actualizarse sin borrar memoria.")}else{iaSet(ui.magesStatus,"Edición reconocida. Lista para instalar.")}
 iaRefreshMAGES(ui)
}
func iaMAGESReport(ui *iaUI)string{if ui.magesFile==""||!ui.magesInstalled{return ui.magesLogText};seen:=map[string]bool{};var lines []string;for _,l:=range strings.Split(ui.magesLogText,"\r\n"){if !seen[l]&&l!=""{seen[l]=true;lines=append(lines,l)}};return strings.Join(lines,"\r\n")+"\r\n"+magesDiagnostic(filepath.Dir(ui.magesFile))}
func iaMAGESStatus(ui *iaUI){iaSet(ui.magesLogs,iaMAGESReport(ui))}
func iaMAGESStart(ui *iaUI){
 if !ui.magesActive||!ui.magesReady||ui.busy{return}
 q:="Instalar o actualizar MAGES IA.exe y OPUS en esta copia cerrada. No se modificará el juego original. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · MAGES"))),0x24|0x100);if yes!=6{return}
 ui.busy=true;iaRefreshMAGES(ui);iaSet(ui.magesStatus,"Instalando IA Traductora...")
 game:=ui.magesFile
 go func(){
  result:="IA_MAGES_OPERACION_FALLO";defer func(){if recover()!=nil{result="IA_MAGES_OPERACION_FALLO"};ui.mu.Lock();ui.magesResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMMAGESDone,0,0)}()
  exe,e:=os.Executable();if e==nil{var pkg *packageReader;pkg,e=readPackage(exe);if e==nil{defer pkg.Close();e=magesInstallPackage(game,pkg)}}
  if e==nil{result="IA_MAGES_INSTALADO"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
func iaMAGESFinish(ui *iaUI){ui.mu.Lock();r:=ui.magesResult;ui.magesResult="";ui.mu.Unlock();ui.busy=false;_,e:=magesVerifyInstall(filepath.Dir(ui.magesFile));ui.magesInstalled=e==nil;iaMAGESLog(ui,"["+r+"]");iaRefreshMAGES(ui);iaMAGESStatus(ui);if r=="IA_MAGES_INSTALADO"{iaSet(ui.magesStatus,"Listo. Abre MAGES IA.exe, pulsa Start Game; F10 en el juego.")}else{iaSet(ui.magesStatus,"Operación detenida. Copia el diagnóstico.")}}
func iaMAGESCopyDiagnostic(ui *iaUI,hwnd uintptr)error{report:=iaMAGESReport(ui);iaSet(ui.magesLogs,report);var e error;for i:=0;i<4;i++{e=iaCopyDiagnostics(hwnd,report);if e==nil||e.Error()!="IA_PORTAPAPELES_OCUPADO"{return e};time.Sleep(40*time.Millisecond)};return e}
