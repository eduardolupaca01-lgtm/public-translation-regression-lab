//go:build windows

package main

import (
 "bytes"
 "context"
 _ "embed"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "regexp"
 "strings"
 "syscall"
 "time"
)

// The new worker is compiled from R8/R10 sources in the ephemeral build.
//go:embed unity_r10_runtime.exe
var unityRuntimeBytes []byte

const (
 iaCmdUnityBrowse=119
 iaCmdUnityInspect=120
 iaCmdUnityInstall=121
 iaWMUnityDone=0x8007
)
const unityHold="IA_UNITY_R9_NATIVE_CERTIFICATION_PENDING"
type unityReport struct{
 Schema string 
 Slot int
 Arch string
 Backend string
 Version string
 Steam bool
 Route string
 Reasons []string
 OwnerReceipt bool
 Runtime string
 CachePresent bool
 NativeCertified bool
 InstallEnabled bool
 ReleaseHold string
}
var unityVersionRE=regexp.MustCompile("^(unknown|[0-9]{1,4}\\.[0-9]{1,2}\\.[0-9]{1,4}[abfp][0-9]+(c[0-9]+)?)$")
func unityOneOf(s string,values ...string)bool{for _,v:=range values{if s==v{return true}};return false}
func unityDecode(raw []byte)(unityReport,error){
 var out unityReport
 // Decode into an explicit wire schema, including required boolean fields.
 var wire struct{
  Schema string `json:"schema"`
  Slot int `json:"slot"`
  Arch string `json:"arch"`
  Backend string `json:"backend"`
  Version string `json:"version"`
  Steam *bool `json:"steam"`
  Route string `json:"route"`
  Reasons []string `json:"reasons"`
  OwnerReceipt *bool `json:"owner_receipt"`
  Runtime string `json:"runtime"`
  CachePresent *bool `json:"cache_present"`
  NativeCertified *bool `json:"native_certified"`
  InstallEnabled *bool `json:"install_enabled"`
  ReleaseHold string `json:"release_hold"`
 }
 if len(raw)==0||len(raw)>16384{return out,errors.New("IA_UNITY_RESPUESTA_TAMANO")}
 d:=json.NewDecoder(bytes.NewReader(raw));d.DisallowUnknownFields()
 if d.Decode(&wire)!=nil||d.Decode(new(any))!=io.EOF{return out,errors.New("IA_UNITY_RESPUESTA_INVALIDA")}
 if wire.Schema!="ia-unity-r10-diagnostic-v1"||wire.Slot!=5||wire.ReleaseHold!=unityHold||
 wire.NativeCertified==nil||*wire.NativeCertified||wire.InstallEnabled==nil||*wire.InstallEnabled||
 wire.Steam==nil||wire.OwnerReceipt==nil||wire.CachePresent==nil||
 !unityOneOf(wire.Arch,"x86","x64","arm64")||
 !unityOneOf(wire.Backend,"mono","il2cpp","mono-candidate","ambiguous","unknown","not-confirmed")||
 !unityVersionRE.MatchString(wire.Version)||len(wire.Version)>50||
 !unityOneOf(wire.Route,"hold","owner-adapter-required","store-native-owner-adapter-required")||
 !unityOneOf(wire.Runtime,"absent","present-unverified","verified","verification-failed")||len(wire.Reasons)>8{
  return out,errors.New("IA_UNITY_RESPUESTA_PERFIL")
 }
 for _,v:=range wire.Reasons{if !unityOneOf(v,"no-player-data","unrecognized-or-mixed-il2cpp-metadata","mono-runtime-unverified","no-unity-resource-marker","version-conflict","version-unverified","protected-launch-indicator","architecture-not-targeted"){return out,errors.New("IA_UNITY_RESPUESTA_MOTIVO")}}
 out=unityReport{wire.Schema,wire.Slot,wire.Arch,wire.Backend,wire.Version,*wire.Steam,wire.Route,wire.Reasons,*wire.OwnerReceipt,wire.Runtime,*wire.CachePresent,*wire.NativeCertified,*wire.InstallEnabled,wire.ReleaseHold}
 return out,nil
}
func unityInspect(exe string)(unityReport,error){
 var result unityReport
 if !ordinary(exe)||!strings.EqualFold(filepath.Ext(exe),".exe"){return result,errors.New("IA_UNITY_EXE_INVALIDO")}
 exe,err:=filepath.Abs(exe);if err!=nil{return result,errors.New("IA_UNITY_EXE_INVALIDO")}
 dir,err:=os.MkdirTemp("","servidor-unity-r10-");if err!=nil{return result,errors.New("IA_UNITY_TEMP")}
 defer os.RemoveAll(dir)
 worker:=filepath.Join(dir,"UnityRuntime.exe")
 if len(unityRuntimeBytes)<1024||os.WriteFile(worker,unityRuntimeBytes,0600)!=nil{return result,errors.New("IA_UNITY_RUNTIME_NO_EMBEBIDO")}
 ctx,cancel:=context.WithTimeout(context.Background(),90*time.Second);defer cancel()
 cmd:=exec.CommandContext(ctx,worker,"--r10-inspect","--exe",exe)
 cmd.Dir=dir;cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true}
 // Never relay arbitrary output or private paths to the UI diagnostics.
 var stdout cappedUnityOutput
 cmd.Stdout=&stdout
 if err=cmd.Run();err!=nil{return result,errors.New("IA_UNITY_DIAGNOSTICO_NO_VERIFICADO")}
 return unityDecode(stdout.buf.Bytes())
}
type cappedUnityOutput struct{buf bytes.Buffer}
func (c *cappedUnityOutput)Write(p []byte)(int,error){if c.buf.Len()+len(p)>16384{return 0,errors.New("IA_UNITY_RESPUESTA_TAMANO")};return c.buf.Write(p)}
func (r unityReport) summary()string{
 steam:="no detectado";if r.Steam{steam="indicio de Steam"}
 receipt:="ausente";if r.OwnerReceipt{receipt="presente (requiere verificación independiente)"}
 memory:="ausente";if r.CachePresent{memory="presente"}
 return fmt.Sprintf("[IA_UNITY_PERFIL] motor=%s arquitectura=%s versión=%s\r\nDistribución: %s; ruta=%s\r\nAdaptador autorizado: recibo %s\r\nTrabajador R8: %s; memoria local: %s\r\nMotivos: %s\r\n[%s] Instalación aún bloqueada; no certificación nativa.",r.Backend,r.Arch,r.Version,steam,r.Route,receipt,r.Runtime,memory,strings.Join(r.Reasons,", "),unityHold)
}
var iaSelectUnityFile=iaChooseEXE
var iaUnityInspectAction=unityInspect
func iaCreateUnityControls(ui *iaUI){
 h:=ui.hwnd
 ui.unityInfo=iaControl(h,"STATIC","1. Selecciona el EXE original de una copia cerrada de Unity:",0,230,187,780,34,0)
 ui.unityInput=iaControl(h,"EDIT","",iaWSBorder|iaESReadOnly,230,227,597,44,0)
 ui.unityBrowse=iaControl(h,"BUTTON","EXE",0,843,226,169,46,iaCmdUnityBrowse)
 ui.unityCheck=iaControl(h,"BUTTON","2. ANALIZAR UNITY",0,230,302,326,59,iaCmdUnityInspect)
 ui.unityInstall=iaControl(h,"BUTTON","INSTALAR (PENDIENTE)",iaWSDisabled,566,302,446,59,iaCmdUnityInstall)
 ui.unityLogs=iaControl(h,"EDIT","",iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll,230,414,782,236,0)
 ui.unityStatus=iaControl(h,"STATIC","Unity 05 · diagnóstico. Validación nativa pendiente.",0,230,664,773,39,0)
 iaUnityLog(ui,"[IA_UNITY_R10] Diagnóstico de solo lectura. El trabajador está integrado; instalar requiere aceptación nativa Mono/IL2CPP.")
}
func iaUnityLog(ui *iaUI,s string){
 if ui.unityLogText!=""{ui.unityLogText+="\r\n"};ui.unityLogText+=s
 if len(ui.unityLogText)>24000{ui.unityLogText=s}
 if ui.unityLogs!=0{iaSet(ui.unityLogs,ui.unityLogText);iaSendMessage.Call(ui.unityLogs,0x00B1,^uintptr(0),^uintptr(0));iaSendMessage.Call(ui.unityLogs,0x00B7,0,0)}
}
func iaRefreshUnity(ui *iaUI){
 for _,h:=range []uintptr{ui.unityInfo,ui.unityInput,ui.unityBrowse,ui.unityCheck,ui.unityInstall,ui.unityLogs,ui.unityStatus}{
  if h==0{continue};v:=uintptr(0);if ui.unityActive{v=5};iaShowWindow.Call(h,v)
 }
 for _,item:=range []struct{h uintptr;enabled bool}{
  {ui.unityBrowse,ui.unityActive&&!ui.busy},
  {ui.unityCheck,ui.unityActive&&!ui.busy&&ui.unityFile!=""},
  {ui.unityInstall,false},
 }{if item.h!=0{v:=uintptr(0);if item.enabled{v=1};iaEnableWindow.Call(item.h,v);iaInvalidateRect.Call(item.h,0,1)}}
}
func iaUnitySelect(ui *iaUI){
 if !ui.unityActive||ui.busy{return}
 p,err:=iaSelectUnityFile(ui.hwnd)
 if err!=nil{iaUnityLog(ui,"[IA_UNITY_SELECTOR_ERROR]");return}
 if p==""{return}
 ui.unityFile="";iaSet(ui.unityInput,"")
 if !ordinary(p)||!strings.EqualFold(filepath.Ext(p),".exe"){iaUnityLog(ui,"[IA_UNITY_EXE_INVALIDO]");iaRefreshUnity(ui);return}
 ui.unityFile=p;iaSet(ui.unityInput,p);iaSet(ui.unityStatus,"EXE seleccionado. Analiza el perfil sin modificarlo.");iaRefreshUnity(ui)
}
func iaUnityStart(ui *iaUI){
 if !ui.unityActive||ui.busy||ui.unityFile==""{return}
 ui.busy=true;iaRefreshUnity(ui);iaSet(ui.unityStatus,"Verificando el perfil Unity (solo lectura)...")
 selected:=ui.unityFile
 go func(){
  result:="[IA_UNITY_DIAGNOSTICO_NO_VERIFICADO]"
  defer func(){
   if recover()!=nil{result="[IA_UNITY_DIAGNOSTICO_NO_VERIFICADO]"}
   ui.mu.Lock();ui.unityResult=result;ui.mu.Unlock()
   iaPostMessage.Call(ui.hwnd,iaWMUnityDone,0,0)
  }()
  report,err:=iaUnityInspectAction(selected)
  if err==nil{result=report.summary()}
 }()
}
func iaUnityFinish(ui *iaUI){
 ui.mu.Lock();result:=ui.unityResult;ui.unityResult="";ui.mu.Unlock()
 if !ui.unityActive||!ui.busy||result==""{return}
 ui.busy=false;iaRefreshUnity(ui);iaUnityLog(ui,result)
 iaSet(ui.unityStatus,"Diagnóstico finalizado. Instalación pendiente de pruebas nativas.")
}
