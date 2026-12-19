//go:build windows

package main

import (
 "os"
 "path/filepath"
 "unsafe"
)

func iaCreateRenpyControls(ui *iaUI){
 h:=ui.hwnd
 ui.renpyInfo=iaControl(h,"STATIC","1. Selecciona el EXE de una copia cerrada del juego Ren'Py:",0,230,187,780,34,0)
 ui.renpyInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.renpyBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdRenpyBrowse)
 ui.renpyInstall=iaControl(h,"BUTTON","2. INSTALAR TRADUCTOR",0,230,302,326,59,iaCmdRenpyInstall)
 ui.renpyCheck=iaControl(h,"BUTTON","Estado IA Traductora",0,566,302,446,59,iaCmdRenpyStatus)
 ui.renpyLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.renpyStatus=iaControl(h,"STATIC","Selecciona un juego Ren'Py.",0,230,664,773,39,0)
 ui.renpyRecover=iaControl(h,"BUTTON","Restaurar Ren'Py",0,501,710,274,36,iaCmdRenpyRecover)
 iaUser32.NewProc("SetTimer").Call(h,0x5245,1000,0)
 iaRenpyLog(ui,"[IA_RENPY_FIX8] Menú limpio; preparación opcional. Prioridad de escena y primera presentación; OPUS en segundo plano. F10: diagnóstico vertical.")
}
func iaRenpyLog(ui *iaUI,s string){
 if ui.renpyLogText!=""{ui.renpyLogText+="\r\n"};ui.renpyLogText+=s
 if ui.renpyLogs!=0{iaSet(ui.renpyLogs,ui.renpyLogText);iaSendMessage.Call(ui.renpyLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.renpyLogs,0x00B7,0,0)}
}
func iaRefreshRenpy(ui *iaUI){
 for _,h:=range []uintptr{ui.renpyBrowse,ui.renpyInstall,ui.renpyRecover,ui.renpyCheck}{
  if h==0{continue};v:=uintptr(0)
  if ui.renpyActive&&!ui.busy&&(h==ui.renpyBrowse||ui.renpyFile!=""){v=1}
  iaEnableWindow.Call(h,v);iaInvalidateRect.Call(h,0,1)
 }
}
func iaRefreshEngineMenu(ui *iaUI) {
    for _,handle:=range []uintptr{ui.siglusBtn,ui.visualNovelBtn,ui.bgiBtn,ui.softpalBtn,ui.catBtn,ui.qlieBtn,ui.magesBtn,ui.realliveBtn,ui.tyranoBtn,ui.nexasBtn,ui.renpyBtn,ui.rpgBtn,ui.webBtn,ui.godotBtn,ui.unityRABtn,ui.flashBtn,ui.srpgBtn,ui.moreEnginesBtn}{
        if handle==0{continue}
        iaShowWindow.Call(handle,5)
        iaInvalidateRect.Call(handle,0,1)
    }
    if ui.moreEnginesBtn!=0{
        iaEnableWindow.Call(ui.moreEnginesBtn,0)
        iaInvalidateRect.Call(ui.moreEnginesBtn,0,1)
    }
}

