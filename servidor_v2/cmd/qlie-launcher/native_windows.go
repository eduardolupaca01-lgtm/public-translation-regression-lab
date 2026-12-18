//go:build windows && amd64
package main

import (
 "bytes"
 "encoding/binary"
 "encoding/json"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "strings"
 "syscall"
 "time"
 "unsafe"
)
var kernel32=syscall.NewLazyDLL("kernel32.dll")
const (continueEvent=0x10002;unhandledEvent=0x80010001)
const hookRVA uint32=0xf6388
// Independent static verification on the supplied x86 PE: text renderer
// reads an AnsiString through EDX before copying it into its own buffer.
var hookStart=[]byte{0x55,0x8b,0xec,0x6a,0,0x53,0x56,0x8b,0xf2,0x8b,0xd8,0x33,0xc0}
var copySite=[]byte{0x8d,0x4d,0xfc,0x8b,0xd6,0x8b,0xc3,0xe8,0x69,0x32,0,0}
var callerRVAs=[]uint32{0x146e81,0x147062,0x1471b2,0x14750b,0x1475b3,0x14761d,0x147687,0x1476e6,0x147742,0x15322d,0x1532c9,0x15a120,0x15a33a}
type wowContext struct{
 Flags uint32
 DR [4]uint32
 DR6,DR7 uint32
 Float [112]byte
 SegGs,SegFs,SegEs,SegDs uint32
 Edi,Esi,Ebx,Edx,Ecx,Eax uint32
 Ebp,Eip,SegCs,EFlags,Esp,SegSs uint32
 Extended [512]byte
}
type debugEvent struct{Code,PID,TID uint32;_ uint32;Data [160]byte}

