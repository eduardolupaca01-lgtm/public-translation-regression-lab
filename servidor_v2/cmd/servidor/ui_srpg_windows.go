//go:build windows

package main

import "unsafe"

const(
    iaCmdSRPGBrowse=140
    iaCmdSRPGInstall=141
    iaCmdSRPGStatus=142
    iaCmdSRPGRestore=143
    iaCmdSRPGPlay=144
    iaCmdSRPGNow=145
    iaWMSRPGDone=0x800A
)
func iaIsSRPGButton(id int)bool{return id>=iaCmdSRPGBrowse&&id<=iaCmdSRPGNow}
func iaCreateSRPGControls(u *iaUI){
    h:=u.hwnd
    u.srpgInfo=iaControl(h,"STATIC","1. Selecciona el EXE de una copia cerrada de SRPG Studio:",0,230,187,780,34,0)
    u.srpgInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
    u.srpgBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdSRPGBrowse)
    u.srpgInstall=iaControl(h,"BUTTON","2. INSTALAR TRADUCTOR",0,230,302,326,59,iaCmdSRPGInstall)
    u.srpgCheck=iaControl(h,"BUTTON","Estado IA Traductora",0,566,302,446,59,iaCmdSRPGStatus)
    u.srpgPlay=iaControl(h,"BUTTON","Preparar y jugar (25 s)",0,230,371,380,35,iaCmdSRPGPlay)
    u.srpgNow=iaControl(h,"BUTTON","Jugar sin espera",0,622,371,390,35,iaCmdSRPGNow)
    u.srpgLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
    u.srpgStatus=iaControl(h,"STATIC","SRPG RA01 experimental. Requiere scripts y JSON accesibles.",0,230,664,773,39,0)
    u.srpgRestore=iaControl(h,"BUTTON","Restaurar SRPG",0,501,710,274,36,iaCmdSRPGRestore)
    iaSRPGLog(u,"[SRPG_RA01] Motor independiente. Cache local OPUS para exportaciones JSON y dibujo nativo compatible. No se modifica data.dts. Cobertura y ejecucion real pendientes.")
}
func iaSRPGLog(u *iaUI,line string){
    if u.srpgLogText!=""{u.srpgLogText+="\r\n"};u.srpgLogText+=line
    if len(u.srpgLogText)>60000{u.srpgLogText=u.srpgLogText[len(u.srpgLogText)-60000:]}
    iaSet(u.srpgLogs,u.srpgLogText)
}
func iaRefreshSRPG(u *iaUI){
    for _,h:=range []uintptr{u.srpgBrowse,u.srpgInstall,u.srpgCheck,u.srpgRestore,u.srpgPlay,u.srpgNow}{
        v:=uintptr(0);if u.srpgActive&&!u.busy&&(h==u.srpgBrowse||u.srpgFile!=""){v=1};iaEnableWindow.Call(h,v);iaInvalidateRect.Call(h,0,1)
    }
}
func iaSRPGSelect(u *iaUI){
    if u.busy||!u.srpgActive{return}
    p,e:=iaChooseFile(u.hwnd,iaExeFilterUTF16(),"Selecciona una copia CERRADA de SRPG Studio")
    if e!=nil{iaSRPGLog(u,"[SRPG_SELECTOR_ERROR]");return};if p==""{return}
    u.srpgFile=p;u.srpgLogText="";iaSet(u.srpgInput,p);iaSRPGAction(u,"status")
}
func iaSRPGAction(u *iaUI,action string){
    if u.busy||!u.srpgActive||u.srpgFile==""{return}
    if action=="install"||action=="restore"{
        message:="Instalar SRPG RA01 experimental en una copia cerrada. Solo se agrega un plugin propio, cache y modelos; no se modifica data.dts."
        if action=="restore"{message="Cierra el juego. Se desactiva el plugin propio y se conserva la memoria."}
        yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(u.hwnd,uintptr(unsafe.Pointer(iaUTF16(message))),uintptr(unsafe.Pointer(iaUTF16("Servidor · SRPG"))),0x124)
        if yes!=6{return}
    }
    selected:=u.srpgFile;u.busy=true;iaRefreshSRPG(u);iaSet(u.srpgStatus,"Verificando SRPG...")
    go func(){
        result:="[SRPG_INTERNAL_ERROR]"
        defer func(){
            if recover()!=nil{result="[SRPG_INTERNAL_ERROR]"}
            u.mu.Lock();u.srpgResult=result;u.mu.Unlock();iaPostMessage.Call(u.hwnd,iaWMSRPGDone,0,0)
        }()
        s,e:=srpgCommand(action,selected,"");if e!=nil{result="["+e.Error()+"]"}else{result=s}
    }()
}
func iaSRPGFinish(u *iaUI){
    u.mu.Lock();s:=u.srpgResult;u.srpgResult="";u.mu.Unlock()
    u.busy=false;iaSRPGLog(u,s);iaSet(u.srpgStatus,"Consulta Estado IA Traductora. Preparar y jugar desde Servidor.");iaRefreshSRPG(u)
}
