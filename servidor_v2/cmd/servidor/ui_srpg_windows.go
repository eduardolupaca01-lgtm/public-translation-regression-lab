//go:build windows

package main

import ("unsafe"; srpgra "servidor-v2/srpg_ra")

const(
    iaCmdSRPGBrowse=140
    iaCmdSRPGInstall=141
    iaCmdSRPGStatus=142
    iaCmdSRPGRestore=143
    iaWMSRPGDone=0x800A
)
func iaIsSRPGButton(id int)bool{return id>=iaCmdSRPGBrowse&&id<=iaCmdSRPGRestore}
func iaCreateSRPGControls(u *iaUI){
    h:=u.hwnd
    u.srpgInfo=iaControl(h,"STATIC","1. Selecciona el EXE de una copia cerrada de SRPG Studio:",0,230,187,780,34,0)
    u.srpgInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
    u.srpgBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdSRPGBrowse)
    u.srpgInstall=iaControl(h,"BUTTON","2. INSTALAR TRADUCTOR",0,230,302,326,59,iaCmdSRPGInstall)
    u.srpgCheck=iaControl(h,"BUTTON","Estado IA Traductora",0,566,302,446,59,iaCmdSRPGStatus)
    u.srpgLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
    u.srpgStatus=iaControl(h,"STATIC","SRPG RA03 experimental. Selecciona una copia cerrada.",0,230,664,773,39,0)
    u.srpgRestore=iaControl(h,"BUTTON","Restaurar SRPG",0,501,710,274,36,iaCmdSRPGRestore)
    iaSRPGLog(u,"[SRPG_RA03] Motor independiente. SDTS 1209: dialogos, elecciones y datos nativos. Sin segundo juego. Abrir Jugar SRPG con IA.exe. OPUS local y restauracion verificada.")
}
func iaSRPGLog(u *iaUI,line string){
    if u.srpgLogText!=""{u.srpgLogText+="\r\n"};u.srpgLogText+=line
    if len(u.srpgLogText)>60000{u.srpgLogText=u.srpgLogText[len(u.srpgLogText)-60000:]}
    iaSet(u.srpgLogs,u.srpgLogText)
}
func iaRefreshSRPG(u *iaUI){
    for _,h:=range []uintptr{u.srpgBrowse,u.srpgInstall,u.srpgCheck,u.srpgRestore}{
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
        message:="Instalar SRPG RA03 experimental en una copia cerrada. Se modifica solo el texto nativo de data.dts con respaldo reversible. No se duplica el juego. Cierra todas las sesiones. Si existe RA02, se conserva su partida y se retira su copia verificada."
        if action=="restore"{message="Cierra el juego. Se restaura data.dts original o se retira el complemento; memoria y partidas se conservan."}
        yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(u.hwnd,uintptr(unsafe.Pointer(iaUTF16(message))),uintptr(unsafe.Pointer(iaUTF16("Servidor · SRPG"))),0x124)
        if yes!=6{return}
    }
    selected:=u.srpgFile;u.busy=true;iaRefreshSRPG(u);iaSet(u.srpgStatus,"Verificando SRPG...")
    if action=="install"{iaUser32.NewProc("SetTimer").Call(u.hwnd,0x5352,1000,0)}
    go func(){
        result:="[SRPG_INTERNAL_ERROR]"
        defer func(){
            if recover()!=nil{result="[SRPG_INTERNAL_ERROR]"}
            u.mu.Lock();u.srpgResult=result;u.mu.Unlock();iaPostMessage.Call(u.hwnd,iaWMSRPGDone,0,0)
        }()
        s,e:=srpgCommand(action,selected,"");if e!=nil{result="["+e.Error()+"]"}else{result=s}
    }()
}
func iaSRPGTick(u *iaUI){
    if !u.busy||!u.srpgActive{return}
    if s:=srpgra.InPlaceProgress(u.srpgFile);s!=""{iaSet(u.srpgStatus,s)}
}
func iaSRPGFinish(u *iaUI){
    iaUser32.NewProc("KillTimer").Call(u.hwnd,0x5352)
    u.mu.Lock();s:=u.srpgResult;u.srpgResult="";u.mu.Unlock()
    u.busy=false;iaSRPGLog(u,s);iaSet(u.srpgStatus,"Consulta Estado. Para jugar: Jugar SRPG con IA.exe.");iaRefreshSRPG(u)
}