func iaSwitchRenpy(ui *iaUI){iaSwitchProgram(ui,0)}
func iaSwitchProgram(ui *iaUI,section int){
    if ui.busy||section<0||section>=len(iaEngineMenuLabels){return}
    ui.renpyActive=section==0
    ui.webActive=section==2
    ui.godotActive=section==3
    ui.unityRAActive=section==4
    ui.flashActive=section==5
    ui.srpgActive=section==6
    ui.siglusActive=section==7
    ui.visualNovelActive=section==8
    ui.bgiActive=section==9
    ui.softpalActive=section==10
    ui.catActive=section==11
    ui.qlieActive=section==12
    ui.magesActive=section==13
    ui.realliveActive=section==14
    ui.tyranoActive=section==15
    ui.nexasActive=section==16
    show:=func(h uintptr,visible bool){
        if h==0{return}
        v:=uintptr(0)
        if visible{v=5}
        iaShowWindow.Call(h,v)
    }
    for _,h:=range []uintptr{ui.infoLabel,ui.input,ui.browse,ui.install,ui.cloneBtn,ui.jsonBtn,ui.logs,ui.statusLabel,ui.recoverBtn}{show(h,section==1)}
    for _,h:=range []uintptr{ui.webInfo,ui.webInput,ui.webBrowse,ui.webInstall,ui.webLogs,ui.webStatus}{show(h,section==2)}
    for _,h:=range []uintptr{ui.renpyInfo,ui.renpyInput,ui.renpyBrowse,ui.renpyInstall,ui.renpyRecover,ui.renpyCheck,ui.renpyLogs,ui.renpyStatus}{show(h,section==0)}
    for _,h:=range []uintptr{ui.godotInfo,ui.godotInput,ui.godotBrowse,ui.godotInstall,ui.godotRecover,ui.godotCheck,ui.godotLogs,ui.godotStatus}{show(h,section==3)}
    for _,h:=range []uintptr{ui.unityRAInfo,ui.unityRAInput,ui.unityRABrowse,ui.unityRAInstall,ui.unityRACheck,ui.unityRALogs,ui.unityRAStatus,ui.unityRARecover}{show(h,section==4)}
    for _,h:=range []uintptr{ui.flashInfo,ui.flashInput,ui.flashBrowse,ui.flashInstall,ui.flashCheck,ui.flashLogs,ui.flashStatus,ui.flashRestore}{show(h,section==5)}
    for _,h:=range []uintptr{ui.srpgInfo,ui.srpgInput,ui.srpgBrowse,ui.srpgInstall,ui.srpgCheck,ui.srpgLogs,ui.srpgStatus,ui.srpgRestore}{show(h,section==6)}
    for _,h:=range []uintptr{ui.siglusInfo,ui.siglusInput,ui.siglusBrowse,ui.siglusInstall,ui.siglusStatusBtn,ui.siglusRestore,ui.siglusLogs,ui.siglusStatus}{show(h,section==7)}
    for _,h:=range []uintptr{ui.visualNovelInfo,ui.visualNovelInput,ui.visualNovelBrowse,ui.visualNovelInstall,ui.visualNovelCheck,ui.visualNovelRestore,ui.visualNovelLogs,ui.visualNovelStatus}{show(h,section==8)}
    for _,h:=range []uintptr{ui.bgiInfo,ui.bgiInput,ui.bgiBrowse,ui.bgiInstall,ui.bgiCheck,ui.bgiRestore,ui.bgiLogs,ui.bgiStatus}{show(h,section==9)}
    for _,h:=range []uintptr{ui.softpalInfo,ui.softpalInput,ui.softpalBrowse,ui.softpalInstall,ui.softpalCheck,ui.softpalRestore,ui.softpalLogs,ui.softpalStatus}{show(h,section==10)}
    for _,h:=range []uintptr{ui.catInfo,ui.catInput,ui.catBrowse,ui.catInstall,ui.catCheck,ui.catRestore,ui.catLogs,ui.catStatus}{show(h,section==11)}
    for _,h:=range []uintptr{ui.qlieInfo,ui.qlieInput,ui.qlieBrowse,ui.qlieInstall,ui.qlieCheck,ui.qlieLogs,ui.qlieStatus}{show(h,section==12)}
    for _,h:=range []uintptr{ui.magesInfo,ui.magesInput,ui.magesBrowse,ui.magesInstall,ui.magesCheck,ui.magesLogs,ui.magesStatus}{show(h,section==13)}
    for _,h:=range []uintptr{ui.realliveInfo,ui.realliveInput,ui.realliveBrowse,ui.realliveInstall,ui.realliveCheck,ui.realliveLogs,ui.realliveStatus}{show(h,section==14)}
    for _,h:=range []uintptr{ui.tyranoInfo,ui.tyranoInput,ui.tyranoBrowse,ui.tyranoInstall,ui.tyranoCheck,ui.tyranoLogs,ui.tyranoStatus}{show(h,section==15)}
    for _,h:=range []uintptr{ui.nexasInfo,ui.nexasInput,ui.nexasBrowse,ui.nexasInstall,ui.nexasCheck,ui.nexasLogs,ui.nexasStatus}{show(h,section==16)}
    if ui.sectionLabel!=0{iaSet(ui.sectionLabel,iaEngineSectionName(section))}
    iaRefreshEngineMenu(ui)
    iaRefreshRPGActions(ui)
    iaRefreshWebActions(ui)
    iaRefreshRenpy(ui)
    iaRefreshGodot(ui)
    iaRefreshUnityRA(ui)
    iaRefreshFlash(ui)
    iaRefreshSRPG(ui)
    iaRefreshSiglus(ui)
    iaRefreshVisualNovel(ui)
    iaRefreshBGI(ui)
    iaRefreshSoftpal(ui)
    iaRefreshCat(ui)
    iaRefreshQLIE(ui)
    iaRefreshMAGES(ui)
    iaRefreshREALLIVE(ui)
    iaRefreshTYRANO(ui)
    iaRefreshNEXAS(ui)
    for _,h:=range []uintptr{ui.siglusBtn,ui.visualNovelBtn,ui.bgiBtn,ui.softpalBtn,ui.catBtn,ui.qlieBtn,ui.magesBtn,ui.realliveBtn,ui.tyranoBtn,ui.nexasBtn,ui.renpyBtn,ui.rpgBtn,ui.webBtn,ui.godotBtn,ui.unityRABtn,ui.flashBtn,ui.srpgBtn,ui.moreEnginesBtn,ui.hwnd}{
        if h!=0{iaInvalidateRect.Call(h,0,1)}
    }
}

