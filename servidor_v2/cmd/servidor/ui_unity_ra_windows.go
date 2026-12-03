//go:build windows

package main

import (
 "context"
 "time"
 "servidor-v2/unity_ra"
)

const (
 iaCmdUnityRABrowse=119
 iaCmdUnityRAInstall=120
 iaCmdUnityRAStatus=121
 iaCmdUnityRARecover=122
 iaWMUnityRADone=0x8007
)

func iaCreateUnityRAControls(ui *iaUI){
 h:=ui.hwnd
 ui.unityRAInfo=iaControl(h,"STATIC","1. Selecciona el EXE de una copia cerrada del juego Unity:",0,230,187,780,34,0)
 ui.unityRAInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.unityRABrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdUnityRABrowse)
 ui.unityRAInstall=iaControl(h,"BUTTON","2. INSTALAR TRADUCTOR",iaWSDisabled,230,302,326,59,iaCmdUnityRAInstall)
 ui.unityRACheck=iaControl(h,"BUTTON","Estado IA Traductora",0,566,302,446,59,iaCmdUnityRAStatus)
 ui.unityRALogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.unityRAStatus=iaControl(h,"STATIC","Selecciona un juego Unity.",0,230,664,773,39,0)
 ui.unityRARecover=iaControl(h,"BUTTON","Restaurar Unity",iaWSDisabled,501,710,274,36,iaCmdUnityRARecover)
 iaUnityRALog(ui,"[UNITY_RA_LISTA] RA02: inspección e inventario de recursos. No instala adaptadores aún.")
}

func iaUnityRALog(ui *iaUI,s string){
 if ui.unityRALogText!="" {ui.unityRALogText+="\r\n"}
 ui.unityRALogText+=s
 if ui.unityRALogs!=0{iaSet(ui.unityRALogs,ui.unityRALogText);iaSendMessage.Call(ui.unityRALogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.unityRALogs,0x00B7,0,0)}
}

func iaRefreshUnityRA(ui *iaUI){
 for _,x:=range []struct{h uintptr;ready bool}{{ui.unityRABrowse,true},{ui.unityRACheck,ui.unityRAFile!=""},{ui.unityRAInstall,false},{ui.unityRARecover,false}}{
  if x.h==0{continue}
  v:=uintptr(0);if x.ready&&ui.unityRAActive&&!ui.busy{v=1}
  iaEnableWindow.Call(x.h,v);iaInvalidateRect.Call(x.h,0,1)
 }
}

func iaUnityRASelect(ui *iaUI){
 if ui.busy||!ui.unityRAActive{return}
 p,e:=iaChooseEXE(ui.hwnd)
 if e!=nil{iaUnityRALog(ui,"[UNITY_RA_SELECTOR_ERROR]");return}
 if p==""{return}
 ui.unityRAFile=p;ui.unityRALogText="";iaSet(ui.unityRAInput,p)
 iaUnityRAInspect(ui)
}

func iaUnityRAInspect(ui *iaUI){
 if ui.busy||!ui.unityRAActive||ui.unityRAFile==""{return}
 ui.busy=true;iaRefreshUnityRA(ui);iaSet(ui.unityRAStatus,"Inspeccionando EXE y recursos Unity...")
 selected:=ui.unityRAFile
 go func(){
  result:="[UNITY_RA_INSPECTION_FAILED] Error interno en la inspección; no se modificaron archivos."
  defer func(){if recover()!=nil{result="[UNITY_RA_INSPECTION_FAILED] Error interno; instalación bloqueada."};ui.mu.Lock();ui.unityRAResult=result;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMUnityRADone,0,0)}()
  r:=unityra.Inspect(selected);result=r.Summary()
  if r.State=="candidate-detected"{
   // The diagnostic budget is separate from the future in-game preparation.
   ctx,cancel:=context.WithTimeout(context.Background(),30*time.Second);defer cancel()
   inv:=unityra.ScanResources(ctx,selected);result+="\r\n"+inv.Summary()
  }
 }()
}

func iaUnityRAFinish(ui *iaUI){
 ui.mu.Lock();s:=ui.unityRAResult;ui.unityRAResult="";ui.mu.Unlock()
 ui.busy=false;iaUnityRALog(ui,s);iaSet(ui.unityRAStatus,"Inspección terminada. Estado de instalación: consulta diagnóstico.")
 iaRefreshUnityRA(ui)
}
