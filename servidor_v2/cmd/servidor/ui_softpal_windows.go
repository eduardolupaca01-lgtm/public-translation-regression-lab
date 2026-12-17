//go:build windows

package main

import (
    "encoding/json"
    "fmt"
    "os"
    "path/filepath"
    "strconv"
    "unsafe"
)

func iaCreateSoftpalControls(ui *iaUI) {
    h:=ui.hwnd
    ui.softpalInfo=iaControl(h,"STATIC","1. Selecciona el EXE principal de un juego SoftPAL cerrado:",0,230,187,780,34,0)
    ui.softpalInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
    ui.softpalBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdSoftpalBrowse)
    ui.softpalInstall=iaControl(h,"BUTTON","INSTALAR IA TRADUCTORA",0,230,302,375,59,iaCmdSoftpalInstall)
    ui.softpalCheck=iaControl(h,"BUTTON","Estado / Diagnóstico",0,617,302,395,59,iaCmdSoftpalStatus)
    ui.softpalLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
    ui.softpalStatus=iaControl(h,"STATIC","Motor 11 · SoftPAL · traducción OPUS dentro del juego",0,230,664,773,39,0)
    ui.softpalRestore=iaControl(h,"BUTTON","Restaurar SoftPAL",0,501,710,274,36,iaCmdSoftpalRestore)
    iaUser32.NewProc("SetTimer").Call(h,0x5350,1000,0)
    iaSoftpalLog(ui,"[IA_SOFTPAL] Motor 11 · OPUS en español · instalación reversible. El texto se prepara antes de jugar y aparece en los cuadros propios de SoftPAL; F10 abre el diagnóstico.")
    iaRefreshSoftpal(ui)
}
func iaSoftpalLog(ui *iaUI,line string) {
    if ui.softpalLogText!=""{ui.softpalLogText+="\r\n"}
    ui.softpalLogText+=line
    if ui.softpalLogs!=0 {
        iaSet(ui.softpalLogs,ui.softpalLogText)
        iaSendMessage.Call(ui.softpalLogs,0x00B1,^uintptr(0),^uintptr(0))
        iaSendMessage.Call(ui.softpalLogs,0x00B7,0,0)
    }
}
func iaRefreshSoftpal(ui *iaUI) {
    if ui==nil{return}
    enabled:=ui.softpalActive&&!ui.busy
    for _,item:=range []struct{h uintptr;ready bool}{
        {ui.softpalBrowse,true},{ui.softpalCheck,ui.softpalFile!=""},
        {ui.softpalInstall,ui.softpalFile!=""&&ui.softpalReady},
        {ui.softpalRestore,ui.softpalFile!=""&&ui.softpalInstalled},
    }{
        if item.h==0{continue}
        v:=uintptr(0)
        if enabled&&item.ready{v=1}
        iaEnableWindow.Call(item.h,v)
        iaInvalidateRect.Call(item.h,0,1)
    }
}
func iaSoftpalUpdateState(ui *iaUI) {
    ui.softpalReady=false
    ui.softpalInstalled=false
    if ui.softpalFile==""{return}
    root:=filepath.Dir(ui.softpalFile)
    if rc,e:=softpalReadReceipt(root);e==nil&&(rc.State=="installed"||rc.State=="prepared"||rc.State=="restoring"){
        ui.softpalInstalled=true
        return
    }
    p,e:=detectSoftpal(ui.softpalFile)
    if e!=nil||p.Source!="loose"{return}
    original,script,table,e:=softpalReadSource(p.Root)
    if e!=nil{return}
    plan,e:=softpalPlanRelocation(original,script,table)
    if e==nil&&len(plan.Entries)>0{ui.softpalReady=true}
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
    ui.softpalReady=false
    ui.softpalInstalled=false
    iaSet(ui.softpalInput,"")
    profile,err:=detectSoftpal(path)
    if err!=nil{
        iaSoftpalLog(ui,"["+iaSafeInstallCode(err.Error())+"] No se ha modificado ningún archivo.")
        iaSet(ui.softpalStatus,"SoftPAL no reconocido o recursos incompletos.")
        iaRefreshSoftpal(ui)
        return
    }
    ui.softpalFile=profile.Executable
    iaSet(ui.softpalInput,path)
    iaSoftpalLog(ui,"[IA_SOFTPAL_DETECTADO] "+profile.summary())
    iaSoftpalUpdateState(ui)
    if ui.softpalInstalled{
        iaSet(ui.softpalStatus,"SoftPAL instalado. Abre SoftPAL IA.exe; F10 muestra el estado.")
    }else if ui.softpalReady{
        iaSet(ui.softpalStatus,"Escenario comprobado. Listo para preparar español con OPUS.")
    }else{
        iaSet(ui.softpalStatus,"Perfil detectado; todavía no hay pareja de escenarios reubicable.")
    }
    iaRefreshSoftpal(ui)
}
func iaSoftpalStatus(ui *iaUI){
    if ui==nil||!ui.softpalActive||ui.softpalFile==""{return}
    root:=filepath.Dir(ui.softpalFile)
    if s,e:=softpalInspect(root);e==nil{
        iaSoftpalLog(ui,"[IA_SOFTPAL_ESTADO] "+s)
        iaSet(ui.softpalStatus,s)
        ui.softpalInstalled=true
        ui.softpalReady=false
        iaRefreshSoftpal(ui)
        return
    }
    profile,err:=detectSoftpal(ui.softpalFile)
    if err!=nil{
        iaSoftpalLog(ui,"["+iaSafeInstallCode(err.Error())+"]")
        iaSet(ui.softpalStatus,"El juego cambió o sus recursos no están disponibles.")
        return
    }
    iaSoftpalLog(ui,fmt.Sprintf("[IA_SOFTPAL_RECURSOS] %s | PAL=%s | cabecera=%s | POINT=%s",
        profile.summary(),filepath.Base(profile.Library),profile.TextMarker,profile.PointSHA256[:12]))
    iaSet(ui.softpalStatus,"Reconocimiento completo. Revisa los permisos para instalar.")
}
func iaSoftpalBegin(ui *iaUI,restore bool){
    if ui==nil||!ui.softpalActive||ui.busy||ui.softpalFile==""{return}
    if restore&&!ui.softpalInstalled{return}
    if !restore&&!ui.softpalReady{return}
    text:="Se preparará el español con OPUS dentro de esta COPIA del juego. Los escenarios se publicarán solo después de validar índices, marcadores y respaldos. Puede tardar porque hay miles de frases. ¿Continuar?"
    if restore{
        text="Se restaurarán los dos archivos anteriores guardados con SHA-256. La memoria SQLite y las partidas permanecerán intactas. Cierra el juego antes de restaurar. ¿Continuar?"
    }
    ok,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,
        uintptr(unsafe.Pointer(iaUTF16(text))),
        uintptr(unsafe.Pointer(iaUTF16("Servidor · SoftPAL"))),0x24|0x100)
    if ok!=6{return}
    ui.busy=true
    ui.softpalProgress=""
    iaRefreshSoftpal(ui)
    iaSet(ui.softpalStatus,"Preparando el motor OPUS dentro de la carpeta del juego...")
    game:=ui.softpalFile
    go func(){
        result:="IA_SOFTPAL_OPERACION_FALLO"
        defer func(){
            if recover()!=nil{result="IA_SOFTPAL_OPERACION_FALLO"}
            ui.mu.Lock()
            ui.softpalResult=result
            ui.mu.Unlock()
            iaPostMessage.Call(ui.hwnd,iaWMSoftpalDone,0,0)
        }()
        var err error
        if restore{
            err=softpalRestore(filepath.Dir(game))
            if err==nil{result="IA_SOFTPAL_RESTAURADO"}
        }else{
            var path string
            path,err=os.Executable()
            if err==nil{
                var pkg *packageReader
                pkg,err=readPackage(path)
                if err==nil{
                    defer pkg.Close()
                    err=softpalInstallPackage(game,pkg)
                }
            }
            if err==nil{result="IA_SOFTPAL_INSTALADO"}
        }
        if err!=nil{result=iaSafeInstallCode(err.Error())}
    }()
}
func iaSoftpalFinish(ui *iaUI){
    ui.mu.Lock()
    result:=ui.softpalResult
    ui.softpalResult=""
    ui.mu.Unlock()
    ui.busy=false
    iaSoftpalUpdateState(ui)
    iaRefreshSoftpal(ui)
    iaSoftpalLog(ui,"["+result+"]")
    switch result{
    case "IA_SOFTPAL_INSTALADO":
        if s,e:=softpalInspect(filepath.Dir(ui.softpalFile));e==nil {
            iaSoftpalLog(ui,"[IA_SOFTPAL_COMPLETO] "+s)
        }
        iaSet(ui.softpalStatus,"Instalado. Abre SoftPAL IA.exe en la misma carpeta del juego. F10: estado.")
    case "IA_SOFTPAL_RESTAURADO":
        iaSet(ui.softpalStatus,"Original restaurado. Memoria y partidas conservadas.")
    default:
        iaSet(ui.softpalStatus,"Operación detenida. Revisa el código y restaura si hay una operación incompleta.")
    }
}
func iaSoftpalTick(ui *iaUI){
    if ui==nil||!ui.softpalActive||!ui.busy||ui.softpalFile==""{return}
    p:=filepath.Join(filepath.Dir(ui.softpalFile),filepath.FromSlash(softpalSideRelative),"batch","progress.json")
    raw,e:=visualNovelRegularNoLink(p,4096)
    if e!=nil{return}
    var data struct{
        Schema string `json:"schema"`
        Scanned int `json:"scanned"`
        Total int `json:"total"`
        Translated int `json:"translated"`
        Skipped int `json:"skipped"`
    }
    if json.Unmarshal(raw,&data)!=nil||data.Schema!="ia-softpal-progress-v1"||
        data.Scanned<0||data.Total<1||data.Scanned>data.Total{return}
    text:="SoftPAL · OPUS: "+strconv.Itoa(data.Scanned)+"/"+strconv.Itoa(data.Total)+
        " · español: "+strconv.Itoa(data.Translated)+" · sin cambio: "+strconv.Itoa(data.Skipped)
    if text!=ui.softpalProgress{
        ui.softpalProgress=text
        iaSet(ui.softpalStatus,text)
    }
}
