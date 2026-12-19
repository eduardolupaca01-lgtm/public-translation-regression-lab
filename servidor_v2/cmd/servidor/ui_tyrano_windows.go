//go:build windows

package main

import ("os";"path/filepath";"strings";"syscall";"unsafe")

func iaCreateTYRANOControls(ui *iaUI){
 h:=ui.hwnd
 ui.tyranoInfo=iaControl(h,"STATIC","1. Selecciona el EXE, package.nw o index.html del juego TYRANO:",0,230,187,780,34,0)
 ui.tyranoInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.tyranoBrowse=iaControl(h,"BUTTON","ARCHIVO",0,843,226,169,46,iaCmdTYRANOBrowse)
 ui.tyranoInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdTYRANOInstall)
 ui.tyranoCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdTYRANOStatus)
 ui.tyranoLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.tyranoStatus=iaControl(h,"STATIC","Motor 16 · TYRANO · piloto NW.js / WebView2",0,230,664,773,39,0)
 iaTYRANOLog(ui,"[IA_TYRANO] Motor 16 · tyrano-nw-web-v1 · revisión "+tyranoRevision+". Lanzador en carpeta original y recursos privados, OPUS local y texto de diálogos/opciones en etiquetas TYRANO. F10 muestra diagnóstico y ajuste de anchura. Inicio local index.html verificado, sin ejecutar ajustes del manifiesto NW antiguo; no se importan partidas anteriores ni se modifica el original.")
 iaRefreshTYRANO(ui)
}
func iaTYRANOLog(ui *iaUI,s string){if ui.tyranoLogText!=""{ui.tyranoLogText+="\r\n"};ui.tyranoLogText+=s;iaSet(ui.tyranoLogs,ui.tyranoLogText);iaSendMessage.Call(ui.tyranoLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.tyranoLogs,0x00B7,0,0)}
func iaRefreshTYRANO(ui *iaUI){
 for _,v:=range []struct{h uintptr;ready bool}{{ui.tyranoBrowse,true},{ui.tyranoInstall,ui.tyranoFile!=""},{ui.tyranoCheck,ui.tyranoFile!=""}}{
  if v.h==0{continue};enabled:=uintptr(0);if ui.tyranoActive&&v.ready&&!ui.busy{enabled=1};iaEnableWindow.Call(v.h,enabled);iaInvalidateRect.Call(v.h,0,1)
 }
}
var iaSelectTyranoFile=func(owner uintptr)(string,error){
 f:=append(syscall.StringToUTF16("TYRANO (*.exe;*.nw;*.zip;index.html)"),syscall.StringToUTF16("*.exe;*.nw;*.zip;index.html")...)
 f=append(f,0)
 return iaChooseFile(owner,f,"Selecciona el juego TYRANO / TyranoBuilder")
}
func iaTYRANOSelect(ui *iaUI){
 if !ui.tyranoActive||ui.busy{return}
 p,e:=iaSelectTyranoFile(ui.hwnd);if e!=nil||p==""{return}
 ui.tyranoFile="";ui.tyranoOutput="";iaSet(ui.tyranoInput,"");defer iaRefreshTYRANO(ui)
 d,e:=tyranoDetect(p);if e!=nil{iaTYRANOLog(ui,"["+iaSafeInstallCode(e.Error())+"]");if detail:=tyranoResourceDetail(e);detail!=""{iaTYRANOLog(ui,detail)};iaSet(ui.tyranoStatus,"No se verificó un paquete TYRANO compatible.");return}
 defer d.close();ui.tyranoFile=d.source;iaSet(ui.tyranoInput,d.source)
 iaTYRANOLog(ui,"[IA_TYRANO_DETECTADO] "+d.summary())
 if _,err:=tyranoVerifyInstall(filepath.Dir(d.source));err==nil{ui.tyranoOutput=filepath.Join(filepath.Dir(d.source),tyranoPlayer);iaSet(ui.tyranoStatus,"TYRANO instalado. Puede actualizarlo.")}else{iaSet(ui.tyranoStatus,"Exportación TYRANO reconocida. Lista para instalar.")}
}
func iaTYRANOStart(ui *iaUI){
 if !ui.tyranoActive||ui.tyranoFile==""||ui.busy{return}
 q:="Instalar TYRANO IA.exe junto al juego y guardar los recursos privados de OPUS y WebView2 en IA Traductora. No se modifica el original ni se importan partidas anteriores. Cierra el juego antes de actualizar. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · TYRANO"))),0x24|0x100);if yes!=6{return}
 ui.busy=true;ui.tyranoOutput="";iaRefreshTYRANO(ui);iaSet(ui.tyranoStatus,"Extrayendo y verificando recursos TYRANO...")
 game:=ui.tyranoFile
 go func(){
  result:="IA_TYRANO_OPERACION_FALLO";output:=""
  defer func(){if recover()!=nil{result="IA_TYRANO_OPERACION_FALLO";output=""};ui.mu.Lock();ui.tyranoResult=result;ui.tyranoPendingOutput=output;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMTYRANODone,0,0)}()
  exe,e:=os.Executable();if e==nil{var pkg *packageReader;pkg,e=readPackage(exe);if e==nil{defer pkg.Close();output,e=tyranoInstall(game,pkg)}}
  if e==nil&&output!=""{result="IA_TYRANO_INSTALADO"}else if e!=nil{result=iaSafeInstallCode(e.Error());if detail:=tyranoResourceDetail(e);detail!=""{result+="\n"+detail}}
 }()
}
func iaTYRANOFinish(ui *iaUI){
 ui.mu.Lock();r,out:=ui.tyranoResult,ui.tyranoPendingOutput;ui.tyranoResult="";ui.tyranoPendingOutput="";ui.mu.Unlock()
 ui.busy=false;ui.tyranoOutput=out;code,detail,_:=strings.Cut(r,"\n");r=code;iaTYRANOLog(ui,"["+r+"]");if detail!=""{iaTYRANOLog(ui,detail)};iaRefreshTYRANO(ui)
 if r=="IA_TYRANO_INSTALADO"&&out!=""{iaSet(ui.tyranoStatus,"Listo. Abre TYRANO IA.exe en la carpeta original; F10.");iaTYRANOStatus(ui)}else{iaSet(ui.tyranoStatus,"Operación detenida. Copia el diagnóstico.")}
}
func iaTYRANOReport(ui *iaUI)string{
 if ui.tyranoFile==""{return ui.tyranoLogText}
 return ui.tyranoLogText+"\r\n"+tyranoDiagnostic(filepath.Dir(ui.tyranoFile))
}
func iaTYRANOStatus(ui *iaUI){if ui.tyranoActive&&!ui.busy{iaSet(ui.tyranoLogs,iaTYRANOReport(ui))}}