type liveStatus struct{
 Schema string `json:"schema"`; Profile string `json:"profile"`; Revision string `json:"revision"`; State string `json:"state"`; Status string `json:"status"`
 Verified bool `json:"native_verified"`; WorkerStarted bool `json:"worker_requested"`
 Calls int `json:"captured"`; Applied int `json:"native_replacements"`; Pending int `json:"pending"`; Unsupported int `json:"unsupported"`; Failed int `json:"failed"`
 Submitted int `json:"requests_submitted"`; RequestQueue int `json:"request_queue"`; RoleExcluded int `json:"role_excluded"`; FormatRejected int `json:"format_rejected"`; TargetRejected int `json:"target_rejected"`; LiteralQuotes int `json:"literal_quotes"`; Preserved int `json:"unchanged_preserved"`
}
type progress struct{ Scenes,Eligible,Cached,New,Rejected,Ready,Errors int; State,Reason string; FragmentsReady int `json:"fragments_ready"`; FragmentKeys int `json:"fragment_keys"`; ContextReady int `json:"context_ready"` }
type debugger struct{
 handle uintptr;pid,base uint32;ipc,folder string
 status liveStatus;progress progress;lastProgress,lastReport time.Time
 initial,wxinitial bool;callers map[uint32]bool
 strings map[string]uint32;arena,next,arenaBytes uint32
 results map[string]string;lastKey,lastContext string;lastApplied,lastPreserved,lastRejected bool
 requests []drawRequest;requested,pending map[string]bool;lastRequest time.Time
}
func getContext(h uintptr)(wowContext,bool){
 c:=wowContext{Flags:0x10017} // CONTROL | INTEGER | DEBUG_REGISTERS
 ok,_,_:=kernel32.NewProc("Wow64GetThreadContext").Call(h,uintptr(unsafe.Pointer(&c)))
 return c,ok!=0
}
func setContext(h uintptr,c *wowContext)bool{
 ok,_,_:=kernel32.NewProc("Wow64SetThreadContext").Call(h,uintptr(unsafe.Pointer(c)))
 return ok!=0
}
func thread(tid uint32)uintptr{h,_,_:=kernel32.NewProc("OpenThread").Call(0x58,0,uintptr(tid));return h}
func closeHandle(h uintptr){if h!=0{kernel32.NewProc("CloseHandle").Call(h)}}
func (d *debugger) read(addr uint32,n int)[]byte{
 if addr<0x10000||n<1||n>maxSource+16||uint64(addr)+uint64(n)>1<<32{return nil}
 b:=make([]byte,n);var got uintptr
 ok,_,_:=kernel32.NewProc("ReadProcessMemory").Call(d.handle,uintptr(addr),uintptr(unsafe.Pointer(&b[0])),uintptr(n),uintptr(unsafe.Pointer(&got)))
 if ok==0||got!=uintptr(n){return nil};return b
}
func (d *debugger) cstring(addr uint32)[]byte{
 var b []byte
 for len(b)<=maxSource{
  a:=uint64(addr)+uint64(len(b));if a>=1<<32{return nil}
  n:=64;if page:=4096-int(a%4096);page<n{n=page};if maxSource+1-len(b)<n{n=maxSource+1-len(b)}
  part:=d.read(uint32(a),n);if len(part)!=n{return nil}
  if i:=bytes.IndexByte(part,0);i>=0{return append(b,part[:i]...)}
  b=append(b,part...)
 };return nil
}
func (d *debugger) write(addr uint32,b []byte)bool{
 if len(b)==0{return false}
 var n uintptr
 ok,_,_:=kernel32.NewProc("WriteProcessMemory").Call(d.handle,uintptr(addr),uintptr(unsafe.Pointer(&b[0])),uintptr(len(b)),uintptr(unsafe.Pointer(&n)))
 return ok!=0&&n==uintptr(len(b))&&bytes.Equal(d.read(addr,len(b)),b)
}
func jsonFile(path string,v any)bool{
 b,e:=json.Marshal(v);if e!=nil{return false}
 temp:=path+".tmp";if os.WriteFile(temp,b,0600)!=nil{return false}
 return os.Rename(temp,path)==nil
}
type drawRequest struct{ key,text,previous string }
func(d *debugger) enqueueRequest(k,text,previous string){
 if d.requested==nil{d.requested=map[string]bool{}}
 id:=previous+"-"+k
 if d.requested[id]{return}
 d.requested[id]=true
 d.requests=append(d.requests,drawRequest{k,text,previous})
 d.status.RequestQueue=len(d.requests)
}
func requestSuffix(previous string)string{if previous==""{return ""};return "-"+previous}
func(d *debugger) flushRequest(){
 if len(d.requests)==0||time.Since(d.lastRequest)<25*time.Millisecond{return}
 d.lastRequest=time.Now()
 // Atomic per-key files: a burst of physical lines no longer overwrites
 // the previous one. Limit each UI pump's disk work and retry busy writes.
 for i:=0;i<8&&len(d.requests)>0;i++{
  req:=d.requests[0]
  if !jsonFile(filepath.Join(d.ipc,"req-"+req.key+requestSuffix(req.previous)+".json"),map[string]string{"schema":"ia-qlie-request-v1","id":req.key,"text":req.text,"previous":req.previous}){break}
  d.status.Submitted++
  d.requests[0]=drawRequest{}
  d.requests=d.requests[1:]
 }
 d.status.RequestQueue=len(d.requests)
}
func readJSON(path string,limit int,v any)bool{
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular()||st.Size()>int64(limit){return false}
 h,e:=syscall.CreateFile(syscall.StringToUTF16Ptr(path),syscall.GENERIC_READ,syscall.FILE_SHARE_READ|syscall.FILE_SHARE_WRITE|syscall.FILE_SHARE_DELETE,nil,syscall.OPEN_EXISTING,syscall.FILE_ATTRIBUTE_NORMAL,0)
 if e!=nil{return false}
 f:=os.NewFile(uintptr(h),path);if f==nil{syscall.CloseHandle(h);return false};defer f.Close()
 b,e:=io.ReadAll(io.LimitReader(f,int64(limit)+1));return e==nil&&len(b)<=limit&&json.Unmarshal(b,v)==nil
}
func (d *debugger) keepString(b []byte)uint32{
 if len(b)==0||len(b)>maxSource+10{return 0}
 if d.strings==nil{d.strings=map[string]uint32{}}
 key:=key(string(b));if a:=d.strings[key];a!=0{return a}
 used:=uint32((len(b)+3)&^3)
 const block=64<<10
 if d.arena==0||d.next+used>block{
  if d.arenaBytes+block>64<<20{return 0}
  h,_,_:=kernel32.NewProc("VirtualAllocEx").Call(d.handle,0,block,0x3000,4)
  if h==0{return 0}
  if h>0xffffffff||uint64(h)+block>1<<32{kernel32.NewProc("VirtualFreeEx").Call(d.handle,h,0,0x8000);return 0}
  d.arena=uint32(h);d.next=0;d.arenaBytes+=block
 }
 addr:=d.arena+d.next
 if !d.write(addr,b){return 0}
 d.next+=used;d.strings[key]=addr
 return addr
}

