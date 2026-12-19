//go:build windows

package main

import ("os";"path/filepath";"strings";"unsafe")

func iaCreateNEXASControls(ui *iaUI){
 h:=ui.hwnd
 ui.nexasInfo=iaControl(h,"STATIC","1. Selecciona el EXE del juego NeXAS 1.05:",0,230,187,780,34,0)
 ui.nexasInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.nexasBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdNEXASBrowse)
 ui.nexasInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdNEXASInstall)
 ui.nexasCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdNEXASStatus)
 ui.nexasLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.nexasStatus=iaControl(h,"STATIC","Motor 17 · NEXAS · piloto PAC/BIN",0,230,664,773,39,0)
 iaNEXASLog(ui,"[IA_NEXAS] Motor 17 · perfil 1.05 PAC3/BIN · OPUS local. Piloto de preparación previa; originales intactos, traducción en copia privada. No es traducción en vivo.")
 iaRefreshNEXAS(ui)
}
func iaNEXASLog(ui *iaUI,s string){if ui.nexasLogText!=""{ui.nexasLogText+="\r\n"};ui.nexasLogText+=s;iaSet(ui.nexasLogs,ui.nexasLogText);iaSendMessage.Call(ui.nexasLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.nexasLogs,0x00B7,0,0)}
func iaRefreshNEXAS(ui *iaUI){
 for _,v:=range []struct{h uintptr;ready bool}{{ui.nexasBrowse,true},{ui.nexasInstall,ui.nexasFile!=""},{ui.nexasCheck,ui.nexasFile!=""}}{
  if v.h==0{continue};enabled:=uintptr(0);if ui.nexasActive&&v.ready&&!ui.busy{enabled=1};iaEnableWindow.Call(v.h,enabled);iaInvalidateRect.Call(v.h,0,1)
 }
}
var iaSelectNexasFile=func(owner uintptr)(string,error){return iaChooseFile(owner,iaExeFilterUTF16(),"Selecciona el juego NeXAS 1.05")}
func iaNEXASSelect(ui *iaUI){
 if !ui.nexasActive||ui.busy{return}
 p,e:=iaSelectNexasFile(ui.hwnd);if e!=nil||p==""{return}
 ui.nexasFile="";ui.nexasOutput="";iaSet(ui.nexasInput,"");defer iaRefreshNEXAS(ui)
 d,e:=nexasDetect(p);if e!=nil{iaNEXASLog(ui,"["+iaSafeInstallCode(e.Error())+"]");iaSet(ui.nexasStatus,"No se verificó un paquete NEXAS compatible.");return}
 ui.nexasFile=d;iaSet(ui.nexasInput,d)
 iaNEXASLog(ui,"[IA_NEXAS_DETECTADO] "+"Perfil NeXAS 1.05 verificado: 27 BIN, 19 entradas de configuración.")
 if _,err:=nexasVerifyInstall(filepath.Dir(d));err==nil{ui.nexasOutput=filepath.Join(filepath.Dir(d),nexasLauncher);iaSet(ui.nexasStatus,"NEXAS instalado. Abre el lanzador.")}else{iaSet(ui.nexasStatus,"Juego NeXAS reconocido. Lista para instalar.")}
}
func iaNEXASStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Instalar NeXAS IA.exe y OPUS local. El piloto prepara una copia privada en el primer inicio y requiere espacio libre. No se modifica el original. Cierra el juego. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · NEXAS"))),0x24|0x100);if yes!=6{return}
 ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Extrayendo y verificando recursos NEXAS...")
 game:=ui.nexasFile
 go func(){
  result:="IA_NEXAS_OPERACION_FALLO";output:=""
  defer func(){if recover()!=nil{result="IA_NEXAS_OPERACION_FALLO";output=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=output;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  exe,e:=os.Executable();if e==nil{var pkg *packageReader;pkg,e=readPackage(exe);if e==nil{defer pkg.Close();output,e=nexasInstall(game,pkg)}}
  if e==nil&&output!=""{result="IA_NEXAS_INSTALADO"}else if e!=nil{result=iaSafeInstallCode(e.Error())}
 }()
}
func iaNEXASFinish(ui *iaUI){
 ui.mu.Lock();r,out:=ui.nexasResult,ui.nexasPendingOutput;ui.nexasResult="";ui.nexasPendingOutput="";ui.mu.Unlock()
 ui.busy=false;ui.nexasOutput=out;code,detail,_:=strings.Cut(r,"\n");r=code;iaNEXASLog(ui,"["+r+"]");if detail!=""{iaNEXASLog(ui,detail)};iaRefreshNEXAS(ui)
 if r=="IA_NEXAS_INSTALADO"&&out!=""{iaSet(ui.nexasStatus,"Listo. Abre NeXAS IA.exe en la carpeta original.");iaNEXASStatus(ui)}else{iaSet(ui.nexasStatus,"Operación detenida. Copia el diagnóstico.")}
}
func iaNEXASReport(ui *iaUI)string{
 if ui.nexasFile==""{return ui.nexasLogText}
 return ui.nexasLogText+"\r\n"+nexasDiagnostic(filepath.Dir(ui.nexasFile))
}
func iaNEXASStatus(ui *iaUI){if ui.nexasActive&&!ui.busy{iaSet(ui.nexasLogs,iaNEXASReport(ui))}}
