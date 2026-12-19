//go:build windows && amd64
package main

import (
 "crypto/sha256"
 "encoding/base64"
 "encoding/hex"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
  "syscall"
 "time"
   "unsafe"
)
var k32=syscall.NewLazyDLL("kernel32.dll")
var u32=syscall.NewLazyDLL("user32.dll")
type liveResult struct{Schema,ID,Code,Text,Native,ASCII string}
type progress struct{Code string;Catalog,Cached,Translated,Unknown,Rejected,Error int}
func readJSON(p string,v any)bool{
 st,e:=os.Lstat(p);if e!=nil||!st.Mode().IsRegular()||st.Size()>65536{return false}
 b,e:=os.ReadFile(p);return e==nil&&json.Unmarshal(b,v)==nil
}
func writeJSON(p string,v any)error{
 b,e:=json.Marshal(v);if e!=nil{return e}
 f,e:=os.CreateTemp(filepath.Dir(p),".live-");if e!=nil{return e}
 name:=f.Name();defer os.Remove(name)
 _,e=f.Write(b);ce:=f.Close();if e!=nil{return e};if ce!=nil{return ce}
 return os.Rename(name,p)
}
func processMemory(h uintptr)memoryReader{
 return func(addr uintptr,n int)([]byte,bool){
  if n<1||n>4096||addr<0x10000||addr+uintptr(n)>0x100000000{return nil,false}
  b:=make([]byte,n);var got uintptr
  ok,_,_:=k32.NewProc("ReadProcessMemory").Call(h,addr,uintptr(unsafe.Pointer(&b[0])),uintptr(n),uintptr(unsafe.Pointer(&got)))
  return b,ok!=0&&got==uintptr(n)
 }
}
func run()error{
 paths,e:=verify();if e!=nil{return e}
 lock,e:=syscall.CreateFile(syscall.StringToUTF16Ptr(filepath.Join(paths.side,"live-session.lock")),syscall.GENERIC_READ|syscall.GENERIC_WRITE,0,nil,syscall.OPEN_ALWAYS,syscall.FILE_ATTRIBUTE_NORMAL,0)
 if e!=nil{return errors.New("IA_NEXAS_SESION_OCUPADA")};defer syscall.CloseHandle(lock)
 ipc,e:=os.MkdirTemp(paths.side,"live-");if e!=nil{return e}
 defer os.RemoveAll(ipc)
 for _,n:=range []string{"requests","results"}{if e=os.Mkdir(filepath.Join(ipc,n),0700);e!=nil{return e}}
 // Load the model in parallel with the real game's startup.
 var worker *exec.Cmd
 started:=make(chan *exec.Cmd,1)
 workerDone:=make(chan error,1)
 go func(){
  if verifyEngine(paths)!=nil{started<-nil;return}
  cmd:=exec.Command(paths.worker,"--nexas-live","--game",paths.game,"--side",paths.side,"--ipc",ipc);cmd.Dir=paths.engine
  cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
  if cmd.Start()!=nil{started<-nil;return};started<-cmd;workerDone<-cmd.Wait()
 }()
 var workerFailed,workerStarted,workerExited bool
 pollWorker:=func(){
  if !workerStarted{select{case worker=<-started:workerStarted=true;workerFailed=worker==nil;default:}}
  if worker!=nil&&!workerExited{select{case <-workerDone:workerFailed=true;workerExited=true;default:}}
 }
 defer func(){
  _=writeJSON(filepath.Join(ipc,"stop.json"),struct{}{})
  if !workerStarted{worker=<-started;workerStarted=true}
  if worker!=nil&&!workerExited{select{case <-workerDone:case <-time.After(4*time.Second):_ =worker.Process.Kill();<-workerDone}}
 }()
 d,e:=startNative(paths.game,paths.root);if e!=nil{return errors.New("IA_NEXAS_JUEGO_NO_INICIA")};defer d.close()
 ov:=newOverlay();defer ov.close()
 var stat progress
 var captures,untranslated,timeouts int
 var pending bool
 statusPath:=filepath.Join(paths.side,"live-status.json")
 lastStatus:=time.Time{};lastUI:=time.Time{}
 update:=func(force bool){
  pollWorker()
  if force||time.Since(lastStatus)>300*time.Millisecond{
   var latest progress;if readJSON(filepath.Join(ipc,"diagnostic.json"),&latest){stat=latest}
   state:="esperando diálogo";if !d.ready{state="perfil nativo sin conexión"};if stat.Code==""||stat.Code=="loading"{state="OPUS cargando"};if pending{state="traduciendo diálogo"};if workerFailed||stat.Code=="worker-error"{state="OPUS no disponible"}
   ov.detailText=fmt.Sprintf("IA Traductora | NEXAS | F10\n%s\nCatálogo: %d\nOPUS: memoria %d · nuevas %d\nReemplazos nativos: %d · capturas: %d\nSin reemplazar: %d · espera agotada: %d\nNo compatibles: %d · rechazados: %d\nErrores: %d · conexión nativa: %t\nAcentos nativos: %t · OPUS local",state,stat.Catalog,stat.Cached,stat.Translated,d.applied,captures,untranslated,timeouts,stat.Unknown,stat.Rejected,stat.Error,d.ready,d.wide!=0)
   _=writeJSON(statusPath,map[string]any{"schema":"ia-nexas-native-v3","code":stat.Code,"captures":captures,"applied":d.applied,"untranslated":untranslated,"timeouts":timeouts,"attached":d.ready,"unicode":d.wide!=0,"catalog":stat.Catalog,"cached":stat.Cached,"translated":stat.Translated,"unknown":stat.Unknown,"rejected":stat.Rejected,"errors":stat.Error})
   lastStatus=time.Now()
  }
  if force||time.Since(lastUI)>60*time.Millisecond{ov.pump();ov.update(d.pi.ProcessId);lastUI=time.Now()}
 }
 request:=func(raw []byte,wide bool)[]byte{
  // Only plausible visible text sent to the isolated worker. It independently
  // validates the catalog and controls. No code/resource paths are substituted.
  latin:=false;for _,b:=range raw{if b>='A'&&b<='Z'||b>='a'&&b<='z'{latin=true;break}};if !latin{return nil}
  captures++
  digest:=sha256.Sum256(raw);id:=hex.EncodeToString(digest[:])
  req:=filepath.Join(ipc,"requests",id+".json");res:=filepath.Join(ipc,"results",id+".json")
  if _,e:=os.Stat(req);os.IsNotExist(e){if writeJSON(req,map[string]any{"id":id,"raw":raw})!=nil{untranslated++;return nil}}
  // First dialogue may need initialization; later misses have a short upper
  // bound. Never show an overlay or apply stale text to a different dialogue.
  wait:=3*time.Second;if stat.Code==""||stat.Code=="loading"{wait=15*time.Second}
  deadline:=time.Now().Add(wait);pending=true;defer func(){pending=false;update(true)}()
  for {
   var r liveResult
   if readJSON(res,&r)&&r.Schema=="ia-nexas-live-v2"&&r.ID==id {
    if r.Code=="cached"||r.Code=="translated"{
     data:=r.ASCII;if wide{data=r.Native}
     out,e:=base64.StdEncoding.DecodeString(data)
     valid:=e==nil&&len(out)>0&&len(out)<=2048
     for _,b:=range out{if b==0||b<32{valid=false}}
     if valid{return out}
    };untranslated++;return nil
   }
   update(false)
   if workerFailed||stat.Code=="worker-error"{untranslated++;return nil}
   if time.Now().After(deadline){timeouts++;untranslated++;return nil}
   time.Sleep(20*time.Millisecond)
  }
 }
 for{
  update(false)
  done,e:=d.step(request);if e!=nil{return e};if done{update(true);return nil}
 }
}
func main(){
 runtime.LockOSThread()
 // Logical client coordinates and GDI measurements must use the same DPI space.
 u32.NewProc("SetProcessDPIAware").Call()
 if e:=run();e!=nil{u32.NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(e.Error()))),uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr("NeXAS IA"))),0x10)}
}
