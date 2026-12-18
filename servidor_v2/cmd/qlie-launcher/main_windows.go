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
const side="IA Traductora/.local/QLIE"
const exeSHA="aec925897646253f1e03d8dd90158735559afcf6bd05b5a18cb6d10b0c132a6f"
var user32=syscall.NewLazyDLL("user32.dll")
type install struct{Schema,Profile string;GameEXE string `json:"game_exe"`;GameSHA string `json:"game_sha256"`;LauncherSHA string `json:"launcher_sha256"`;EngineFiles map[string]string `json:"engine_files"`}
func digest(path string)string{
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular(){return ""}
 f,e:=os.Open(path);if e!=nil{return ""};defer f.Close()
 h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return ""};return hex.EncodeToString(h.Sum(nil))
}
func showError(s string){
 a,_:=syscall.UTF16PtrFromString(s);b,_:=syscall.UTF16PtrFromString("IA Traductora · QLIE")
 user32.NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(a)),uintptr(unsafe.Pointer(b)),0x10)
}
func main(){
 path,e:=os.Executable();if e!=nil{return};root:=filepath.Dir(path)
 var rc install;raw,e:=os.ReadFile(filepath.Join(root,".ia-qlie-install-v1"))
 if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-qlie-install-v1"||rc.Profile!=profile||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!=exeSHA||digest(filepath.Join(root,rc.GameEXE))!=exeSHA||digest(path)!=rc.LauncherSHA{showError("IA_QLIE_INSTALACION_NO_VERIFICADA");return}
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 if e:=launch(root,rc);e!=nil{showError(e.Error()+"\nConsulta Estado / Diagnóstico en Servidor.")}
}
func launch(root string,rc install)error{
 folder:=filepath.Join(root,filepath.FromSlash(side));engine:=filepath.Join(folder,"engine")
 for _,p:=range []string{filepath.Join(root,"IA Traductora"),filepath.Join(root,"IA Traductora",".local"),folder,engine}{
  st,e:=os.Lstat(p);if e!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return fmt.Errorf("IA_QLIE_RUTA_INVALIDA")}
 }
 lock:=filepath.Join(folder,"session.lock")
 h,e:=syscall.CreateFile(syscall.StringToUTF16Ptr(lock),syscall.GENERIC_READ|syscall.GENERIC_WRITE,0,nil,syscall.OPEN_ALWAYS,syscall.FILE_ATTRIBUTE_NORMAL,0)
 if e!=nil{return fmt.Errorf("IA_QLIE_SESION_OCUPADA")};defer syscall.CloseHandle(h)
 var nonce [16]byte;if _,e=rand.Read(nonce[:]);e!=nil{return e}
 name:="live-"+hex.EncodeToString(nonce[:]);ipc:=filepath.Join(folder,name)
 if e=os.Mkdir(ipc,0700);e!=nil{return e};defer os.RemoveAll(ipc)
 jsonFile(filepath.Join(ipc,"owner.json"),map[string]any{"schema":"ia-qlie-owner-v1","pid":os.Getpid()})
 done:=make(chan struct{});cancel:=make(chan struct{});started:=false
 callback:=func()error{
  started=true
  go func(){
   defer close(done)
   fail:=func(){jsonFile(filepath.Join(folder,"worker.json"),map[string]string{"schema":"ia-traductora-startup-v1","code":"IA_QLIE_ASSET_CAMBIADO"})}
   if len(rc.EngineFiles)<2||rc.EngineFiles["IATraductora.exe"]==""{fail();return}
   for n,want:=range rc.EngineFiles{
    select{case <-cancel:return;default:}
    clean:=filepath.Clean(filepath.FromSlash(n))
    if filepath.IsAbs(clean)||strings.HasPrefix(clean,"..")||digest(filepath.Join(engine,clean))!=want{fail();return}
   }
   select{case <-cancel:return;default:}
   cmd:=exec.Command(filepath.Join(engine,"IATraductora.exe"),"--qlie-root",root,"--qlie-session",name,"--diagnostic-file",filepath.Join(folder,"worker.json"))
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
 d:=&debugger{ipc:ipc,folder:folder};d.initBadge();defer d.closeBadge()
 return debugGame(root,rc,d,callback)
}
