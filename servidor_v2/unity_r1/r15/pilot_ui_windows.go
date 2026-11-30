//go:build windows
package main

import (
 "bytes"
 "context"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "syscall"
 "time"
)
const iaCmdUnityPilot=122
const iaCmdUnityPilotRestore=123
const iaWMPilotDone=0x8008
type pilotReport struct{
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 State string `json:"state"`
 Rows int `json:"rows"`
 NativeCertified *bool `json:"native_certified"`
 FullInstall *bool `json:"full_install"`
}
func pilotDecode(raw []byte)(pilotReport,error){
 var r pilotReport
 if len(raw)==0||len(raw)>16384{return r,errors.New("IA_UNITY_PILOT_RESPONSE")}
 d:=json.NewDecoder(bytes.NewReader(raw));d.DisallowUnknownFields()
 if d.Decode(&r)!=nil||d.Decode(new(any))!=io.EOF||r.Schema!="ia-unity-r15-pilot-v1"||
 r.NativeCertified==nil||*r.NativeCertified||r.FullInstall==nil||*r.FullInstall{
  return r,errors.New("IA_UNITY_PILOT_RESPONSE")
 }
 if r.Profile=="none"&&r.State=="unsupported"&&r.Rows==0{return r,nil}
 if r.Profile!="dfu-2019.4.40f1-cve2025"||r.Rows!=6||!unityOneOf(r.State,"available","pending","installed","restored","conflict"){
  return r,errors.New("IA_UNITY_PILOT_PROFILE")
 }
 return r,nil
}
func unityCatalogCommand(action,game,source string)(pilotReport,error){
 var result pilotReport
 if !unityOneOf(action,"status","install","restore")||!ordinary(game){return result,errors.New("IA_UNITY_PILOT_INPUT")}
 dir,err:=os.MkdirTemp("","servidor-unity-r15-");if err!=nil{return result,errors.New("IA_UNITY_PILOT_TEMP")}
 defer os.RemoveAll(dir)
 worker:=filepath.Join(dir,"UnityRuntime.exe")
 if len(unityRuntimeBytes)<1024||os.WriteFile(worker,unityRuntimeBytes,0600)!=nil{return result,errors.New("IA_UNITY_PILOT_WORKER")}
 args:=[]string{"--r15-pilot",action,"--exe",game}
 if action=="install"{
  if !ordinary(source){return result,errors.New("IA_UNITY_PILOT_SOURCE")}
  args=append(args,"--source",source)
 }
 ctx,cancel:=context.WithTimeout(context.Background(),5*time.Minute);defer cancel()
 cmd:=exec.CommandContext(ctx,worker,args...)
 cmd.Dir=dir;cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true}
 var stdout,stderr cappedUnityOutput
 cmd.Stdout=&stdout;cmd.Stderr=&stderr
 if err=cmd.Run();err!=nil{
  if bytes.Contains(stderr.buf.Bytes(),[]byte("UNITY_R15_CLOSE_GAME_FIRST")){return result,errors.New("Cierra el juego antes de instalar o restaurar.")}
  return result,errors.New("IA_UNITY_PILOT_OPERATION_HELD")
 }
 return pilotDecode(stdout.buf.Bytes())
}
var iaUnityPilotAction=unityCatalogCommand
func pilotSummary(r pilotReport)string{
 if r.State=="unsupported"{return "[IA_UNITY_R15] Perfil sin piloto por archivos; instalación completa pendiente."}
 return fmt.Sprintf("[IA_UNITY_R15] Piloto de 6 textos; estado=%s. No certifica renderizado ni traducción completa.",r.State)
}
func iaCreatePilotControls(ui *iaUI){
 h:=ui.hwnd
 ui.unityPilot=iaControl(h,"BUTTON","INSTALAR MUESTRA (QA)",iaWSDisabled,230,370,382,36,iaCmdUnityPilot)
 ui.unityRestore=iaControl(h,"BUTTON","RESTAURAR MUESTRA",iaWSDisabled,630,370,382,36,iaCmdUnityPilotRestore)
}
func pilotAllowed(state,action string)bool{
 if action=="install"{return unityOneOf(state,"available","pending","restored")}
 if action=="restore"{return state=="installed"}
 return false
}
func iaRefreshPilot(ui *iaUI){
 for _,item:=range []struct{h uintptr;action string}{{ui.unityPilot,"install"},{ui.unityRestore,"restore"}}{
  if item.h==0{continue}
  show,enable:=uintptr(0),uintptr(0)
  if ui.unityActive{show=5;if !ui.busy&&ui.unityFile!=""&&pilotAllowed(ui.unityPilotState,item.action){enable=1}}
  iaShowWindow.Call(item.h,show);iaEnableWindow.Call(item.h,enable);iaInvalidateRect.Call(item.h,0,1)
 }
}
func iaPilotStart(ui *iaUI,action string){
 if !ui.unityActive||ui.busy||ui.unityFile==""||!pilotAllowed(ui.unityPilotState,action){return}
 game:=ui.unityFile
 ui.busy=true;iaRefreshUnity(ui)
 iaSet(ui.unityStatus,"Piloto QA: procesando archivos de idioma con el juego cerrado...")
 go func(){
  state,message:="","[IA_UNITY_R15] Operación no verificada."
  defer func(){
   if recover()!=nil{state="";message="[IA_UNITY_R15] Operación no verificada."}
   ui.mu.Lock();ui.unityPendingPilot=state;ui.unityPilotResult=message;ui.mu.Unlock()
   iaPostMessage.Call(ui.hwnd,iaWMPilotDone,0,0)
  }()
  source:=""
  if action=="install"{var e error;source,e=os.Executable();if e!=nil{return}}
  report,e:=iaUnityPilotAction(action,game,source)
  if e!=nil{
   message=e.Error()
   if current,err:=iaUnityPilotAction("status",game,"");err==nil{state=current.State}
   return
  }
  state=report.State;message=pilotSummary(report)
 }()
}
func iaPilotFinish(ui *iaUI){
 ui.mu.Lock();state,message:=ui.unityPendingPilot,ui.unityPilotResult;ui.unityPendingPilot="";ui.unityPilotResult="";ui.mu.Unlock()
 if !ui.unityActive||!ui.busy||message==""{return}
 ui.busy=false;ui.unityPilotState=state;iaRefreshUnity(ui);iaUnityLog(ui,message)
 iaSet(ui.unityStatus,"Piloto QA: "+state+". Instalación completa aún pendiente.")
}
