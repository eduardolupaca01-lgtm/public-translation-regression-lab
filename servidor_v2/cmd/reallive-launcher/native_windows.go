//go:build windows && amd64
package main
import("bytes";"encoding/binary";"encoding/hex";"encoding/json";"fmt";"io";"os";"os/exec";"path/filepath";"syscall";"time";"unsafe")
var kernel32=syscall.NewLazyDLL("kernel32.dll")
const (continueEvent=0x10002;unhandledEvent=0x80010001;msVCThreadName=0x406d1388)
const hookRVA uint32=0xe9dee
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
 Schema string `json:"schema"`;Revision string `json:"revision"`;Profile string `json:"profile"`;State string `json:"state"`;Status string `json:"status"`;GamePID uint32 `json:"game_pid"`
 Verified bool `json:"native_verified"`;WorkerStarted bool `json:"worker_requested"`;Calls int `json:"captured"`;Applied int `json:"native_replacements"`;Pending int `json:"pending"`;Unsupported int `json:"unsupported"`;Failed int `json:"failed"`
 ExpansionVerified bool `json:"native_expansion_verified"`;Expanded int `json:"native_expanded"`;ExpansionFallback int `json:"expansion_fallback"`;TargetRejected int `json:"target_rejected"`
 ChoiceHits int `json:"choice_breakpoint_hits"`;ChoiceGuards int `json:"choice_guard_skipped"`;ChoiceUnknown int `json:"choice_uncatalogued"`;ChoiceLastGuard string `json:"choice_last_guard"`;ChoiceArmConflicts int `json:"choice_slot_conflicts"`
 ChoiceVerified bool `json:"native_choices_verified"`;ChoiceCaptured int `json:"choice_captured"`;ChoiceApplied int `json:"choice_applied"`;ChoicePending int `json:"choice_pending"`;ChoiceFallback int `json:"choice_fallback"`
 WindowReady bool `json:"window_ready"`;AttachState string `json:"attach_state"`;ThreadNames int `json:"thread_name_events"`;UnhandledEvents int `json:"unhandled_exceptions"`
}
type progress struct{Scenes,Eligible,Unique,Cached,New,Ready,Rejected,Errors int;CapacityRejected int `json:"capacity_rejected"`;ExpandedReady int `json:"expanded_ready"`;CapturedReady int `json:"captured_ready"`;CapturedPending int `json:"captured_pending"`;ChoiceCatalog int `json:"choice_catalog"`;ChoiceUnique int `json:"choice_unique"`;ChoiceReady int `json:"choice_ready"`;ExtraDialogues int `json:"extra_dialogues"`;MaxBatch int `json:"max_batch"`;LastError string `json:"last_error"`;CacheEntries int `json:"cache_entries"`;State,Reason string}
type translationResult struct{ID,Hex string;TextHex string `json:"text_hex"`;Rejected string `json:"rejected"`}
type warmResults struct{Revision string `json:"revision"`;GameSHA string `json:"game_sha"`;Results map[string]translationResult `json:"results"`}
type debugger struct{
 handle uintptr;pid,base uint32;ipc,folder,root string
 status liveStatus;progress progress;lastProgress,lastReport time.Time
 initial,wxinitial,disabled bool
 requested,pending,applied map[string]bool;rejected,fallback,expandedApplied map[string]bool;expansions map[uint32]expansion;expansionDisabled bool;lastWait time.Time;catalog map[string]bool;catalogCheck time.Time
 choiceScratch map[uint32]uint32;choiceCopies map[uint32]choiceCopy;choiceRequests,choiceApplied,choiceFailed map[string]bool
 warm map[string]translationResult;warmChecked bool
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
func(d *debugger) report(){jsonFile(filepath.Join(d.folder,"live.json"),d.status)}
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
  if m.Base<=0xffffffff&&regularSameFile(syscall.UTF16ToString(m.Path[:]),filepath.Join(d.root,"SiglusEngine_Steam.exe")){return uint32(m.Base)}
 }
 return 0
}
func(d *debugger) verify()bool{
 if d.base==0||d.base>0xff000000{return false}
 return bytes.Equal(d.read(d.base+hookRVA,14),[]byte{0x6a,0,0x6a,0,0x6a,3,0x53,0x8b,0xd7,0xe8,0xe4,0x4c,0,0})&&
 bytes.Equal(d.read(d.base+0xe9e19,6),[]byte{0xff,6,0x83,0x77,0x24,1})&&
 bytes.Equal(d.read(d.base+0xe9f54,11),[]byte{0x3c,0x2c,0x75,9,0x8d,0x42,1,0x8b,0xd9,0x89,6})
}
func(d *debugger) arm(tid uint32)bool{
 h:=thread(tid);if h==0{return false};defer closeHandle(h)
 c,ok:=getContext(h);if !ok{return false}
 if c.DR7&3!=0&&c.DR[0]!=d.base+hookRVA{return false}
 c.DR[0]=d.base+hookRVA;c.DR7=(c.DR7&^uint32(0x000f0003))|1;c.DR6&^=1
 if d.status.ChoiceVerified&&c.DR7&12==0{
  c.DR[1]=d.base+choiceRVA;c.DR7=(c.DR7&^uint32(0x00f0000c))|4;c.DR6&^=2
 }else if d.status.ChoiceVerified&&c.DR[1]!=d.base+choiceRVA&&c.DR[1]!=d.base+choiceLengthRVA{d.status.ChoiceArmConflicts++}
 return setContext(h,&c)
}
// MEMORY_BASIC_INFORMATION for the 64-bit supervisor. Never change page
// protections or write executable/mapped data, even if the text matches.
type memoryInfo struct{Base,AllocationBase uintptr;AllocationProtect uint32;Partition uint16;_ uint16;RegionSize uintptr;State,Protect,Type uint32;_ uint32}
func(d *debugger) privateSpan(addr uint32)int{
 var m memoryInfo
 n,_,_:=kernel32.NewProc("VirtualQueryEx").Call(d.handle,uintptr(addr),uintptr(unsafe.Pointer(&m)),unsafe.Sizeof(m))
 if n!=unsafe.Sizeof(m)||m.State!=0x1000||m.Type!=0x20000||m.Protect!=4||uintptr(addr)<m.Base||uintptr(addr)-m.Base>=m.RegionSize{return 0}
 rem:=m.RegionSize-(uintptr(addr)-m.Base);if rem>uintptr(maxSource+len(suffix)){rem=uintptr(maxSource+len(suffix))};return int(rem)
}
// Update counts by unique verified source, not debugger event count.
func(d *debugger) appliedText(id string,expanded bool){
 d.clearPending(id)
 if !d.applied[id]{d.applied[id]=true;d.status.Applied++}
 if expanded{
  if d.expandedApplied==nil{d.expandedApplied=map[string]bool{}}
  if !d.expandedApplied[id]{d.expandedApplied[id]=true;d.status.Expanded++}
 }
 d.status.Status="Espanol en texto nativo"
}
func(d *debugger) rejectText(id string){
 if d.rejected==nil{d.rejected=map[string]bool{}}
 if !d.rejected[id]{d.rejected[id]=true;d.status.TargetRejected++}
 d.clearPending(id)
}
func(d *debugger) clearPending(id string){
 if d.pending[id]&&d.choiceRequests[id]{d.status.ChoicePending--}
 delete(d.pending,id);d.status.Pending=len(d.pending)
}
func(d *debugger) findResult(id string,choice bool)(translationResult,bool){
 var v translationResult
 if (d.catalog!=nil&&!d.catalog[id])||d.rejected[id]{return v,false}
 fresh:=!d.requested[id]
 if fresh{
  // Early captures are queued, never applied without a verified result.
  if d.catalog==nil&&len(d.requested)>=16384{return v,false}
  if !jsonFile(filepath.Join(d.ipc,"requests",id+".json"),map[string]any{"id":id,"seq":d.status.Calls+1}){return v,false}
  d.requested[id]=true;d.status.Calls++
  if choice{if d.choiceRequests==nil{d.choiceRequests=map[string]bool{}};d.choiceRequests[id]=true;d.status.ChoiceCaptured++}
 }
 if cached,ok:=d.warm[id];ok&&cached.ID==id&&cached.Rejected==""{return cached,true}
 path:=filepath.Join(d.ipc,"results",id+".json")
 ready:=func()bool{return d.catalog!=nil&&readJSON(path,maxSource*4+512,&v)&&v.ID==id}
 found:=ready()
 // Give an active menu a slightly longer opportunity once OPUS is ready.
 // No startup gate, no indefinite waits, no model load on the game thread.
 if !found&&fresh&&d.progress.State=="running"&&d.progress.Ready>0&&time.Since(d.lastWait)>time.Second{
  d.lastWait=time.Now();delay:=150*time.Millisecond;if choice{delay=500*time.Millisecond};deadline:=d.lastWait.Add(delay)
  for time.Now().Before(deadline){time.Sleep(25*time.Millisecond);if ready(){found=true;break}}
 }
 if !found{
  if !d.pending[id]&&choice{d.status.ChoicePending++}
  d.pending[id]=true;d.status.Pending=len(d.pending);return v,false
 }
 if v.Rejected!=""{d.rejectText(id);return v,false}
 return v,true
}
func decodeBody(v translationResult)([]byte,bool){
 body,e:=hex.DecodeString(v.TextHex);return body,e==nil&&validText(body)
}
func(d *debugger) enter(tid uint32,h uintptr,c *wowContext)bool{
 if d.disabled||c.Eax&255!=0x22||c.Edi>0xffffffd0||c.Esi!=c.Edi+0x20{return false}
 pc:=d.read(c.Esi,4);q:=d.read(c.Edi+0x24,4)
 if len(pc)!=4||len(q)!=4||binary.LittleEndian.Uint32(pc)!=c.Edx||binary.LittleEndian.Uint32(q)!=0{return false}
 span:=d.privateSpan(c.Edx);if span<12{return false}
 b:=d.read(c.Edx,span);raw:=sourceSlot(b)
 if raw==nil{return false}
 id:=key(raw)
 v,ok:=d.findResult(id,false);if !ok{return false}
 target,e:=hex.DecodeString(v.Hex)
 body,ok:=decodeBody(v)
 if e!=nil||!ok{d.rejectText(id);d.status.Unsupported++;return false}
 if !bytes.Equal(d.read(c.Edx,len(raw)+len(suffix)),b[:len(raw)+len(suffix)]){return false}
 if len(target)==0{
  if d.beginExpansion(tid,h,c,id,raw,body,b[len(raw):len(raw)+len(suffix)]){return true}
  if d.fallback==nil{d.fallback=map[string]bool{}}
  if !d.fallback[id]{d.fallback[id]=true;d.status.ExpansionFallback++}
  d.rejectText(id);return false
 }
 if !validSlot(raw,target){d.rejectText(id);d.status.Unsupported++;return false}
 // All debuggee threads are stopped. Preserve every scene offset.
 if !d.write(c.Edx,target){
  d.status.Failed++;d.disabled=true
  if !d.write(c.Edx,raw){d.status.Status="Error de restauracion en memoria"}else{d.status.Status="Escritura no verificada; original conservado"}
  return false
 }
 d.appliedText(id,false);return false
}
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
func(d *debugger) step(e debugEvent)uintptr{
 switch e.Code{
 case 3:
  base:=binary.LittleEndian.Uint64(e.Data[24:32]);if base<=0xffffffff{d.base=uint32(base)}
  d.status.Verified=d.verify();d.status.ExpansionVerified=d.verifyExpansion();d.status.ChoiceVerified=d.verifyChoices();if d.status.Verified&&!d.arm(e.TID){d.status.Failed++}
 case 4:delete(d.expansions,e.TID);delete(d.choiceCopies,e.TID)
 case 2:if d.status.Verified&&!d.arm(e.TID){d.status.Failed++}
 case 1:
  code:=binary.LittleEndian.Uint32(e.Data[:4])
  if threadNameNotification(e){d.status.ThreadNames++;return continueEvent}
  if (code==0x80000003&&!d.initial)||(code==0x4000001f&&!d.wxinitial){
   if code==0x80000003{d.initial=true}else{d.wxinitial=true}
   if d.status.Verified{d.arm(e.TID)}
   return continueEvent
  }
  if d.status.Verified&&(code==0x80000004||code==0x4000001e){
   h:=thread(e.TID);if h==0{return unhandledEvent};defer closeHandle(h)
   c,ok:=getContext(h)
   if ok&&d.status.ChoiceVerified&&c.DR6&2!=0&&c.DR[1]==c.Eip&&(c.Eip==d.base+choiceRVA||c.Eip==d.base+choiceLengthRVA){
    if c.DR6&0xd!=0{return unhandledEvent}
    original:=c
    var p choiceCopy;var begun,finished bool
    if c.Eip==d.base+choiceRVA{
     p,begun=d.choiceEnter(e.TID,&c)
    }else{
     if saved,exists:=d.choiceCopies[e.TID];exists{p=saved;finished=d.choiceFinish(p,&c)}
     delete(d.choiceCopies,e.TID);c.DR[1]=d.base+choiceRVA
    }
    c.EFlags|=0x10000;c.DR6&^=2
    if setContext(h,&c){
     if begun{if d.choiceCopies==nil{d.choiceCopies=map[uint32]choiceCopy{}};d.choiceCopies[e.TID]=p}
     if finished{
      if d.choiceApplied==nil{d.choiceApplied=map[string]bool{}}
      if !d.choiceApplied[p.id]{d.choiceApplied[p.id]=true;d.status.ChoiceApplied++}
      d.appliedText(p.id,false)
     }else if !begun&&p.id!=""{d.choiceFallback(p.id)}
     return continueEvent
    }
    // On failure, resume the unmodified copy or its normal metadata
    // instruction. Both paths have a capacity of at least the old length.
    d.status.Failed++;if p.id!=""{d.choiceFallback(p.id)}
    original.EFlags|=0x10000;original.DR6&^=2;original.DR[1]=d.base+choiceRVA
    if setContext(h,&original){return continueEvent}
    original.DR7&^=12;if setContext(h,&original){return continueEvent}
    return unhandledEvent
   }
   if ok&&c.Eip==d.base+hookRVA&&c.DR6&1!=0{
    // Do not suppress somebody else's simultaneous breakpoint.
    if c.DR6&0xe!=0{return unhandledEvent}
    p,inFlight:=d.expansions[e.TID]
    handled,expanded:=false,false
    begun:=false
    if inFlight{handled,expanded=d.expansionReturn(e.TID,&c)}else{begun=d.enter(e.TID,h,&c)}
    c.EFlags|=0x10000;c.DR6&^=1
    if setContext(h,&c)||(c.Flags==0x1003f&&func()bool{c.Flags=0x10017;return setContext(h,&c)}()){
     if handled{
      if expanded{d.appliedText(p.id,true)}else if _,still:=d.expansions[e.TID];!still{d.rejectText(p.id)}
     }
     return continueEvent
    }
    d.status.Failed++
    if begun{
     // Allocation has not been run: cancel the synthetic call entirely.
     p=d.expansions[e.TID];delete(d.expansions,e.TID)
     d.write(p.frameAddr,p.frameOld);d.expansionDisabled=true;d.status.ExpansionFallback++;d.rejectText(p.id)
     c=d.resumeExpansion(p,false);c.Flags=0x10017
     if setContext(h,&c){return continueEvent}
    }
    // Never disarm our return breakpoint in the middle of a native call.
    if inFlight{return unhandledEvent}
    c.DR7&^=3;if setContext(h,&c){return continueEvent}
   }
  }
  d.status.UnhandledEvents++;return unhandledEvent
 }
 return continueEvent
}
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
 d.status.Status="OPUS: esperando dialogo nativo";d.report()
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
   d.status.Failed++;if len(d.expansions)>0||len(d.choiceCopies)>0{continue};d.disarmThreads()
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
  if e.Code==1&&len(d.expansions)==0&&len(d.choiceCopies)==0&&(!d.status.Verified||d.disabled)&&(d.initial||d.wxinitial){
   d.disarmThreads()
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
      if c.DR[1]==d.base+choiceRVA||c.DR[1]==d.base+choiceLengthRVA{c.DR7&^=12;c.DR[1]=0;c.DR6&^=2}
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
 game:=filepath.Join(root,rc.GameEXE);d.root=root
 d.status=liveStatus{Schema:"ia-reallive-live-v1",Revision:revision,Profile:profile,State:"starting",Status:"Juego iniciando normalmente",AttachState:"not-attempted"}
 start:=time.Now()
 session:=map[string]any{"schema":"ia-reallive-session-v1","state":"starting","profile":profile,"revision":revision,"started_unix":start.Unix(),"window_ready":false}
 report:=func(){jsonFile(filepath.Join(d.folder,"session.json"),session);d.report()}
 list,e:=processList();if e!=nil{return fmt.Errorf("IA_REALLIVE_LISTA_PROCESOS")}
 for _,p:=range list{if p.name=="SiglusEngine_Steam.exe"{h:=openProcess(p.pid,queryProcess);if h!=0{same:=regularSameFile(processImage(h),game);closeHandle(h);if same{return fmt.Errorf("IA_REALLIVE_JUEGO_ABIERTO")}}}}
 // Direct normal startup; no Steam bypass, no suspended or debug creation.
 cmd:=exec.Command(game);cmd.Dir=root
 if e:=cmd.Start();e!=nil{return fmt.Errorf("IA_REALLIVE_INICIO_FALLO")}
 go func(){_ =cmd.Wait()}()
 d.pid=uint32(cmd.Process.Pid);d.status.GamePID=d.pid;session["pid"]=d.pid
 h:=openProcess(d.pid,queryProcess);if h==0{return fmt.Errorf("IA_REALLIVE_PROCESO_NO_DISPONIBLE")};defer closeHandle(h)
 if !regularSameFile(processImage(h),game){return fmt.Errorf("IA_REALLIVE_PROCESO_NO_VERIFICADO")}
 d.status.WorkerStarted=startWorker()==nil;report()
 idle:=func(){
  if !d.warmChecked{
   d.warmChecked=true;var w warmResults
   if readJSON(filepath.Join(d.folder,"cache","native-ready-v4.json"),64<<20,&w)&&w.Revision==revision&&w.GameSHA==exeSHA&&len(w.Results)<=100000{d.warm=w.Results}
  }
  if d.catalog==nil&&time.Since(d.catalogCheck)>500*time.Millisecond{
   d.catalogCheck=time.Now()
   path:=filepath.Join(d.ipc,"catalog.bin")
   if st,e:=os.Lstat(path);e==nil&&st.Mode().IsRegular()&&st.Size()>0&&st.Size()<=4<<20&&st.Size()%32==0{
    if b,e:=os.ReadFile(path);e==nil&&len(b)==int(st.Size()){
     m:=make(map[string]bool,len(b)/32);for i:=0;i<len(b);i+=32{m[hex.EncodeToString(b[i:i+32])]=true};d.catalog=m
     for id:=range d.pending{if !m[id]{d.clearPending(id);d.status.Unsupported++}}
    }
   }
  }
  d.pump();if time.Since(d.lastReport)>500*time.Millisecond{d.report();d.lastReport=time.Now()}
 }
 for processRunning(h){
  idle()
  if gameWindow(d.pid){
   d.status.WindowReady=true;d.status.State="running";session["window_ready"]=true;session["state"]="running";report()
   // Let the first native window settle, then verify this exact process.
   time.Sleep(350*time.Millisecond)
   if processRunning(h){outcome:=d.attachRunningGame(gameProcess{pid:d.pid,handle:h},idle);session["attach_result"]=outcome
    if outcome!="game-exited"{d.status.AttachState=outcome;d.status.Verified=false;d.status.Status="Traduccion nativa no disponible; juego original activo";report()}}
   for processRunning(h){idle();time.Sleep(50*time.Millisecond)}
   break
  }
  time.Sleep(50*time.Millisecond)
 }
 d.status.State="exited";d.status.Status="Juego cerrado";session["state"]="exited";session["exit_code"]=exitCode(h);session["duration_ms"]=time.Since(start).Milliseconds();report();return nil
}
