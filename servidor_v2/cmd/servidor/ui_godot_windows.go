//go:build windows

package main

import (
 "os"
 "unicode/utf16"
 "unsafe"
)

func iaCreateGodotControls(ui *iaUI){
 h:=ui.hwnd
 ui.godotInfo=iaControl(h,"STATIC","1. Selecciona EXE, PCK o project.godot (Godot 1.x–4.x; antiguos: piloto explícito):",0,230,187,780,34,0)
 ui.godotInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.godotBrowse=iaControl(h,"BUTTON","EXE / GODOT",0,843,226,169,46,iaCmdGodotBrowse)
 ui.godotInstall=iaControl(h,"BUTTON","2. INSTALAR PILOTO",0,230,302,326,59,iaCmdGodotInstall)
 ui.godotCheck=iaControl(h,"BUTTON","Estado IA Traductora",0,566,302,446,59,iaCmdGodotStatus)
 ui.godotPrepBtn=iaControl(h,"BUTTON","3. PREPARAR TRADUCCIONES",0,230,367,390,38,iaCmdGodotPrepare)
 ui.godotPlay=iaControl(h,"BUTTON","4. JUGAR GODOT ANTIGUO (QA)",0,630,367,382,38,iaCmdGodotPlay)
 ui.godotLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.godotStatus=iaControl(h,"STATIC","Godot: preparación local en exportaciones verificadas.",0,230,664,773,39,0)
 ui.godotRecover=iaControl(h,"BUTTON","Restaurar Godot",0,501,710,274,36,iaCmdGodotRecover)
 iaGodotLog(ui,"[IA_GODOT_FIX4.4] OPUS local. Preparación automática de recursos verificados; antiguo: presentación autorizada.")
}
func iaGodotLog(ui *iaUI,s string){
 if ui.godotLogText!=""{ui.godotLogText+="\r\n"};ui.godotLogText+=s
 if ui.godotLogs!=0{iaSet(ui.godotLogs,ui.godotLogText);iaSendMessage.Call(ui.godotLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.godotLogs,0x00B7,0,0)}
}
func iaRefreshGodot(ui *iaUI){
 for _,action:=range []struct{h uintptr;visible,ready bool}{
  {ui.godotPrepBtn,ui.godotPrepareProfile,ui.godotPrepareReady},
  {ui.godotPlay,ui.godotLegacy,ui.godotPlayReady},
 }{
  if action.h==0{continue}
  show,enable:=uintptr(0),uintptr(0)
  if ui.godotActive&&action.visible{show=5;if !ui.busy&&action.ready{enable=1}}
  iaShowWindow.Call(action.h,show);iaEnableWindow.Call(action.h,enable);iaInvalidateRect.Call(action.h,0,1)
 }
 for _,h:=range []uintptr{ui.godotBrowse,ui.godotInstall,ui.godotRecover,ui.godotCheck}{
  if h==0{continue};v:=uintptr(0)
  if ui.godotActive&&!ui.busy&&(h==ui.godotBrowse||(h==ui.godotCheck&&ui.godotFile!="")||(h==ui.godotInstall&&ui.godotReady)||(h==ui.godotRecover&&ui.godotRecoverReady)){v=1}
  iaEnableWindow.Call(h,v);iaInvalidateRect.Call(h,0,1)
 }
}
func iaGodotSelect(ui *iaUI){
 filter:=utf16.Encode([]rune("Godot EXE, PCK, proyecto\x00*.exe;*.pck;project.godot\x00\x00"))
 p,e:=iaChooseFile(ui.hwnd,filter,"Selecciona una COPIA cerrada de Godot")
 if e!=nil{iaGodotLog(ui,"IA_GODOT_SELECTOR_ERROR");return};if p==""{return}
 ui.godotFile="";ui.godotReady=false;ui.godotRecoverReady=false;ui.godotLegacy=false;ui.godotPlayReady=false;ui.godotPrepareProfile=false;ui.godotPrepareReady=false;iaSet(ui.godotInput,"");defer iaRefreshGodot(ui)
 if _,_,owned:=godotRecoverySelection(p);owned==nil{
  ui.godotFile=p;ui.godotRecoverReady=true;iaSet(ui.godotInput,p)
 }
 d,e:=detectGodot(p);if e!=nil{
  code:=iaSafeInstallCode(e.Error());iaGodotLog(ui,code)
  if d.Version!=""{iaGodotLog(ui,d.summary())}
  switch code{
  case "IA_GODOT_PCK_AUSENTE":iaSet(ui.godotStatus,"Sin PCK reconocido. Comprueba el EXE y su motor; copia el diagnóstico.")
  case "IA_GODOT_PCK_AMBIGUO":iaSet(ui.godotStatus,"Hay dos PCK asociados al EXE. No se instalará.")
  default:iaSet(ui.godotStatus,"No se pudo verificar el paquete. Copia el diagnóstico.")
  }
  if ui.godotRecoverReady{iaGodotLog(ui,"IA_GODOT_RESTAURACION_PROPIA_DISPONIBLE");iaSet(ui.godotStatus,"Original no verificado. Puedes restaurar solo el complemento propio.")}
  return
 }
 ui.godotFile=p;iaGodotSetActions(ui,d);iaSet(ui.godotInput,p);iaGodotLog(ui,d.summary())
 if ui.godotLegacy{
  if ui.godotPlayReady{iaSet(ui.godotStatus,"Piloto antiguo instalado. Puedes PREPARAR TRADUCCIONES y luego JUGAR GODOT ANTIGUO.")}else if ui.godotReady{iaSet(ui.godotStatus,"Piloto antiguo: controles de presentación autorizados. Instala en una copia cerrada.")}else{iaSet(ui.godotStatus,"Piloto antiguo bloqueado: revisa estado o restaura archivos propios.")};return
 }
 if ui.godotPrepareReady{iaSet(ui.godotStatus,"Godot listo. Preparacion automatica al abrir; preparacion completa manual opcional.");return}
 if ui.godotPrepareProfile&&ui.godotRecoverReady{iaSet(ui.godotStatus,"Para actualizar una instalacion previa: restaura y reinstala con el juego cerrado.");return}
 if ui.godotReady{iaSet(ui.godotStatus,"Perfil Godot candidato. Cierra la copia del juego antes de instalar.")}else{iaSet(ui.godotStatus,"Godot "+d.Version+": solo diagnóstico; instalación no habilitada. "+d.Block)}
}
func iaGodotAction(ui *iaUI,restore bool){
 if ui.busy||!ui.godotActive||(restore&&!ui.godotRecoverReady)||(!restore&&!ui.godotReady){return}
 question:="Instalar piloto propio en una COPIA cerrada del juego Godot compatible. No modifica EXE/PCK ni inicia el juego. ¿Continuar?"
 if ui.godotLegacy&&!restore{question="Instalar el piloto EXPERIMENTAL 1.x/2.x en una copia cerrada. Solo controles de presentación autorizados. Después usa JUGAR GODOT ANTIGUO. ¿Continuar?"}
 if restore{question="Retirar el complemento Godot propio. Se conserva memoria y archivos originales. ¿Continuar?"}
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · Godot"))),0x24|0x100)
 if yes!=6{return}
 ui.busy=true;iaRefreshGodot(ui);iaSet(ui.godotStatus,"Verificando archivos...")
 selected:=ui.godotFile;legacy:=ui.godotLegacy
 go func(){
  result:="IA_GODOT_FALLO"
  defer func(){if recover()!=nil{result="IA_GODOT_FALLO"};ui.mu.Lock();ui.godotResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMGodotDone,0,0)}()
  var e error
  if restore{e=godotRecover(selected);if e==nil{result="IA_GODOT_RESTAURADO"}}else{
   var source string;source,e=os.Executable()
   if e==nil{var p *packageReader;p,e=readPackage(source);if e==nil{defer p.Close();if legacy{e=godotInstallLegacy(selected,p)}else{e=godotInstall(selected,p)}}}
   if e==nil{result="IA_GODOT_INSTALADO_PILOTO"}
  }
  if e!=nil{result=iaSafeInstallCode(godotIOPhase("INSTALACION",e).Error())}
 }()
}
func iaGodotFinish(ui *iaUI){
 ui.mu.Lock();s:=ui.godotResult;ui.godotResult="";ui.godotProgress="";ui.mu.Unlock();ui.busy=false
 _,_,e:=godotRecoverySelection(ui.godotFile);ui.godotRecoverReady=e==nil
 if d,err:=detectGodot(ui.godotFile);err==nil{iaGodotSetActions(ui,d)}else{ui.godotReady=false;ui.godotPlayReady=false;ui.godotPrepareProfile=false;ui.godotPrepareReady=false}
 iaRefreshGodot(ui)
 iaGodotLog(ui,"["+s+"]");iaSet(ui.godotStatus,s)
}
func iaGodotStatus(ui *iaUI){
 if ui.godotFile==""{return}
 s,e:=godotStatus(ui.godotFile);if e!=nil{iaGodotLog(ui,iaSafeInstallCode(e.Error()));return}
 iaGodotLog(ui,s);iaSet(ui.godotStatus,s)
}

