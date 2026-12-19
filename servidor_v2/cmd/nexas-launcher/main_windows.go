//go:build windows && amd64
package main

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "time"
 "unicode"
 "unicode/utf8"
 "unsafe"
)
var k32=syscall.NewLazyDLL("kernel32.dll")
var u32=syscall.NewLazyDLL("user32.dll")
type liveResult struct{Schema,ID,Code,Text string}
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
func safeText(s string)bool{
 if s==""||!utf8.ValidString(s)||utf8.RuneCountInString(s)>1800{return false}
 for _,r:=range s{if unicode.IsControl(r)&&r!='\n'{return false}}
 return true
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
 cleanIPC:=true;defer func(){if cleanIPC{_ =os.RemoveAll(ipc)}}()
 for _,n:=range []string{"requests","results"}{if e=os.Mkdir(filepath.Join(ipc,n),0700);e!=nil{return e}}
 // Launch original game before loading OPUS/catalog. No copy, no modification.
 game:=exec.Command(paths.game);game.Dir=paths.root
 if e=game.Start();e!=nil{return errors.New("IA_NEXAS_JUEGO_NO_INICIA")}
 done:=make(chan error,1);go func(){done<-game.Wait()}()
 // Frozen worker can initialize only after background verification.
 type workerStart struct{err error}
 launched:=make(chan workerStart,1)
 go func(){
  if e:=verifyEngine(paths);e!=nil{launched<-workerStart{err:e};return}
  launched<-workerStart{}
 }()
 var worker *exec.Cmd
 workerDone:=make(chan error,1)
 workerFailed:=false
 defer func(){
  _ =writeJSON(filepath.Join(ipc,"stop.json"),struct{}{})
  if worker!=nil&&!workerFailed{select{case <-workerDone:case <-time.After(4*time.Second):cleanIPC=false;_ =worker.Process.Kill();<-workerDone}}
 }()
 h,_,_:=k32.NewProc("OpenProcess").Call(0x101010,0,uintptr(game.Process.Pid))
 var mem memoryReader
 if h!=0{
  defer k32.NewProc("CloseHandle").Call(h)
  buf:=make([]uint16,32768);n:=uint32(len(buf))
  ok,_,_:=k32.NewProc("QueryFullProcessImageNameW").Call(h,0,uintptr(unsafe.Pointer(&buf[0])),uintptr(unsafe.Pointer(&n)))
  if ok!=0&&strings.EqualFold(filepath.Clean(syscall.UTF16ToString(buf[:n])),filepath.Clean(paths.game)){mem=processMemory(h)}
 }
 ov:=newOverlay();defer ov.close()
 var stat progress;var captures int;var lastID string;var currentText string;var verifiedMemory bool
 statusPath:=filepath.Join(paths.side,"live-status.json")
 ticker:=time.NewTicker(60*time.Millisecond);defer ticker.Stop()
 lastStatus:=time.Time{}
 for{
  select{
  case <-done:return nil
  case <-ticker.C:
   ov.pump()
   if worker==nil&&!workerFailed{
    select{case check:=<-launched:
     if check.err!=nil{workerFailed=true}else{
      worker=exec.Command(paths.worker,"--nexas-live","--game",paths.game,"--side",paths.side,"--ipc",ipc);worker.Dir=paths.engine
      worker.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
      if worker.Start()!=nil{workerFailed=true}else{go func(){workerDone<-worker.Wait()}()}
     }
    default:}
   }
   if worker!=nil&&!workerFailed{select{case <-workerDone:workerFailed=true;default:}}
   if mem!=nil&&!verifiedMemory{verifiedMemory=attached(mem)}
   currentText=""
   if verifiedMemory{
    if d,ok:=currentDialogue(mem);ok{
     digest:=sha256.Sum256(d.raw);id:=hex.EncodeToString(digest[:])
     if id!=lastID{captures++;lastID=id}
     req:=filepath.Join(ipc,"requests",id+".json");res:=filepath.Join(ipc,"results",id+".json")
     if !workerFailed {if _,e:=os.Stat(req);os.IsNotExist(e){_ =writeJSON(req,map[string]any{"id":id,"raw":d.raw})}}
     var r liveResult
     if readJSON(res,&r)&&r.Schema=="ia-nexas-live-v2"&&r.ID==id&&(r.Code=="cached"||r.Code=="translated")&&safeText(r.Text){currentText=r.Text}
    }else{lastID=""}
   }
   if time.Since(lastStatus)>500*time.Millisecond{
    _ =readJSON(filepath.Join(ipc,"diagnostic.json"),&stat)
    if workerFailed{stat.Code="worker-error"}
    state:="esperando diálogo";if !verifiedMemory{state="perfil nativo sin conexión"};if stat.Code=="loading"||stat.Code==""{state="OPUS cargando en segundo plano"};if workerFailed||stat.Code=="worker-error"{state="Error OPUS; juego original activo"}
    ov.detailText=fmt.Sprintf("IA Traductora | NEXAS | F10\n%s\nCatálogo: %d\nOPUS: memoria %d · nuevas %d\nCapturas: %d · pendientes: %d\nNo compatibles: %d · rechazados: %d\nErrores: %d · conexión nativa: %t\nOriginales intactos · OPUS local",state,stat.Catalog,stat.Cached,stat.Translated,captures,max(0,captures-stat.Cached-stat.Translated-stat.Unknown-stat.Rejected-stat.Error),stat.Unknown,stat.Rejected,stat.Error,verifiedMemory)
    _ =writeJSON(statusPath,map[string]any{"schema":"ia-nexas-live-v2","code":stat.Code,"captures":captures,"attached":verifiedMemory,"catalog":stat.Catalog,"cached":stat.Cached,"translated":stat.Translated,"unknown":stat.Unknown,"rejected":stat.Rejected,"errors":stat.Error})
    lastStatus=time.Now()
   }
   ov.update(uint32(game.Process.Pid),currentText)
  }
 }
}
func main(){
 runtime.LockOSThread()
 // Logical client coordinates and GDI measurements must use the same DPI space.
 u32.NewProc("SetProcessDPIAware").Call()
 if e:=run();e!=nil{u32.NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(e.Error()))),uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr("NeXAS IA"))),0x10)}
}
