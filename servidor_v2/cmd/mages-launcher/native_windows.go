//go:build windows && amd64
package main
import("debug/pe";"bytes";"encoding/binary";"encoding/hex";"encoding/json";"fmt";"io";"os";"path/filepath";"syscall";"time";"unsafe")
var kernel32=syscall.NewLazyDLL("kernel32.dll")
const (continueEvent=0x10002;unhandledEvent=0x80010001;msVCThreadName=0x406d1388)
const hookRVA uint32=0x62d40
const fileIDsRVA uint32=0x9335d0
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
 Schema string `json:"schema"`;Profile string `json:"profile"`;State string `json:"state"`;Status string `json:"status"`;LaunchMode string `json:"launch_mode"`;LauncherPID uint32 `json:"launcher_pid"`;GamePID uint32 `json:"game_pid"`
 Verified bool `json:"native_verified"`;WorkerStarted bool `json:"worker_requested"`
 Calls int `json:"captured"`;Applied int `json:"native_replacements"`;Pending int `json:"pending"`;Unsupported int `json:"unsupported"`;Failed int `json:"failed"`
 VerifiedReturns int `json:"verified_returns"`;Mismatched int `json:"source_mismatch"`
 WindowReady bool `json:"window_ready"`;AttachState string `json:"attach_state"`
 ThreadNames int `json:"thread_name_events"`;UnhandledEvents int `json:"unhandled_exceptions"`;LastUnhandled string `json:"last_unhandled_exception,omitempty"`;LastChance string `json:"last_chance_exception,omitempty"`
}
type progress struct{
 Scenes,Eligible,Cached,New,Rejected,Ready,Errors,Restored int
 StoryReady int `json:"story_ready"`;AuxReady int `json:"aux_ready"`;CapturedReady int `json:"captured_ready"`
 InferenceErrors int `json:"inference_errors"`;CacheErrors int `json:"cache_errors"`;IPCErrors int `json:"ipc_errors"`
 State,Reason string
}
type returnCall struct{addr,esp,fid,index uint32;rec record}
type debugger struct{
 handle uintptr;pid,base,launcherPID uint32;ipc,folder,root string
 status liveStatus;progress progress;lastProgress,lastReport time.Time
 initial,wxinitial bool;catalog catalog;returns map[uint32]returnCall
 requested,pending,applied map[string]bool; nativePointers map[string]uint32
 strings map[string]uint32;arena,next,arenaBytes uint32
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
// On this verified edition the installed CoZ library can detour the SC3
// getter before the game window appears. Recognize either the original
// function or a jump into the already-installed, verified CoZ module.
// No modifications to its code or startup checks are made.
type moduleEntry struct {
 Size,ModuleID,ProcessID,GlobalUsage,ProcessUsage uint32
 Base uintptr
 BaseSize uint32
 Module uintptr
 Name [256]uint16
 Path [260]uint16
}
func modules(pid uint32) []moduleEntry {
 var snap syscall.Handle
 var e error
 for i:=0;i<4;i++ {
  snap,e=syscall.CreateToolhelp32Snapshot(0x18,pid)
  if e==nil{break}
  if e!=syscall.Errno(24){return nil}
  time.Sleep(15*time.Millisecond)
 }
 if e!=nil{return nil};defer syscall.CloseHandle(snap)
 var m moduleEntry;m.Size=uint32(unsafe.Sizeof(m))
 first:=kernel32.NewProc("Module32FirstW");next:=kernel32.NewProc("Module32NextW")
 if ok,_,_:=first.Call(uintptr(snap),uintptr(unsafe.Pointer(&m)));ok==0{return nil}
 var out []moduleEntry
 for {
  out=append(out,m)
  if ok,_,_:=next.Call(uintptr(snap),uintptr(unsafe.Pointer(&m)));ok==0{break}
 }
 return out
}
func (d *debugger) imageBase()uint32{
 for _,m:=range modules(d.pid){
  if m.Base<=0xffffffff&&regularSameFile(syscall.UTF16ToString(m.Path[:]),filepath.Join(d.root,"Game.exe")){return uint32(m.Base)}
 }
 return 0
}
func (d *debugger) verifiedCoZTarget(target uint32)bool{
 expected:=filepath.Join(d.root,"GATE","dinput8.dll")
 for _,m:=range modules(d.pid){
  if uint64(target)<uint64(m.Base)||uint64(target)>=uint64(m.Base)+uint64(m.BaseSize){continue}
  if !regularSameFile(syscall.UTF16ToString(m.Path[:]),expected)||digest(expected)!=cozSHA{return false}
  rva:=uint64(target)-uint64(m.Base)
  image,e:=pe.Open(expected);if e!=nil{return false};defer image.Close()
  for _,section:=range image.Sections{
   if section.Characteristics&0x20000000!=0&&rva>=uint64(section.VirtualAddress)&&rva<uint64(section.VirtualAddress)+uint64(section.VirtualSize){return true}
  }
  return false
 }
 return false
}
func(d *debugger) verify()bool{
 if d.base==0||d.base>0xff000000{return false}
 b:=d.read(d.base+hookRVA,22)
 if len(b)!=22||!bytes.Equal(b[14:],[]byte{0x0f,0xb6,0x4e,0x07,0x0f,0xb6,0x46,0x06}){return false}
 if bytes.Equal(b[:8],[]byte{0x55,0x8b,0xec,0x8b,0x45,0x08,0x56,0x8b}){return true}
 if b[0]!=0xe9{return false}
 return d.verifiedCoZTarget(d.base+hookRVA+5+binary.LittleEndian.Uint32(b[1:5]))
}
func(d *debugger) arm(tid uint32)bool{
 h:=thread(tid);if h==0{return false};defer closeHandle(h)
 c,ok:=getContext(h);if !ok{return false}
 if c.DR7&3!=0&&c.DR[0]!=d.base+hookRVA{return false}
 c.DR[0]=d.base+hookRVA;c.DR7=(c.DR7&^uint32(0x000f0003))|1;c.DR6&^=1
 return setContext(h,&c)
}
func(d *debugger) enter(tid uint32,c *wowContext){
 // Only known direct native callers; the original and its existing detour
 // execute normally. Never replace arguments or patch executable code.
 if _,exists:=d.returns[tid];exists{return}
 if c.DR7&12!=0{return}
 st:=d.read(c.Esp,12);if len(st)!=12{return}
 ret:=binary.LittleEndian.Uint32(st);sid:=binary.LittleEndian.Uint32(st[4:]);idx:=binary.LittleEndian.Uint32(st[8:])
 if ret<d.base+0x1005||ret>=d.base+0xb6400||sid>=256{return}
 call:=d.read(ret-5,5)
 if len(call)!=5||call[0]!=0xe8||ret+binary.LittleEndian.Uint32(call[1:])!=d.base+hookRVA{return}
 f:=d.read(d.base+fileIDsRVA+sid*4,4);if len(f)!=4{return}
 fid:=binary.LittleEndian.Uint32(f);records:=d.catalog[fid]
 if uint64(idx)>=uint64(len(records))||records[idx].id==""{return}
 d.returns[tid]=returnCall{ret,c.Esp+4,fid,idx,records[idx]}
 c.DR[1]=ret;c.DR7=(c.DR7&^uint32(0x00f0000c))|4;c.DR6&^=2
}
func(d *debugger) leave(tid uint32,c *wowContext){
 r,ok:=d.returns[tid];if !ok{return}
 // A nested call can reach the same return address at another SP.
 if c.Eip!=r.addr||c.Esp!=r.esp{return}
 delete(d.returns,tid);c.DR7&^=12;c.DR[1]=0
 if !bytes.Equal(d.read(c.Eax,len(r.rec.raw)),r.rec.raw){d.status.Mismatched++;return}
 d.status.VerifiedReturns++
 id:=r.rec.id
 if a:=d.nativePointers[id];a!=0{c.Eax=a;return}
 if !d.requested[id]{
  if jsonFile(filepath.Join(d.ipc,"requests",id+".json"),map[string]any{"id":id,"file":r.fid,"index":r.index,"seq":d.status.Calls+1}){
   d.requested[id]=true;d.status.Calls++
  }
 }
 var v struct{ID,Hex string}
 if !readJSON(filepath.Join(d.ipc,"results",id+".json"),maxSource*2+512,&v)||v.ID!=id{
  d.pending[id]=true;d.status.Pending=len(d.pending);return
 }
 target,e:=hex.DecodeString(v.Hex)
 if e!=nil||!validTarget(r.rec.raw,target){d.status.Unsupported++;delete(d.pending,id);d.status.Pending=len(d.pending);return}
 if bytes.Equal(target,r.rec.raw){delete(d.pending,id);d.status.Pending=len(d.pending);return}
 if a:=d.keepString(target);a!=0{
  if d.nativePointers==nil{d.nativePointers=map[string]uint32{}};d.nativePointers[id]=a;c.Eax=a;delete(d.pending,id);d.status.Pending=len(d.pending)
  if !d.applied[id]{d.applied[id]=true;d.status.Applied++}
  d.status.Status="Espanol en cadenas SC3 nativas"
 }else{d.status.Failed++}
}
// WaitForDebugEvent is called from our 64-bit process, even for the
// verified 32-bit (WOW64) game. Its EXCEPTION_RECORD uses 64-bit slots.
// FirstChance follows the 152-byte record. Only the documented,
// continuable MSVC thread-name notification is ours to acknowledge.
// Do not read or persist the supplied thread name, or suppress any other
// exception, including malformed notifications and actual faults.
func firstChance(e debugEvent)bool{
 return e.Code==1&&binary.LittleEndian.Uint32(e.Data[152:156])==1
}
func threadNameNotification(e debugEvent)bool{
 if !firstChance(e)||binary.LittleEndian.Uint32(e.Data[:4])!=msVCThreadName||
  binary.LittleEndian.Uint32(e.Data[4:8])!=0||binary.LittleEndian.Uint32(e.Data[24:28])!=4{return false}
 typ:=binary.LittleEndian.Uint64(e.Data[32:40])
 name:=binary.LittleEndian.Uint64(e.Data[40:48])
 tid:=binary.LittleEndian.Uint64(e.Data[48:56])
 flags:=binary.LittleEndian.Uint64(e.Data[56:64])
 // WOW64 may sign-extend the special thread id -1 to 64 bits.
 return typ==0x1000&&name>=0x10000&&name<=0xffffffff&&
  (tid<=0xffffffff||tid==^uint64(0))&&flags==0
}
func(d *debugger) step(e debugEvent)(decision uintptr){
 switch e.Code{
 case 3:
  base:=binary.LittleEndian.Uint64(e.Data[24:32]);if base<=0xffffffff{d.base=uint32(base)}
  d.status.Verified=d.verify()
  if d.status.Verified{if !d.arm(e.TID){d.status.Failed++}}else{d.status.Status="Firma no verificada; original intacto"}
 case 2:if d.status.Verified{if !d.arm(e.TID){d.status.Failed++}}
 case 4:delete(d.returns,e.TID)
 case 1:
  code:=binary.LittleEndian.Uint32(e.Data[:4])
  defer func(){
   if decision!=unhandledEvent{return}
   d.status.UnhandledEvents++
   d.status.LastUnhandled=fmt.Sprintf("0x%08X",code)
   if !firstChance(e){
    d.status.LastChance=d.status.LastUnhandled
    d.report()
   }
  }()
  if threadNameNotification(e){
   d.status.ThreadNames++
   return continueEvent
  }
  if (code==0x80000003&&!d.initial)||(code==0x4000001f&&!d.wxinitial){
   if code==0x80000003{d.initial=true}else{d.wxinitial=true}
   if d.status.Verified&&d.arm(e.TID){d.status.Status="OPUS: esperando cadena SC3"}
   return continueEvent
  }
  if !d.status.Verified||(code!=0x80000004&&code!=0x4000001e){return unhandledEvent}
  h:=thread(e.TID);if h==0{return unhandledEvent};defer closeHandle(h)
  c,ok:=getContext(h);if !ok{return unhandledEvent}
  owned:=uint32(0);original:=c
  if c.Eip==d.base+hookRVA&&c.DR6&1!=0{owned|=1;d.enter(e.TID,&c)}
  if r,ok:=d.returns[e.TID];ok&&c.Eip==r.addr&&c.DR6&2!=0{owned|=2;d.leave(e.TID,&c)}
  if owned==0{return unhandledEvent}
  c.EFlags|=0x10000;c.DR6&^=owned
  if !setContext(h,&c){
   d.status.Failed++;_,ours:=d.returns[e.TID];delete(d.returns,e.TID)
   original.DR7&^=3;if owned&2!=0||ours{original.DR7&^=12};original.DR6&^=owned;original.EFlags|=0x10000
   if !setContext(h,&original){return unhandledEvent}
  }
 }
 return continueEvent
}
// A restarted game gets new process-owned addresses. The OPUS worker and
// catalogue are session-scoped; remote pointers never survive a game exit.
func(d *debugger) resetGame(){
 d.handle=0;d.pid=0;d.base=0;d.initial=false;d.wxinitial=false
 d.returns=map[uint32]returnCall{};d.nativePointers=nil
 d.strings=nil;d.arena=0;d.next=0;d.arenaBytes=0
}
// Attach is attempted only once, after an actual game window has appeared.
// A preflight can reject the native profile without ever attaching. No
// attempts to evade an application's debugger policy are made.
func (d *debugger) attachRunningGame(g gameProcess,idle func())string{
 h:=openProcess(g.pid,queryProcess|0x10)
 if h==0{return "read-unavailable"}
 d.handle=h;d.base=d.imageBase()
 verified:=d.verify()
 d.handle=0;closeHandle(h)
 if !verified{return "signature-unverified"}
 if !processRunning(g.handle){return "game-exited"}
 // Keep the game alive if the translator exits; do not start debugging its
 // launcher or any descendants. Only this existing process is attached.
 ok,_,_:=kernel32.NewProc("DebugActiveProcess").Call(uintptr(g.pid))
 if ok==0{return "attach-unavailable"}
 if ok,_,_:=kernel32.NewProc("DebugSetProcessKillOnExit").Call(0);ok==0{
  kernel32.NewProc("DebugActiveProcessStop").Call(uintptr(g.pid));return "attach-unavailable"
 }
 d.status.AttachState="attached"
 d.status.Status="OPUS: esperando cadena SC3";d.report()
 wait:=kernel32.NewProc("WaitForDebugEvent");cont:=kernel32.NewProc("ContinueDebugEvent")
 for{
  idle()
  var e debugEvent
  ok,_,err:=wait.Call(uintptr(unsafe.Pointer(&e)),50)
  if ok==0{
   if err==syscall.Errno(121)||err==syscall.Errno(258){if !processRunning(g.handle){return "game-exited"};continue}
   if !processRunning(g.handle){return "game-exited"}
   // An unexpected debug API failure is reported, not retried on the
   // game or its launcher. Windows owns event handles.
   d.status.Failed++;d.disarmThreads()
   kernel32.NewProc("DebugActiveProcessStop").Call(uintptr(g.pid));return "event-error"
  }
  code:=uintptr(continueEvent)
  if e.PID==g.pid{
   if e.Code==3{d.handle=uintptr(binary.LittleEndian.Uint64(e.Data[8:16]))}
   code=d.step(e)
  }else if e.Code==1{code=unhandledEvent}
  if e.Code==3||e.Code==6{
   f:=uintptr(binary.LittleEndian.Uint64(e.Data[:8]));if f!=^uintptr(0){closeHandle(f)}
  }
  ok,_,_ =cont.Call(uintptr(e.PID),uintptr(e.TID),code)
  if ok==0{
   d.status.Failed++;d.disarmThreads()
   kernel32.NewProc("DebugActiveProcessStop").Call(uintptr(g.pid));return "event-error"
  }
  if e.Code==5&&e.PID==g.pid{return "game-exited"}
  if e.Code==1&&!d.status.Verified&&(d.initial||d.wxinitial){
   if ok,_,_:=kernel32.NewProc("DebugActiveProcessStop").Call(uintptr(g.pid));ok!=0{return "signature-unverified"}
   // If Windows cannot detach yet, continue normal events without hooks.
  }
 }
}
// Clear only owned hardware slots on exceptional detach; never change the
// target's unrelated breakpoints. This runs only on a debug API failure.
func(d *debugger) disarmThreads(){
 snap,e:=syscall.CreateToolhelp32Snapshot(4,0);if e!=nil{return};defer syscall.CloseHandle(snap)
 type threadEntry struct{Size,Usage,ID,Owner uint32;Base,Delta int32;Flags uint32}
 var t threadEntry;t.Size=uint32(unsafe.Sizeof(t))
 first:=kernel32.NewProc("Thread32First");next:=kernel32.NewProc("Thread32Next")
 if ok,_,_:=first.Call(uintptr(snap),uintptr(unsafe.Pointer(&t)));ok==0{return}
 for{
  if t.Owner==d.pid{
   h,_,_:=kernel32.NewProc("OpenThread").Call(0x5a,0,uintptr(t.ID))
   if h!=0{
    suspended,_,_:=kernel32.NewProc("SuspendThread").Call(h)
    if uint32(suspended)!=0xffffffff{
     if c,ok:=getContext(h);ok{
      if c.DR[0]==d.base+hookRVA{c.DR7&^=3;c.DR[0]=0;c.DR6&^=1}
      if r,ok:=d.returns[t.ID];ok&&c.DR[1]==r.addr{c.DR7&^=12;c.DR[1]=0;c.DR6&^=2}
      setContext(h,&c)
     }
     kernel32.NewProc("ResumeThread").Call(h)
    }
    closeHandle(h)
   }
  }
  if ok,_,_:=next.Call(uintptr(snap),uintptr(unsafe.Pointer(&t)));ok==0{break}
 }
}
func debugGame(root string,rc install,d *debugger,startWorker func()error)error{
 game:=filepath.Join(root,rc.GameEXE)
 original:=filepath.Join(root,originalLauncher)
 if digest(original)!=originalLauncherSHA{return fmt.Errorf("IA_MAGES_LAUNCHER_ORIGINAL_NO_VERIFICADO")}
 d.root=root
 const mode="original-launcher-normal-v4"
 d.status=liveStatus{Schema:"ia-mages-live-v1",Profile:profile,State:"launcher",Status:"OPUS: esperando Start Game",LaunchMode:mode,AttachState:"not-attempted"}
 start:=time.Now()
 session:=map[string]any{"schema":"ia-mages-session-v1","state":"launcher","started_unix":start.Unix(),"profile":profile,"launch_mode":mode,"game_started":false,"window_ready":false}
 startedGame:=false
 abnormalExit:=false
 reportSession:=func(){jsonFile(filepath.Join(d.folder,"session.json"),session)}
 idle:=func(){d.pump();if time.Since(d.lastReport)>500*time.Millisecond{d.report();d.lastReport=time.Now()}}
 cb:=launchCallbacks{
  started:func(pid uint32){
   d.launcherPID=pid;d.status.LauncherPID=pid;session["launcher_pid"]=pid;session["pid"]=pid
   if e:=startWorker();e==nil{d.status.WorkerStarted=true}else{d.status.Status="OPUS no disponible; original conservado"}
   reportSession();d.report()
  },
  detected:func(g gameProcess){
   d.resetGame();d.pid=g.pid;d.status.GamePID=g.pid;d.status.Verified=false;d.status.State="game-starting";d.status.Status="Juego detectado; esperando su ventana"
   startedGame=true;session["state"]="game-starting";session["game_started"]=true;session["pid"]=g.pid;session["game_pid"]=g.pid
   reportSession();d.report()
  },
  ready:func(g gameProcess){
   d.status.WindowReady=true;d.status.State="running";d.status.Status="Juego abierto; comprobando SC3"
   session["window_ready"]=true;session["state"]="running";reportSession();d.report()
   outcome:=d.attachRunningGame(g,idle)
   session["attach_result"]=outcome
   if outcome!="game-exited"{
    d.status.AttachState=outcome;d.status.Verified=false
    d.status.Status="Traduccion nativa no disponible; juego original activo"
    d.handle=0;d.report();reportSession()
   }
  },
  gameExit:func(code string){
   session["exit_code"]=code
   session["thread_name_events"]=d.status.ThreadNames
   if d.status.LastChance!=""{session["last_chance_exception"]=d.status.LastChance}
   d.resetGame();d.status.State="exited"
   abnormalExit=code!=""&&code!="0x00000000"
   if abnormalExit{
    session["state"]="game-error"
    d.status.Status="Juego termino con codigo "+code
   }else if !d.status.WindowReady{d.status.Status="Juego salio antes de abrir su ventana"}else if d.status.AttachState=="attached"{d.status.Status="Juego cerrado"}else{d.status.Status="Juego cerrado; traduccion nativa no disponible"}
   reportSession();d.report()
  },
  launcherExit:func(code string){session["launcher_exit_code"]=code;reportSession()},
  idle:idle,
 }
 err:=observeOriginalLauncher(original,nil,root,game,exeSHA,20*time.Second,time.Second,gameWindow,cb)
 d.status.State="exited";session["state"]="exited"
 if abnormalExit{session["state"]="game-error"}
 if err!=nil{d.status.Status="Error de inicio; original conservado";d.status.Failed++;session["state"]="error";session["error"]=err.Error()}else if !startedGame{d.status.Status="Launcher cerrado sin iniciar juego";session["state"]="launcher-closed"}
 session["duration_ms"]=time.Since(start).Milliseconds();reportSession();d.report()
 return err
}