func iaGodotSetActions(ui *iaUI,d godotDetection){
 ui.godotLegacy=godotLegacyCandidate(d)
 ui.godotReady=d.installable()
 ui.godotPlayReady=false
 ui.godotPrepareProfile=godotPrepareProfile(d)
 ui.godotPrepareReady=ui.godotPrepareProfile&&godotPrepareAvailable(d)
 if ui.godotPrepareReady{ui.godotReady=false}
 if ui.godotLegacy{ui.godotReady,ui.godotPlayReady=godotLegacyUIActions(d)}
}
func iaGodotPlay(ui *iaUI){
 if ui.busy||!ui.godotActive||!ui.godotLegacy||!ui.godotPlayReady{return}
 selected:=ui.godotFile
 d,e:=detectGodot(selected);if e!=nil{ui.godotPlayReady=false;iaRefreshGodot(ui);iaGodotLog(ui,iaSafeInstallCode(e.Error()));return}
 _,ready:=godotLegacyUIActions(d)
 if !ready{iaGodotSetActions(ui,d);iaRefreshGodot(ui);iaGodotLog(ui,"IA_GODOT_LEGACY_NO_LISTO");return}
 question:="Abrir el EXE original de esta copia mediante la IA local verificada. El Servidor espera hasta que cierres el juego. No es una versión certificada. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · Godot antiguo (QA)"))),0x24|0x100)
 if yes!=6{return}
 ui.busy=true;iaRefreshGodot(ui);iaSet(ui.godotStatus,"Verificando motor y juego. Cierra el juego para terminar la sesión.")
 go func(){
  result:="IA_GODOT_LEGACY_FALLO"
  defer func(){if recover()!=nil{result="IA_GODOT_LEGACY_FALLO"};ui.mu.Lock();ui.godotResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMGodotDone,0,0)}()
  source,e:=os.Executable()
  if e==nil{var p *packageReader;p,e=readPackage(source);if e==nil{defer p.Close();e=godotPlayLegacy(selected,p)}}
  if e==nil{result="IA_GODOT_LEGACY_SESION_CERRADA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}

func iaGodotPrepare(ui *iaUI){
 if ui.busy||!ui.godotActive||!ui.godotPrepareReady{return}
 question:="Escanear los recursos de texto legibles y preparar la memoria con OPUS local. Puede tardar segun la cantidad de textos. No modifica EXE/PCK, ni abre el juego. Mantén el juego cerrado hasta terminar. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · Preparacion Godot"))),0x24|0x100)
 if yes!=6{return}
 selected:=ui.godotFile
 ui.busy=true;iaRefreshGodot(ui);iaSet(ui.godotStatus,"Preparando memoria local. No abras el juego.")
 go func(){
  result:="IA_GODOT_PREPARACION_FALLO"
  defer func(){if recover()!=nil{result="IA_GODOT_PREPARACION_FALLO"};ui.mu.Lock();ui.godotResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMGodotDone,0,0)}()
  progress:=func(s string){ui.mu.Lock();ui.godotProgress=s;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMGodotProgress,0,0)}
  source,e:=os.Executable()
  if e==nil{var p *packageReader;p,e=readPackage(source);if e==nil{defer p.Close();result,e=godotPrepare(selected,p,progress)}}
  if e!=nil{result=iaSafeInstallCode(godotIOPhase("PREPARACION",e).Error())}
 }()
}
