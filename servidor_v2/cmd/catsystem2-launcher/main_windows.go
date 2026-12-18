//go:build windows

package main

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "crypto/rand"
 "runtime"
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
 if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-catsystem2-install-v1"||rc.Profile!=sceneProfile||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!="c638df3e1b0f27ed726e77f5c094e92d8bd54ae366b3814383a86466b2ba46dd"||digest(filepath.Join(root,rc.GameEXE))!=rc.GameSHA||digest(path)!=rc.LauncherSHA{msg("IA_CATSYSTEM2_INSTALACION_NO_VERIFICADA",0x10);return}
 engine:=filepath.Join(root,filepath.FromSlash(side),"engine")
 worker:=filepath.Join(engine,"IATraductora.exe")
 if len(rc.EngineFiles)<2||digest(worker)==""{msg("IA_CATSYSTEM2_WORKER_NO_VERIFICADO",0x10);return}
 for name,want:=range rc.EngineFiles{
  clean:=filepath.Clean(filepath.FromSlash(name))
  if filepath.IsAbs(clean)||strings.HasPrefix(clean,"..")||digest(filepath.Join(engine,clean))!=want{msg("IA_CATSYSTEM2_ASSET_CAMBIADO",0x10);return}
 }
 runtime.LockOSThread()
 defer runtime.UnlockOSThread()
 if e:=launchNative(root,rc,worker);e!=nil{msg(e.Error()+"\nConsulta Estado / Diagnóstico en Servidor.",0x10)}
}

func launchNative(root string,rc install,worker string)error{
 var nonce [16]byte
 if _,e:=rand.Read(nonce[:]);e!=nil{return e}
 name:="live-"+hex.EncodeToString(nonce[:])
 folder:=filepath.Join(root,filepath.FromSlash(side));ipc:=filepath.Join(folder,name)
 if e:=os.Mkdir(ipc,0700);e!=nil{return e}
 defer os.RemoveAll(ipc)
 jsonFile(filepath.Join(ipc,"owner.json"),map[string]any{"schema":"ia-catsystem2-live-owner-v1","pid":os.Getpid()})
 diag:=filepath.Join(folder,"worker.json")
 cmd:=exec.Command(worker,"--catsystem2-root",root,"--catsystem2-action","auto","--catsystem2-live-session",name,"--diagnostic-file",diag)
 cmd.Dir=root;cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
 var done chan error
 startWorker:=func()error{
  if e:=cmd.Start();e!=nil{return e}
  done=make(chan error,1);go func(){done<-cmd.Wait();close(done)}()
  return nil
 }
 defer func(){
  if done==nil{return}
  if _,e:=os.Stat(filepath.Join(ipc,"stop.json"));os.IsNotExist(e){jsonFile(filepath.Join(ipc,"stop.json"),map[string]bool{"normal":false})}
  select{case <-done:case <-time.After(45*time.Second):_ =cmd.Process.Kill();<-done}
 }()
 // Retain the previous verified archive. Never prepare or republish it
 // before opening. Reject foreign KIFs instead of overwriting them.
 var prior struct{Schema,SHA256,Previous string;Applied int}
 var ready sceneReady
 patchPath:=filepath.Join(root,"update99.int")
 if _,e:=os.Lstat(patchPath);e==nil{
  if !readJSON(filepath.Join(folder,"patch.json"),65536,&prior)||prior.Schema!="ia-catsystem2-patch-v1"{return catError("IA_CATSYSTEM2_PARCHE_AJENO")}
  current:=digest(patchPath)
  if !validID(current)||(current!=prior.SHA256&&current!=prior.Previous){return catError("IA_CATSYSTEM2_PARCHE_AJENO")}
  ready.PatchSHA=current
  if current==prior.SHA256&&prior.Applied>=0{ready.Applied=prior.Applied}
 }else if !os.IsNotExist(e){return catError("IA_CATSYSTEM2_PARCHE_AJENO")}
 d:=&debugger{ipc:ipc,folder:folder}
 d.initBadge();defer d.closeBadge()
 // Create the real game and then start OPUS; no READY wait, no startup overlay.
 return debugGame(root,rc,d,ready,startWorker)
}
