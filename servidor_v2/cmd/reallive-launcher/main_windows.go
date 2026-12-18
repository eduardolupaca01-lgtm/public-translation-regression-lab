//go:build windows && amd64
package main
import(
 "crypto/rand"
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "time"
 "unsafe"
)
const side="IA Traductora/.local/RealLive"
const exeSHA="92cd33cdca4cac6958548a84368e6bb5706ad21f5ffa934ddd7edfbe1033fee4"
var user32=syscall.NewLazyDLL("user32.dll")
type install struct{Schema,Profile string;GameEXE string `json:"game_exe"`;GameSHA string `json:"game_sha256"`;LauncherSHA string `json:"launcher_sha256"`;EngineFiles map[string]string `json:"engine_files"`}
func digest(path string)string{
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular(){return ""}
 f,e:=os.Open(path);if e!=nil{return ""};defer f.Close()
 h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return ""};return hex.EncodeToString(h.Sum(nil))
}
func showError(s string){
 a,_:=syscall.UTF16PtrFromString(s);b,_:=syscall.UTF16PtrFromString("IA Traductora · RealLive")
 user32.NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(a)),uintptr(unsafe.Pointer(b)),0x10)
}
func main(){
 path,e:=os.Executable();if e!=nil{return};root:=filepath.Dir(path)
 var rc install;raw,e:=os.ReadFile(filepath.Join(root,".ia-reallive-install-v1"))
 if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-reallive-install-v1"||rc.Profile!=profile||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!=exeSHA||digest(filepath.Join(root,rc.GameEXE))!=exeSHA||digest(path)!=rc.LauncherSHA{showError("IA_REALLIVE_INSTALACION_NO_VERIFICADA");return}
 if rc.GameEXE!="SiglusEngine_Steam.exe"||digest(filepath.Join(root,"Seen.txt"))!="cd5cfc47d3010076f0ca4dbcc78f3b7ef5c7176758564b1bb428fbc0445fb59a"||digest(filepath.Join(root,"RealLiveSteam.dll"))!="5ab725d0c1024f8a82b56577a5947ce7fbba3e346affd1d78136c15e59363ab1"||digest(filepath.Join(root,"rl_d3d.dll"))!="9b0924357874a8ca7ed163db460455da080eeae17493a64d6ed1cac9d64d9c9c"{showError("IA_REALLIVE_EDICION_NO_VERIFICADA");return}
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 if e:=launch(root,rc);e!=nil{showError(e.Error()+"\nConsulta Estado / Diagnóstico en Servidor.")}
}
func launch(root string,rc install)error{
 folder:=filepath.Join(root,filepath.FromSlash(side));engine:=filepath.Join(folder,"engine")
 for _,p:=range []string{filepath.Join(root,"IA Traductora"),filepath.Join(root,"IA Traductora",".local"),folder,engine}{
  st,e:=os.Lstat(p);if e!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return fmt.Errorf("IA_REALLIVE_RUTA_INVALIDA")}
 }
 lock:=filepath.Join(folder,"session.lock")
 h,e:=syscall.CreateFile(syscall.StringToUTF16Ptr(lock),syscall.GENERIC_READ|syscall.GENERIC_WRITE,0,nil,syscall.OPEN_ALWAYS,syscall.FILE_ATTRIBUTE_NORMAL,0)
 if e!=nil{return fmt.Errorf("IA_REALLIVE_SESION_OCUPADA")};defer syscall.CloseHandle(h)
 var nonce [16]byte;if _,e=rand.Read(nonce[:]);e!=nil{return e}
 name:="live-"+hex.EncodeToString(nonce[:]);ipc:=filepath.Join(folder,name)
 if e=os.Mkdir(ipc,0700);e!=nil{return e};defer os.RemoveAll(ipc)
 jsonFile(filepath.Join(ipc,"owner.json"),map[string]any{"schema":"ia-reallive-owner-v1","pid":os.Getpid()})
 done:=make(chan struct{});cancel:=make(chan struct{});started:=false
 callback:=func()error{
  started=true
  go func(){
   defer close(done)
   fail:=func(){jsonFile(filepath.Join(folder,"worker.json"),map[string]string{"schema":"ia-traductora-startup-v1","code":"IA_REALLIVE_ASSET_CAMBIADO"})}
   if len(rc.EngineFiles)<2||rc.EngineFiles["IATraductora.exe"]==""{fail();return}
   for n,want:=range rc.EngineFiles{
    select{case <-cancel:return;default:}
    clean:=filepath.Clean(filepath.FromSlash(n))
    if filepath.IsAbs(clean)||strings.HasPrefix(clean,"..")||digest(filepath.Join(engine,clean))!=want{fail();return}
   }
   select{case <-cancel:return;default:}
   cmd:=exec.Command(filepath.Join(engine,"IATraductora.exe"),"--reallive-root",root,"--reallive-session",name,"--diagnostic-file",filepath.Join(folder,"worker.json"))
   cmd.Dir=root;cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
   if e:=cmd.Start();e!=nil{fail();return}
   exited:=make(chan struct{});go func(){_ =cmd.Wait();close(exited)}()
   select{case <-exited:case <-cancel:
    select{case <-exited:case <-time.After(15*time.Second):_ =cmd.Process.Kill();<-exited}
   }
  }()
  return nil
 }
 defer func(){if started{jsonFile(filepath.Join(ipc,"stop.json"),map[string]bool{"normal":true});close(cancel);<-done}}()
 for _,dir:=range []string{"requests","results"}{if e=os.Mkdir(filepath.Join(ipc,dir),0700);e!=nil{return e}}
 d:=&debugger{ipc:ipc,folder:folder,requested:map[string]bool{},pending:map[string]bool{},applied:map[string]bool{}};d.initBadge();defer d.closeBadge()
 return debugGame(root,rc,d,callback)
}
