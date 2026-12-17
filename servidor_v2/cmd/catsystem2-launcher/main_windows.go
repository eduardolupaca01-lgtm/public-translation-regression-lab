//go:build windows

package main

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "fmt"
 "time"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
 "syscall"
 "unsafe"
)

const side="IA Traductora/.local/CatSystem2"
const receipt=".ia-catsystem2-install-v1"
var user32=syscall.NewLazyDLL("user32.dll")
func msg(s string,flags uintptr)uintptr{
 a,_:=syscall.UTF16PtrFromString(s);b,_:=syscall.UTF16PtrFromString("IA Traductora · CatSystem2")
 r,_,_:=user32.NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(a)),uintptr(unsafe.Pointer(b)),flags)
 return r
}
func digest(path string)string{
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular(){return ""}
 f,e:=os.Open(path);if e!=nil{return ""};defer f.Close()
 h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return ""};return hex.EncodeToString(h.Sum(nil))
}
type install struct{ Schema string `json:"schema"`;Profile string `json:"profile"`;GameEXE string `json:"game_exe"`;GameSHA string `json:"game_sha256"`;LauncherSHA string `json:"launcher_sha256"`;EngineFiles map[string]string `json:"engine_files"` }
func main(){
 path,e:=os.Executable();if e!=nil{return};root:=filepath.Dir(path)
 raw,e:=os.ReadFile(filepath.Join(root,receipt));var rc install
 if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-catsystem2-install-v1"||rc.Profile!="kif-overlay-v1"||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!="c638df3e1b0f27ed726e77f5c094e92d8bd54ae366b3814383a86466b2ba46dd"||digest(filepath.Join(root,rc.GameEXE))!=rc.GameSHA||digest(path)!=rc.LauncherSHA{msg("IA_CATSYSTEM2_INSTALACION_NO_VERIFICADA",0x10);return}
 engine:=filepath.Join(root,filepath.FromSlash(side),"engine")
 worker:=filepath.Join(engine,"IATraductora.exe")
 if len(rc.EngineFiles)<2||digest(worker)==""{msg("IA_CATSYSTEM2_WORKER_NO_VERIFICADO",0x10);return}
 for name,want:=range rc.EngineFiles{
  clean:=filepath.Clean(filepath.FromSlash(name))
  if filepath.IsAbs(clean)||strings.HasPrefix(clean,"..")||digest(filepath.Join(engine,clean))!=want{msg("IA_CATSYSTEM2_ASSET_CAMBIADO",0x10);return}
 }
 action:="launch-fast"
 if _,e=os.Stat(filepath.Join(root,"update99.int"));os.IsNotExist(e){
  choice:=msg("Primera apertura: los textos se preparan antes de abrir el juego.\n\nSÍ: preparar toda la traducción (puede tardar horas; OPUS usa la memoria local).\nNO: preparar un lote inicial con tiempo limitado y jugar con cobertura parcial.\nCANCELAR: volver sin cambios.\n\nPuedes consultar el progreso en Servidor, motor CatSystem2.",0x23|0x100)
  if choice==2{return};if choice==6{action="launch"}
 }
 diag:=filepath.Join(root,filepath.FromSlash(side),"worker.json")
 cmd:=exec.Command(worker,"--catsystem2-root",root,"--catsystem2-action",action,"--diagnostic-file",diag);cmd.Dir=root
 cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
 started:=time.Now().Unix()
 if e=cmd.Start();e==nil{
  done:=make(chan error,1);go func(){done<-cmd.Wait()}()
  e=monitor(root,started,done)
 }
 if e!=nil{
  info:="IA_CATSYSTEM2_WORKER_FALLO"
  if d,x:=os.ReadFile(diag);x==nil&&len(d)<65536{var v struct{Code string `json:"code"`};if json.Unmarshal(d,&v)==nil&&strings.HasPrefix(v.Code,"IA_")&&len(v.Code)<100{info=v.Code}}
  msg(info+"\nAbre Servidor > CatSystem2 > Estado / Diagnóstico.",0x10)
 }
}

// Poll a non-exclusive key state only while the game owns the foreground.
// F10 reports preparation/patch counters, not a claim of rendered dialogue.
func monitor(root string,started int64,done <-chan error)error{
 ticker:=time.NewTicker(100*time.Millisecond);defer ticker.Stop()
 down:=false
 fg:=user32.NewProc("GetForegroundWindow")
 getPID:=user32.NewProc("GetWindowThreadProcessId")
 key:=user32.NewProc("GetAsyncKeyState")
 for{
  select{
  case result:=<-done:return result
  case <-ticker.C:
   k,_,_:=key.Call(0x79);pressed:=k&0x8000!=0
   if pressed&&!down{
    raw,e:=os.ReadFile(filepath.Join(root,filepath.FromSlash(side),"session.json"))
    var s struct{Schema,State,Profile string;PID uint32;Started int64 `json:"started_unix"`;Applied int `json:"applied_at_start"`;SHA string `json:"patch_sha256"`}
    if e==nil&&len(raw)<65536&&json.Unmarshal(raw,&s)==nil&&s.Schema=="ia-catsystem2-session-v1"&&s.State=="running"&&s.Started>=started&&s.PID>0&&len(s.SHA)==64{
     window,_,_:=fg.Call();var pid uint32
     if window!=0{getPID.Call(window,uintptr(unsafe.Pointer(&pid)))}
     if pid==s.PID{
      msg(fmt.Sprintf("CatSystem2 · %s\nPaquete español al abrir: %d diálogos preparados\nSHA-256: %s\nArchivos originales preservados por el traductor.\nNo es un contador de diálogos dibujados.\nCopia el diagnóstico completo desde Servidor.",s.Profile,s.Applied,s.SHA[:12]),0x40)
     }
    }
   }
   down=pressed
  }
 }
}
