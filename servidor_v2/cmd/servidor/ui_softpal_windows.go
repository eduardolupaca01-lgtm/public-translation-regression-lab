//go:build windows

package main

import (
    "fmt"
    "os"
    "path/filepath"
    "encoding/json"
    "strings"
    "time"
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
    iaSoftpalLog(ui,"[IA_SOFTPAL] Motor 11. Instala IA Traductora sin esperar miles de traducciones. SoftPAL IA.exe conserva los archivos originales y sustituye el diálogo en la llamada nativa de dibujo (draw-call-v2.2). F10 muestra el diagnóstico.")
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
    if rc,e:=softpalReadReceipt(root);e==nil&&(rc.State=="ready"||rc.State=="installed"||rc.State=="prepared"||rc.State=="restoring"){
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
        iaSet(ui.softpalStatus,"SoftPAL instalado. Abre SoftPAL IA.exe para jugar; F10: diagnóstico OPUS.")
    }else if ui.softpalReady{
        iaSet(ui.softpalStatus,"Juego reconocido. Listo para instalar IA Traductora.")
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
        if ui.softpalLogs!=0{iaSet(ui.softpalLogs,iaSoftpalCopyReport(ui))}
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
    text:="Se instalará IA Traductora y su lanzador en esta copia cerrada. SoftPAL IA.exe prepara el primer lote durante un máximo de 45 segundos si no hay traducciones aplicables; después OPUS continúa mientras juegas. Las frases nuevas se publican al cerrar normalmente. ¿Instalar?"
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
    iaSet(ui.softpalStatus,"Instalando IA Traductora y el lanzador SoftPAL IA.exe...")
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
        iaSet(ui.softpalStatus,"Instalación completa. Abre SoftPAL IA.exe para jugar; F10: diagnóstico.")
    case "IA_SOFTPAL_RESTAURADO":
        iaSet(ui.softpalStatus,"Original restaurado. Memoria y partidas conservadas.")
    default:
        iaSet(ui.softpalStatus,"Operación detenida. Revisa el código y restaura si hay una operación incompleta.")
    }
}

func iaSoftpalCopyReport(ui *iaUI)string{
    if ui==nil{return "[IA_SOFTPAL_DIAGNOSTICO_NO_DISPONIBLE]"}
    var report []string
    seen:=map[string]bool{}
    // Build a fresh snapshot; never copy an older appended diagnostic block.
    for _,line:=range strings.Split(strings.ReplaceAll(ui.softpalLogText,"\r\n","\n"),"\n"){
        line=strings.TrimSpace(line)
        if line==""||seen[line]{continue}
        structured:=false
        for _,prefix:=range []string{"LECTURA_NATIVA","RECIBO","LIVE","TRABAJADOR","CACHE_PREARRANQUE","CACHE_RESULTADO","PROGRESO","SESION_JUEGO","ULTIMO_CIERRE_ANORMAL"}{
            if strings.HasPrefix(line,"[IA_SOFTPAL_"+prefix+"]"){structured=true;break}
        }
        if structured{continue}
        seen[line]=true
        report=append(report,line)
    }
    if ui.softpalFile==""{
        return strings.Join(report,"\r\n")
    }
    root:=filepath.Dir(ui.softpalFile)
    report=append(report,softpalNativeReport(root))
    if rc,e:=softpalReadReceipt(root);e==nil{
        report=append(report,fmt.Sprintf("[IA_SOFTPAL_RECIBO] Estado=%s · Aplicadas=%d · Pendientes=%d · Memoria=IA Traductora/.local/SoftPAL/cache/translation-memory-v2.sqlite3",rc.State,rc.Translated,rc.Skipped))
    }
    batch:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"batch")
    for _,item:=range []struct{file,code string}{
        {"live.status.json","IA_SOFTPAL_LIVE"},
        {"worker.status","IA_SOFTPAL_TRABAJADOR"},
        {"cache.status","IA_SOFTPAL_CACHE_PREARRANQUE"},
        {"cache.result.json","IA_SOFTPAL_CACHE_RESULTADO"},
        {"progress.json","IA_SOFTPAL_PROGRESO"},
        {"game.session.json","IA_SOFTPAL_SESION_JUEGO"},
        {"game.last-error.json","IA_SOFTPAL_ULTIMO_CIERRE_ANORMAL"},
    }{
        path:=filepath.Join(batch,item.file)
        data,e:=visualNovelRegularNoLink(path,4096)
        if e!=nil{continue}
        if !json.Valid(data){
            report=append(report,"["+item.code+"_NO_VALIDO]")
            continue
        }
        var payload map[string]any
        maxFields:=16
        if item.file=="live.status.json"{maxFields=17}
        if json.Unmarshal(data,&payload)!=nil||len(payload)>maxFields{
            report=append(report,"["+item.code+"_NO_VALIDO]")
            continue
        }
        report=append(report,"["+item.code+"] "+strings.TrimSpace(string(data)))
    }
    return strings.Join(report,"\r\n")
}

func iaSoftpalCopyCurrentDiagnostic(ui *iaUI,hwnd uintptr)error{
    report:=iaSoftpalCopyReport(ui)
    if ui!=nil&&ui.softpalLogs!=0{iaSet(ui.softpalLogs,report)}
    // Clipboard managers may briefly lock Windows' clipboard. Retry the same
    // immutable, current snapshot; don't append to previously copied text.
    var err error
    for attempt:=0;attempt<4;attempt++{
        err=iaCopyDiagnostics(hwnd,report)
        if err==nil{return nil}
        if err.Error()!="IA_PORTAPAPELES_OCUPADO"{break}
        time.Sleep(40*time.Millisecond)
    }
    return err
}