func(d *debugger) report(){jsonFile(filepath.Join(d.folder,"live.json"),d.status)}
func (d *debugger) arm(tid uint32)bool{
 h:=thread(tid);if h==0{return false};defer closeHandle(h)
 c,ok:=getContext(h);if !ok{return false}
 if c.DR7&3!=0&&c.DR[0]!=d.base+hookRVA{return false}
 c.DR[0]=d.base+hookRVA;c.DR7=(c.DR7&^uint32(0x000f0003))|1;c.DR6&^=1
 return setContext(h,&c)
}
func (d *debugger) verify()bool{
 if d.base!=0x400000||!bytes.Equal(d.read(d.base+hookRVA,len(hookStart)),hookStart)||!bytes.Equal(d.read(d.base+0xf63c3,len(copySite)),copySite){return false}
 d.callers=map[uint32]bool{}
 for _,r:=range callerRVAs{
  b:=d.read(d.base+r-5,5)
  if len(b)!=5||b[0]!=0xe8||r+binary.LittleEndian.Uint32(b[1:])!=hookRVA{return false}
  d.callers[r]=true
 }
 // Delphi RTL AnsiString release checks negative refcount before freeing.
 return bytes.Equal(d.read(d.base+0x54e0,6),[]byte{0x8b,0x4a,0xf8,0x49,0x7c,0x10})
}
func(d *debugger) role(c *wowContext)bool{
 // Type descriptor confirmed by the QLIE1 renderer convention: only the
 // actual message layer. Name, menu, filenames and commands stay intact.
 for _,a:=range []uint32{c.Edi,c.Eax}{
  b:=d.read(a+0x20,8);if len(b)!=8||binary.LittleEndian.Uint32(b)!=0{continue}
  n:=strings.ToLower(string(d.cstring(binary.LittleEndian.Uint32(b[4:]))))
  if n=="0_messagetext,0"||n=="0_imo_message,0"{return true}
 }
 return false
}
func(d *debugger) translate(c *wowContext){
 ret:=d.read(c.Esp,4);if len(ret)!=4{return}
 r:=binary.LittleEndian.Uint32(ret);if r<d.base||!d.callers[r-d.base]{return}
 if !d.role(c){d.status.Unsupported++;d.status.RoleExcluded++;return}
 if c.Edx<0x10008{return};head:=d.read(c.Edx-8,8);if len(head)!=8{return}
 count:=binary.LittleEndian.Uint32(head[4:]);refs:=int32(binary.LittleEndian.Uint32(head[:4]))
 if count==0||count>maxSource||refs< -1||refs==0{return}
 b:=d.read(c.Edx,int(count)+1);if len(b)!=int(count)+1||b[count]!=0{return}
 src,ok:=parseDisplay(b[:count]);if !ok{d.status.Unsupported++;d.status.FormatRejected++;return}
 k:=key(src.text);fresh:=k!=d.lastKey
 if fresh{d.lastContext=d.lastKey;d.lastKey=k;d.lastApplied=false;d.lastPreserved=false;d.lastRejected=false;d.status.Calls++
  if src.literalQuotes{d.status.LiteralQuotes++}
  d.enqueueRequest(k,src.text,d.lastContext)
  d.flushRequest()
 }
 out,ok:="",false
 // When a repeated fragment belongs to several paragraphs, use the
 // result keyed by the immediately preceding physical line if verified.
 if d.lastContext!=""{
  ctxKey:=d.lastContext+"-"+k
  out,ok=d.results[ctxKey]
  if !ok{
   var v struct{Schema,ID,Previous,Text string}
   if readJSON(filepath.Join(d.ipc,"out-"+ctxKey+".json"),4096,&v)&&v.Schema=="ia-qlie-result-v1"&&v.ID==k&&v.Previous==d.lastContext&&safeText(v.Text){out=v.Text;d.results[ctxKey]=out;ok=true}
  }
 }
 if !ok{
  out,ok=d.results[k]
  if !ok{
   var v struct{Schema,ID,Text string}
   if readJSON(filepath.Join(d.ipc,"out-"+k+".json"),4096,&v)&&v.Schema=="ia-qlie-result-v1"&&v.ID==k&&safeText(v.Text){out=v.Text;d.results[k]=out;ok=true}
  }
 }
 if !ok{
  if d.pending==nil{d.pending=map[string]bool{}}
  if !d.pending[k]{d.pending[k]=true;d.status.Pending=len(d.pending)}
  return
 }
 // A contextual fragment can legitimately be identical (e.g. a name).
 // Do not report that as a missing translation or leave it pending forever.
 if out==src.text{
  delete(d.pending,k);d.status.Pending=len(d.pending)
  if !d.lastPreserved{d.status.Preserved++;d.lastPreserved=true}
  return
 }
 target:=src.target(out);if target==nil{
  if !d.lastRejected{d.status.Unsupported++;d.status.TargetRejected++;d.lastRejected=true}
  delete(d.pending,k);d.status.Pending=len(d.pending)
  return
 }
 if a:=d.keepString(delphiString(target));a!=0{
  c.Edx=a+8
  delete(d.pending,k);d.status.Pending=len(d.pending)
  if !d.lastApplied{d.status.Applied++;d.lastApplied=true}
  d.status.Status="Espanol en dibujo nativo"
 }else{d.status.Failed++}
}
func(d *debugger) step(e debugEvent)uintptr{
 switch e.Code{
 case 3:
  closeHandle(uintptr(binary.LittleEndian.Uint64(e.Data[:8])))
  base:=binary.LittleEndian.Uint64(e.Data[24:32]);if base<=0xffffffff{d.base=uint32(base)}
  d.status.Verified=d.verify()
  if d.status.Verified{d.arm(e.TID)}else{d.status.Status="Firma nativa no verificada; original conservado"}
 case 2:if d.status.Verified{d.arm(e.TID)}
 case 6:closeHandle(uintptr(binary.LittleEndian.Uint64(e.Data[:8])))
 case 1:
  code:=binary.LittleEndian.Uint32(e.Data[:4])
  if (code==0x80000003&&!d.initial)||(code==0x4000001f&&!d.wxinitial){
   if code==0x80000003{d.initial=true}else{d.wxinitial=true}
   if d.status.Verified&&d.arm(e.TID){d.status.Status="OPUS: esperando dialogo nativo"}
   return continueEvent
  }
  if !d.status.Verified||(code!=0x80000004&&code!=0x4000001e){return unhandledEvent}
  h:=thread(e.TID);if h==0{return unhandledEvent};defer closeHandle(h)
  c,ok:=getContext(h);if !ok||c.Eip!=d.base+hookRVA||c.DR6&1==0{return unhandledEvent}
  original:=c.Edx
  c.EFlags|=0x10000;c.DR6&^=1
  d.translate(&c)
  if !setContext(h,&c){
   d.status.Failed++;c.Edx=original;c.DR7&^=1
   if !setContext(h,&c){return unhandledEvent}
  }
 }
 return continueEvent
}
func debugGame(root string,rc install,d *debugger,startWorker func()error)error{
 game:=filepath.Join(root,rc.GameEXE);app:=syscall.StringToUTF16Ptr(game);command,_:=syscall.UTF16FromString("\""+game+"\"")
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))};var pi syscall.ProcessInformation
 if err:=syscall.CreateProcess(app,&command[0],nil,nil,false,2,nil,syscall.StringToUTF16Ptr(root),&si,&pi);err!=nil{return fmt.Errorf("IA_QLIE_JUEGO_NO_ABRIO")}
 defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread))
 d.handle=uintptr(pi.Process);d.pid=pi.ProcessId;d.results=map[string]string{}
 d.status=liveStatus{Schema:"ia-qlie-live-v1",Profile:profile,Revision:"literal-quotes-v3",State:"running",Status:"OPUS en segundo plano"}
 start:=time.Now()
 session:=map[string]any{"schema":"ia-qlie-session-v1","state":"running","pid":pi.ProcessId,"started_unix":start.Unix(),"profile":profile}
 jsonFile(filepath.Join(d.folder,"session.json"),session)
 if e:=startWorker();e==nil{d.status.WorkerStarted=true}else{d.status.Status="OPUS no disponible; original conservado"}
 d.report()
 wait:=kernel32.NewProc("WaitForDebugEvent");cont:=kernel32.NewProc("ContinueDebugEvent")
 for{
  d.pump();if time.Since(d.lastReport)>500*time.Millisecond{d.report();d.lastReport=time.Now()}
  var e debugEvent
  ok,_,err:=wait.Call(uintptr(unsafe.Pointer(&e)),50)
  if ok==0{if err==syscall.Errno(121)||err==syscall.Errno(258){continue};return fmt.Errorf("IA_QLIE_DEBUG_EVENT")}
  if e.PID!=pi.ProcessId{return fmt.Errorf("IA_QLIE_PROCESO_INESPERADO")}
  code:=d.step(e)
  if ok,_,_:=cont.Call(uintptr(e.PID),uintptr(e.TID),code);ok==0{return fmt.Errorf("IA_QLIE_CONTINUE")}
  if e.Code==5{
   d.status.State="exited";d.report()
   session["state"]="exited";session["exit_code"]=fmt.Sprintf("0x%08X",binary.LittleEndian.Uint32(e.Data[:4]));session["duration_ms"]=time.Since(start).Milliseconds()
   jsonFile(filepath.Join(d.folder,"session.json"),session);return nil
  }
 }
}