func iaRenpySelect(ui *iaUI){
 p,e:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona el EXE de una COPIA cerrada de Ren'Py")
 if e!=nil{iaRenpyLog(ui,"[IA_RENPY_SELECTOR_ERROR]");return};if p==""{return}
 ui.renpyFile="";iaSet(ui.renpyInput,"");defer iaRefreshRenpy(ui)
 d,e:=detectRenpy(p);if e!=nil{iaRenpyLog(ui,"["+iaSafeInstallCode(e.Error())+"]");iaSet(ui.renpyStatus,"No se reconoce un juego Ren'Py compatible.");return}
 ui.renpyFile=p;iaSet(ui.renpyInput,p);iaRenpyLog(ui,d.summary());iaSet(ui.renpyStatus,"Juego detectado; cierra el juego antes de instalar.")
}
func iaStartRenpy(ui *iaUI,restore bool){
 if !ui.renpyActive||ui.busy||ui.renpyFile==""{return}
 question:="Se instalará el complemento Ren'Py en esta copia cerrada. No se iniciará el juego. Abre después su EXE original; el perfil moderno muestra el progreso dentro del juego y F10 abre el diagnóstico. ¿Continuar?"
 if restore{question="Se desactivará el complemento Ren'Py propio. Se conserva la memoria y se guardan sus archivos fuera de game/. Cierra el juego. ¿Continuar?"}
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · Ren'Py"))),0x24|0x100)
 if yes!=6{return}
 ui.busy=true;iaRefreshRenpy(ui);iaSet(ui.renpyStatus,"Verificando archivos...")
 p:=ui.renpyFile
 go func(){
  result:="IA_RENPY_FALLO"
  defer func(){if recover()!=nil{result="IA_RENPY_FALLO"};ui.mu.Lock();ui.renpyResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMRenpyDone,0,0)}()
  var e error
  if restore{e=renpyRecover(p);if e==nil{result="IA_RENPY_RESTAURADO"}}else{
   var source string;source,e=os.Executable()
   if e==nil{var pkg *packageReader;pkg,e=readPackage(source);if e==nil{defer pkg.Close();e=renpyInstall(p,pkg)}}
   if e==nil{result="IA_RENPY_INSTALADO"}
  }
  if e!=nil{result=iaSafeInstallCode(renpyStageError("OPERACION",e).Error())}
 }()
}
func iaRenpyFinish(ui *iaUI){
 ui.mu.Lock();s:=ui.renpyResult;ui.renpyResult="";ui.mu.Unlock();ui.busy=false;iaRefreshRenpy(ui)
 iaRenpyLog(ui,"["+s+"]")
 switch s{
 case "IA_RENPY_INSTALADO":iaSet(ui.renpyStatus,"Instalación completa. Abre el EXE original del juego.")
 case "IA_RENPY_RESTAURADO":iaSet(ui.renpyStatus,"Complemento desactivado. Partidas y memoria conservadas.")
 case "IA_RENPY_VERSION_ANTERIOR_RESTAURAR":iaSet(ui.renpyStatus,"Cierra el juego, pulsa Restaurar Ren'Py y vuelve a instalar.")
 case "IA_RENPY_COPIAR_MOTOR_OS_5","IA_RENPY_CREAR_DESTINO_MOTOR_OS_5","IA_RENPY_CREAR_CARPETA_MOTOR_OS_5","IA_RENPY_COPIAR_MOTOR_OS_32","IA_RENPY_COPIAR_MOTOR_OS_33":iaSet(ui.renpyStatus,"Windows bloquea la escritura. Etapa verificada conservada; no se activó el complemento.")
 default:iaSet(ui.renpyStatus,"Operación detenida. Revisa el diagnóstico; no fuerces cambios.")
 }
}
func iaRenpyStatus(ui *iaUI){
 if ui.renpyFile==""{return};s,e:=renpyStatusText(ui.renpyFile)
 if e!=nil{iaRenpyLog(ui,"["+iaSafeInstallCode(e.Error())+"]");return}
 iaRenpyLog(ui,"[IA_RENPY_ESTADO] "+s);iaSet(ui.renpyStatus,s)
}


func iaRenpyTick(ui *iaUI){
 if !ui.renpyActive||ui.renpyFile==""{return}
 side:=filepath.Join(filepath.Dir(ui.renpyFile),renpySide)
 if p,ok:=renpyReadProgress(side);ok&&!ui.busy{iaSet(ui.renpyStatus,renpyProgressLine(p))}
}

