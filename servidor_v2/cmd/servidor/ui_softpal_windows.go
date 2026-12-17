//go:build windows

package main

import (
    "fmt"
    "path/filepath"
)

// SoftPAL is an independent eleventh engine page. Do not enable installation
// until the scenario + TEXT.DAT relocation, OPUS worker, ownership journal and
// in-game F10 bridge have their own verified transaction tests.
func iaCreateSoftpalControls(ui *iaUI) {
    h:=ui.hwnd
    ui.softpalInfo=iaControl(h,"STATIC","1. Selecciona el EXE principal de un juego SoftPAL cerrado:",0,230,187,780,34,0)
    ui.softpalInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
    ui.softpalBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdSoftpalBrowse)
    ui.softpalInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdSoftpalInstall)
    ui.softpalCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdSoftpalStatus)
    ui.softpalLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
    ui.softpalStatus=iaControl(h,"STATIC","Motor 11 · SoftPAL · comprobación sin modificar archivos",0,230,664,773,39,0)
    ui.softpalRestore=iaControl(h,"BUTTON","Restaurar SoftPAL",0,501,710,274,36,iaCmdSoftpalRestore)
    iaSoftpalLog(ui,"[IA_SOFTPAL] Motor 11: escaneo independiente. La instalación permanece bloqueada hasta validar la reconstrucción segura de script.src + TEXT.DAT y F10.")
    iaRefreshSoftpal(ui)
}

func iaSoftpalLog(ui *iaUI,line string) {
    if ui.softpalLogText!=""{ui.softpalLogText+="\r\n"}
    ui.softpalLogText+=line
    if ui.softpalLogs!=0{
        iaSet(ui.softpalLogs,ui.softpalLogText)
        iaSendMessage.Call(ui.softpalLogs,0x00B1,^uintptr(0),^uintptr(0))
        iaSendMessage.Call(ui.softpalLogs,0x00B7,0,0)
    }
}

func iaRefreshSoftpal(ui *iaUI) {
    if ui==nil{return}
    available:=ui.softpalActive&&!ui.busy
    for _,item:=range []struct{h uintptr;enabled bool}{
        {ui.softpalBrowse,available},
        {ui.softpalCheck,available&&ui.softpalFile!=""},
        {ui.softpalInstall,false},
        {ui.softpalRestore,false},
    }{
        if item.h==0{continue}
        v:=uintptr(0)
        if item.enabled{v=1}
        iaEnableWindow.Call(item.h,v)
        iaInvalidateRect.Call(item.h,0,1)
    }
}

func iaSoftpalSelect(ui *iaUI) {
    if ui==nil||!ui.softpalActive||ui.busy{return}
    path,err:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona el EXE principal de una COPIA de SoftPAL")
    if err!=nil {
        iaSoftpalLog(ui,"[IA_SOFTPAL_SELECTOR_ERROR] "+iaSafeInstallCode(err.Error()))
        return
    }
    if path==""{return}
    ui.softpalFile=""
    iaSet(ui.softpalInput,"")
    profile,err:=detectSoftpal(path)
    if err!=nil{
        iaSoftpalLog(ui,"["+iaSafeInstallCode(err.Error())+"] Sin cambios al videojuego.")
        iaSet(ui.softpalStatus,"No corresponde a un SoftPAL reconocido; verifica el EXE.")
        iaRefreshSoftpal(ui)
        return
    }
    ui.softpalFile=profile.Executable
    iaSet(ui.softpalInput,path)
    iaSoftpalLog(ui,"[IA_SOFTPAL_DETECTADO] "+profile.summary())
    iaSoftpalLog(ui,"[IA_SOFTPAL_INTEGRIDAD] script="+profile.ScriptSHA256+" TEXT="+profile.TextSHA256)
    iaSet(ui.softpalStatus,"SoftPAL detectado. Traducción y lanzador en validación; no se ha instalado nada.")
    iaRefreshSoftpal(ui)
}

func iaSoftpalStatus(ui *iaUI){
    if ui==nil||!ui.softpalActive||ui.softpalFile==""{return}
    profile,err:=detectSoftpal(ui.softpalFile)
    if err!=nil{
        iaSoftpalLog(ui,"["+iaSafeInstallCode(err.Error())+"]")
        iaSet(ui.softpalStatus,"El juego cambió o sus recursos no están disponibles.")
        return
    }
    iaSoftpalLog(ui,fmt.Sprintf("[IA_SOFTPAL_ESTADO] %s | PAL=%s | texto=%s | punto=%s",
        profile.summary(),filepath.Base(profile.Library),profile.TextMarker,profile.PointSHA256[:12]))
    iaSet(ui.softpalStatus,"Recursos reconocidos. No hay adaptador instalado ni F10 activo todavía.")
}
