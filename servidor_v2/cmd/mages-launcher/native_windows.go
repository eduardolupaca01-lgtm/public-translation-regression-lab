//go:build windows && amd64
package main
import("bytes";"encoding/binary";"encoding/hex";"encoding/json";"fmt";"io";"os";"path/filepath";"syscall";"time";"unsafe")
var kernel32=syscall.NewLazyDLL("kernel32.dll")
const (continueEvent=0x10002;unhandledEvent=0x80010001)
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
}
type progress struct{Scenes,Eligible,Cached,New,Rejected,Ready,Errors int;State,Reason string}
type returnCall struct{addr,esp,fid,index uint32;rec record}
type debugger struct{
 handle uintptr;pid,base,launcherPID uint32;ipc,folder string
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
func(d *debugger) verify()bool{
 if d.base==0||d.base>0xff000000{return false}
 b:=d.read(d.base+hookRVA,22)
 return len(b)==22&&bytes.Equal(b[:8],[]byte{0x55,0x8b,0xec,0x8b,0x45,0x08,0x56,0x8b})&&bytes.Equal(b[14:],[]byte{0x0f,0xb6,0x4e,0x07,0x0f,0xb6,0x46,0x06})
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
  if jsonFile(filepath.Join(d.ipc,"requests",id+".json"),map[string]any{"id":id,"file":r.fid,"index":r.index}){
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
func(d *debugger) step(e debugEvent)uintptr{
 switch e.Code{
 case 3:
  base:=binary.LittleEndian.Uint64(e.Data[24:32]);if base<=0xffffffff{d.base=uint32(base)}
  d.status.Verified=d.verify()
  if d.status.Verified{if !d.arm(e.TID){d.status.Failed++}}else{d.status.Status="Firma no verificada; original intacto"}
 case 2:if d.status.Verified{if !d.arm(e.TID){d.status.Failed++}}
 case 4:delete(d.returns,e.TID)
 case 1:
  code:=binary.LittleEndian.Uint32(e.Data[:4])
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
func debugGame(root string,rc install,d *debugger,startWorker func()error)error{
 game:=filepath.Join(root,rc.GameEXE)
 original:=filepath.Join(root,originalLauncher)
 if digest(original)!=originalLauncherSHA{return fmt.Errorf("IA_MAGES_LAUNCHER_ORIGINAL_NO_VERIFICADO")}
 d.status=liveStatus{Schema:"ia-mages-live-v1",Profile:profile,State:"launcher",Status:"OPUS: esperando Start Game",LaunchMode:"original-launcher-v2"}
 start:=time.Now()
 session:=map[string]any{"schema":"ia-mages-session-v1","state":"launcher","started_unix":start.Unix(),"profile":profile,"launch_mode":"original-launcher-v2","game_started":false}
 // Only the verified Game.exe child may receive native SC3 breakpoints.
 // All other descendants are passed through with the normal exception policy.
 passive:=map[uint32]*initialBreaks{}
 startedGame:=false
 reportSession:=func(){jsonFile(filepath.Join(d.folder,"session.json"),session)}
 onStart:=func(pid uint32){
  d.launcherPID=pid;d.status.LauncherPID=pid;session["launcher_pid"]=pid;session["pid"]=pid
  if e:=startWorker();e==nil{d.status.WorkerStarted=true}else{d.status.Status="OPUS no disponible; original conservado"}
  reportSession();d.report()
 }
 onEvent:=func(e debugEvent)uintptr{
  if e.Code==3&&e.PID!=d.launcherPID&&d.pid==0&&verifiedGameEvent(e,game,exeSHA){
   d.resetGame();d.handle=uintptr(binary.LittleEndian.Uint64(e.Data[8:16]));d.pid=e.PID
   d.status.GamePID=e.PID;d.status.Verified=false;d.status.State="running";d.status.Status="OPUS en segundo plano"
   startedGame=true;session["state"]="running";session["game_started"]=true;session["pid"]=e.PID;session["game_pid"]=e.PID
   reportSession();d.report()
  }
  if d.pid!=0&&e.PID==d.pid{
   code:=d.step(e)
   if e.Code==5{
    session["exit_code"]=fmt.Sprintf("0x%08X",binary.LittleEndian.Uint32(e.Data[:4]))
    d.resetGame();d.status.State="launcher";d.status.Status="Juego cerrado"
    session["state"]="game-exited";reportSession();d.report()
   }
   return code
  }
  // The original launcher (including the settings/update UI) executes
  // unchanged. Consume only the initial debugger breakpoints per process.
  if e.Code==3{passive[e.PID]=&initialBreaks{}}
  code:=uintptr(continueEvent)
  if e.Code==1{
   if b:=passive[e.PID];b!=nil{code=b.exception(binary.LittleEndian.Uint32(e.Data[:4]))}else{code=unhandledEvent}
  }
  if e.Code==5{delete(passive,e.PID);if e.PID==d.launcherPID{
   session["launcher_exit_code"]=fmt.Sprintf("0x%08X",binary.LittleEndian.Uint32(e.Data[:4]));reportSession()
  }}
  return code
 }
 idle:=func(){d.pump();if time.Since(d.lastReport)>500*time.Millisecond{d.report();d.lastReport=time.Now()}}
 err:=superviseDebugTree(original,nil,root,3*time.Second,onStart,onEvent,idle)
 d.status.State="exited";session["state"]="exited"
 if err!=nil{d.status.Status="Error de supervision; original conservado";d.status.Failed++;session["state"]="error";session["error"]=err.Error()}else if !startedGame{d.status.Status="Launcher cerrado sin iniciar juego";session["state"]="launcher-closed"}
 session["duration_ms"]=time.Since(start).Milliseconds();reportSession();d.report()
 return err
}
