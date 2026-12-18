//go:build windows
package main
import("os";"path/filepath";"strings";"time";"unsafe")
func iaCreateREALLIVEControls(ui *iaUI){
 h:=ui.hwnd
 ui.realliveInfo=iaControl(h,"STATIC","1. Selecciona SiglusEngine_Steam.exe con el juego cerrado:",0,230,187,780,34,0)
 ui.realliveInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.realliveBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdREALLIVEBrowse)
 ui.realliveInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdREALLIVEInstall)
 ui.realliveCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdREALLIVEStatus)
 ui.realliveLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.realliveStatus=iaControl(h,"STATIC","Motor 15 · REALLIVE · OPUS en segundo plano",0,230,664,773,39,0)
 iaREALLIVELog(ui,"[IA_REALLIVE] Motor 15 · Perfil reallive-quoted-slot-v1 · revisión native-parser-choices-v5. Piloto CLANNAD English HD: instala o actualiza IA Traductora; abre REALLIVE IA.exe. Inicio original, OPUS en segundo plano, F10 compacto. Sustituye diálogos verificados sin cambiar archivos ni partidas; traduce opciones de decisión desde el lector nativo común, más diálogos, búfer nativo para textos largos y recuperación anticipada de memoria OPUS. Lotes OPUS de hasta seis textos, reintentos recuperables y diagnóstico de inferencia.")
 iaRefreshREALLIVE(ui)
}
func iaREALLIVELog(ui *iaUI,s string){if ui.realliveLogText!=""{ui.realliveLogText+="\r\n"};ui.realliveLogText+=s;iaSet(ui.realliveLogs,ui.realliveLogText);iaSendMessage.Call(ui.realliveLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.realliveLogs,0x00B7,0,0)}
func iaRefreshREALLIVE(ui *iaUI){
 for _,v:=range []struct{h uintptr;ready bool}{{ui.realliveBrowse,true},{ui.realliveInstall,ui.realliveReady},{ui.realliveCheck,ui.realliveFile!=""}}{
  if v.h==0{continue};enabled:=uintptr(0);if ui.realliveActive&&v.ready&&!ui.busy{enabled=1};iaEnableWindow.Call(v.h,enabled);iaInvalidateRect.Call(v.h,0,1)
 }
}
func iaREALLIVESelect(ui *iaUI){
 if !ui.realliveActive||ui.busy{return}
 p,e:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona SiglusEngine_Steam.exe de una copia cerrada de REALLIVE");if e!=nil||p==""{return}
 ui.realliveFile="";ui.realliveReady=false;ui.realliveInstalled=false;iaSet(ui.realliveInput,"")
 d,e:=detectREALLIVE(p);if e!=nil{iaREALLIVELog(ui,"["+iaSafeInstallCode(e.Error())+"]");iaSet(ui.realliveStatus,"Motor o archivos no reconocidos.");iaRefreshREALLIVE(ui);return}
 ui.realliveFile=d.Executable;ui.realliveReady=d.Verified
 _,e=realliveVerifyInstall(d.Root);ui.realliveInstalled=e==nil;iaSet(ui.realliveInput,p);iaREALLIVELog(ui,"[IA_REALLIVE_DETECTADO] "+d.summary())
 if !d.Verified{iaSet(ui.realliveStatus,"Edición no verificada. No se instalará.")}else if ui.realliveInstalled{iaSet(ui.realliveStatus,"REALLIVE instalado. Puede actualizarse sin borrar memoria.")}else{iaSet(ui.realliveStatus,"Edición reconocida. Lista para instalar.")}
 iaRefreshREALLIVE(ui)
}
func iaREALLIVEReport(ui *iaUI)string{if ui.realliveFile==""||!ui.realliveInstalled{return ui.realliveLogText};seen:=map[string]bool{};var lines []string;for _,l:=range strings.Split(ui.realliveLogText,"\r\n"){if !seen[l]&&l!=""{seen[l]=true;lines=append(lines,l)}};return strings.Join(lines,"\r\n")+"\r\n"+realliveDiagnostic(filepath.Dir(ui.realliveFile))}
func iaREALLIVEStatus(ui *iaUI){iaSet(ui.realliveLogs,iaREALLIVEReport(ui))}
func iaREALLIVEStart(ui *iaUI){
 if !ui.realliveActive||!ui.realliveReady||ui.busy{return}
 q:="Instalar o actualizar REALLIVE IA.exe y OPUS en esta copia cerrada. No se modificará el juego original. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · REALLIVE"))),0x24|0x100);if yes!=6{return}
 ui.busy=true;iaRefreshREALLIVE(ui);iaSet(ui.realliveStatus,"Instalando IA Traductora...")
 game:=ui.realliveFile
 go func(){
  result:="IA_REALLIVE_OPERACION_FALLO";defer func(){if recover()!=nil{result="IA_REALLIVE_OPERACION_FALLO"};ui.mu.Lock();ui.realliveResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMREALLIVEDone,0,0)}()
  exe,e:=os.Executable();if e==nil{var pkg *packageReader;pkg,e=readPackage(exe);if e==nil{defer pkg.Close();e=realliveInstallPackage(game,pkg)}}
  if e==nil{result="IA_REALLIVE_INSTALADO"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
func iaREALLIVEFinish(ui *iaUI){ui.mu.Lock();r:=ui.realliveResult;ui.realliveResult="";ui.mu.Unlock();ui.busy=false;_,e:=realliveVerifyInstall(filepath.Dir(ui.realliveFile));ui.realliveInstalled=e==nil;iaREALLIVELog(ui,"["+r+"]");iaRefreshREALLIVE(ui);iaREALLIVEStatus(ui);if r=="IA_REALLIVE_INSTALADO"{iaSet(ui.realliveStatus,"Listo. Abre REALLIVE IA.exe, F10 en el juego.")}else{iaSet(ui.realliveStatus,"Operación detenida. Copia el diagnóstico.")}}
func iaREALLIVECopyDiagnostic(ui *iaUI,hwnd uintptr)error{report:=iaREALLIVEReport(ui);iaSet(ui.realliveLogs,report);var e error;for i:=0;i<4;i++{e=iaCopyDiagnostics(hwnd,report);if e==nil||e.Error()!="IA_PORTAPAPELES_OCUPADO"{return e};time.Sleep(40*time.Millisecond)};return e}
