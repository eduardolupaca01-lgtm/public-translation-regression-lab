//go:build windows

package main

import (
 "context"
 "errors"
 "os"
 "unsafe"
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
 iaUnityRALog(ui,"[UNITY_RA_LISTA] RA06: instalación reanudable, recuperación y memoria local. Solo perfiles certificados.")
}

func iaUnityRALog(ui *iaUI,s string){
 if ui.unityRALogText!="" {ui.unityRALogText+="\r\n"}
 ui.unityRALogText+=s
 if ui.unityRALogs!=0{iaSet(ui.unityRALogs,ui.unityRALogText);iaSendMessage.Call(ui.unityRALogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.unityRALogs,0x00B7,0,0)}
}

func iaRefreshUnityRA(ui *iaUI){
 for _,x:=range []struct{h uintptr;ready bool}{{ui.unityRABrowse,true},{ui.unityRACheck,ui.unityRAFile!=""},{ui.unityRAInstall,ui.unityRAReadyInstall},{ui.unityRARecover,ui.unityRAReadyRestore}}{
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
 ui.unityRAReadyInstall=false;ui.unityRAReadyRestore=false;ui.unityRAFile=p;ui.unityRALogText="";iaSet(ui.unityRAInput,p)
 iaUnityRAInspect(ui)
}

type iaRAResult struct{log,status string;install,restore bool}
func iaRAOpenAdapter(pin unityra.ProfilePin)(*unityra.AdapterPackage,error){
 self,e:=os.Executable();if e!=nil{return nil,errors.New("SERVIDOR_EXE_UNAVAILABLE")}
 pkg,e:=readPackage(self);if e!=nil{return nil,errors.New("SERVIDOR_PACKAGE_UNAVAILABLE")};defer pkg.Close()
 return iaRAAdapterFromPackage(pkg,pin)
}
func iaRAAdapterFromPackage(pkg *packageReader,pin unityra.ProfilePin)(*unityra.AdapterPackage,error){
 name:=unityra.ArchiveName(pin)
 if pkg==nil||pkg.manifest.Files[name]!=pin.ArchiveSHA256||pkg.files[name]==nil{return nil,errors.New("ADAPTER_NOT_PACKAGED")}
 raw,e:=readZip(pkg.files[name],128<<20);if e!=nil{return nil,errors.New("ADAPTER_READ_FAILED")}
 return unityra.VerifyAdapter(pin,raw)
}
func iaRAState(selected string,inventory bool)iaRAResult{
 r:=unityra.Inspect(selected)
 out:=iaRAResult{log:r.Summary(),status:"Consulta el diagnóstico."}
 out.log+="\r\n[UNITY_RA_LOADER_CANDIDATE] "+unityra.CandidateLoader(r)
 staged,e:=unityra.DeploymentExists(selected)
 if e!=nil{out.log+="\r\n[UNITY_RA_"+unityra.SafeDeploymentError(e)+"]";return out}
 if staged{
  id,e:=unityra.ReadDeploymentID(selected)
  if e!=nil{out.log+="\r\n[UNITY_RA_"+unityra.SafeDeploymentError(e)+"]";return out}
  pin,e:=unityra.CertifiedProfileByID(id)
  if e!=nil{out.log+="\r\n[UNITY_RA_RECOVERY_PROFILE_NOT_PACKAGED]";return out}
  a,e:=iaRAOpenAdapter(pin)
  if e!=nil{out.log+="\r\n[UNITY_RA_"+unityra.SafeDeploymentError(e)+"]";return out}
  state:=unityra.InspectDeployment(selected,a);out.log+="\r\n"+state.Summary()+"\r\n"+unityra.PreparationSummary(selected)
  if e:=unityra.CheckRestoreReady(selected,a);e==nil{out.restore=true;out.status="Restauración propia disponible."}else{out.log+="\r\n[UNITY_RA_"+unityra.SafeDeploymentError(e)+"]"}
  if state.State!="files-installed"{
   if e:=unityra.CheckInstallReady(selected,a);e==nil{
    out.install=true;out.status="Puedes reanudar la instalación; se conservará la memoria."
   }else{out.log+="\r\n[UNITY_RA_RESUME_"+unityra.SafeDeploymentError(e)+"]"}
  }
  return out
 }
 if r.State!="candidate-detected"{out.status="Juego o perfil no reconocido.";return out}
 if inventory{
  ctx,cancel:=context.WithTimeout(context.Background(),30*time.Second);defer cancel()
  inv:=unityra.ScanResources(ctx,selected);out.log+="\r\n"+inv.Summary()
 }
 pin,e:=unityra.CertifiedProfile(r)
 if e!=nil{out.log+="\r\n[UNITY_RA_"+unityra.SafeDeploymentError(e)+"]";out.status="Perfil detectado; adaptador aún no certificado.";return out}
 a,e:=iaRAOpenAdapter(pin)
 if e!=nil{out.log+="\r\n[UNITY_RA_"+unityra.SafeDeploymentError(e)+"]";return out}
 out.log+="\r\n"+a.Summary()
 if e=unityra.CheckInstallReady(selected,a);e!=nil{out.log+="\r\n[UNITY_RA_"+unityra.SafeDeploymentError(e)+"]";return out}
 out.install=true;out.status="Perfil certificado; instalación disponible."
 return out
}
func iaRAStart(ui *iaUI,status string,work func()iaRAResult){
 ui.busy=true;ui.unityRAReadyInstall=false;ui.unityRAReadyRestore=false;iaRefreshUnityRA(ui);iaSet(ui.unityRAStatus,status)
 go func(){
  out:=iaRAResult{log:"[UNITY_RA_OPERATION_FAILED] Operación interrumpida; consulta el estado.",status:"Operación bloqueada."}
  defer func(){if recover()!=nil{out=iaRAResult{log:"[UNITY_RA_OPERATION_FAILED] Error interno; consulta el estado.",status:"Operación bloqueada."}};ui.mu.Lock();ui.unityRAOutcome=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMUnityRADone,0,0)}()
  out=work()
 }()
}
func iaUnityRAInspect(ui *iaUI){
 if ui.busy||!ui.unityRAActive||ui.unityRAFile==""{return}
 selected:=ui.unityRAFile
 iaRAStart(ui,"Inspeccionando EXE y recursos Unity...",func()iaRAResult{return iaRAState(selected,true)})
}
func iaUnityRAAction(ui *iaUI,restore bool){
 if ui.busy||!ui.unityRAActive||ui.unityRAFile==""||(!restore&&!ui.unityRAReadyInstall)||(restore&&!ui.unityRAReadyRestore){return}
 selected:=ui.unityRAFile
 question:="¿Instalar o reanudar Unity RA en esta COPIA cerrada del juego?\nSe conservarán archivos verificados y memoria. No se sobrescribirán originales."
 if restore{question="¿Restaurar esta copia cerrada?\nSolo se retirarán los archivos propios verificados."}
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Unity RA"))),0x124)
 if yes!=6{return}
 iaRAStart(ui,"Verificando y ejecutando operación Unity RA...",func()iaRAResult{
  var pin unityra.ProfilePin;var e error
  if restore{var id string;id,e=unityra.ReadDeploymentID(selected);if e==nil{pin,e=unityra.CertifiedProfileByID(id)}}else{pin,e=unityra.CertifiedProfile(unityra.Inspect(selected))}
  if e==nil{
   if restore{
    var a *unityra.AdapterPackage;a,e=iaRAOpenAdapter(pin)
    if e==nil{e=unityra.RestoreVerified(selected,a)}
   }else{e=raPreparedInstall(selected,pin)}
  }
  out:=iaRAState(selected,false)
  out.log="[UNITY_RA_OPERATION_"+unityra.SafeDeploymentError(e)+"]\r\n"+out.log
  if e!=nil{out.status="Operación detenida; consulta el diagnóstico."}
  return out
 })
}
func iaUnityRAFinish(ui *iaUI){
 ui.mu.Lock();out:=ui.unityRAOutcome;ui.unityRAOutcome=iaRAResult{};ui.mu.Unlock()
 ui.busy=false;ui.unityRAReadyInstall=out.install;ui.unityRAReadyRestore=out.restore
 iaUnityRALog(ui,out.log);iaSet(ui.unityRAStatus,out.status);iaRefreshUnityRA(ui)
}
