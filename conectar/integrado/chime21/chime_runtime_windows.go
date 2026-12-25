//go:build windows
package main

// Exact executable profile only. No hooks, injected code, new remote
// allocations, executable-page changes, pointer or descriptor writes.
// All catalogue writes are confined to the verified private reserved slots.
import("bytes";"encoding/binary";"path/filepath";"strings";"syscall";"time";"unsafe")
type chimeModule struct{Size,ModuleID,PID,GlobalUsage,ProcessUsage uint32;Base uintptr;ImageSize uint32;Handle uintptr;Name [256]uint16;Path [260]uint16}
type chimeThread struct{Size,Usage,ID,PID uint32;BasePriority,DeltaPriority int32;Flags uint32}
type chimeLive struct{handle,base uintptr;pid uint32;slots []chimeSlot;count int;applied map[int]string;state string}
func chimeCloseHandle(h uintptr){if h!=0{probeKernel32.NewProc("CloseHandle").Call(h)}}
func chimePtr(b []byte)uintptr{return uintptr(binary.LittleEndian.Uint64(b))}
func chimeAddress(a uintptr)bool{return a>=0x10000&&uint64(a)<0x0000800000000000}
func (l *chimeLive) read(a uintptr,n int)[]byte{
 if !chimeAddress(a)||n<1||n>1<<20||!chimeAddress(a+uintptr(n)){return nil}
 b:=make([]byte,n);var got uintptr
 ok,_,_:=probeKernel32.NewProc("ReadProcessMemory").Call(l.handle,a,uintptr(unsafe.Pointer(&b[0])),uintptr(n),uintptr(unsafe.Pointer(&got)))
 if ok==0||got!=uintptr(n){return nil};return b
}
// The native domain setter and registry duplicate domain names into
// separate allocations; compare bounded C-string contents, not addresses.
func(l *chimeLive) domain(a uintptr)string{
 if !chimeAddress(a){return ""}
 var out []byte
 for i:=0;i<128;i++{b:=l.read(a+uintptr(i),1);if b==nil{return ""};if b[0]==0{return string(out)};if b[0]<32||b[0]>126{return ""};out=append(out,b[0])}
 return ""
}
func (l *chimeLive) ptr(a uintptr)uintptr{b:=l.read(a,8);if b==nil{return 0};return chimePtr(b)}
func chimeOpenLive(pid uint32,exe string,slots []chimeSlot,count int)(*chimeLive,string){
 if len(slots)<16{return nil,"slots-insufficient"}
 handle,_,_:=probeKernel32.NewProc("OpenProcess").Call(0x1000|0x10|0x20|0x8,0,uintptr(pid))
 if handle==0{return nil,"process-access-denied"}
 l:=&chimeLive{handle:handle,pid:pid,slots:slots,count:count,applied:map[int]string{},state:"waiting-catalog"}
 fail:=func(s string)(*chimeLive,string){chimeCloseHandle(handle);return nil,s}
 var buf [32768]uint16;n:=uint32(len(buf));ok,_,_:=probeKernel32.NewProc("QueryFullProcessImageNameW").Call(handle,0,uintptr(unsafe.Pointer(&buf[0])),uintptr(unsafe.Pointer(&n)))
 if ok==0||!strings.EqualFold(filepath.Clean(syscall.UTF16ToString(buf[:])),filepath.Clean(exe)){return fail("process-image-mismatch")}
 snap,_,_:=probeKernel32.NewProc("CreateToolhelp32Snapshot").Call(0x8|0x10,uintptr(pid))
 if snap==^uintptr(0){return fail("module-not-ready")}
 defer chimeCloseHandle(snap)
 var m chimeModule;m.Size=uint32(unsafe.Sizeof(m))
 ok,_,_ = probeKernel32.NewProc("Module32FirstW").Call(snap,uintptr(unsafe.Pointer(&m)))
 if ok==0||m.ImageSize<0xcc0000||!strings.EqualFold(filepath.Clean(syscall.UTF16ToString(m.Path[:])),filepath.Clean(exe)){return fail("module-not-ready")}
 l.base=m.Base
 sig:=[]byte{0x48,0x8b,0xc4,0x57,0x41,0x54,0x41,0x55,0x41,0x56,0x41,0x57,0x48,0x83,0xec,0x70}
 if !bytes.Equal(l.read(l.base+0x72c530,len(sig)),sig){return fail("native-profile-mismatch")}
 return l,l.state
}
func(l *chimeLive) close(){chimeCloseHandle(l.handle)}
func(l *chimeLive) stringAt(a uintptr,n int)(uintptr,[]byte){
 d:=l.read(a,32);if d==nil||n<0||n>32768{return 0,nil}
 size,cap:=binary.LittleEndian.Uint64(d[16:]),binary.LittleEndian.Uint64(d[24:])
 if size!=uint64(n)||cap<size||cap>1<<20{return 0,nil}
 if cap<16{return a,append([]byte(nil),d[:n+1]...)}
 ptr:=chimePtr(d);return ptr,l.read(ptr,n+1)
}
func(l *chimeLive) verifySlot(keys,vals uintptr,s chimeSlot,target string)(uintptr,bool){
 _,k:=l.stringAt(keys+uintptr(s.ID)*32,len(s.Key));if !bytes.Equal(k,append([]byte(s.Key),0)){return 0,false}
 addr,b:=l.stringAt(vals+uintptr(s.ID)*32,s.Size)
 return addr,bytes.Equal(b,s.bytes(target))&&chimeAddress(addr)
}
func(l *chimeLive) locate()(uintptr,uintptr,bool){
 head:=l.ptr(l.base+0xcb7b70);dom:=l.ptr(l.base+0xcbcba8)
 if !chimeAddress(head)||!chimeAddress(dom){return 0,0,false};domain:=l.domain(dom);if domain==""{return 0,0,false}
 root:=l.ptr(head+8);stack:=[]uintptr{root};seen:=map[uintptr]bool{}
 for len(stack)>0&&len(seen)<64{
  a:=stack[len(stack)-1];stack=stack[:len(stack)-1]
  if !chimeAddress(a)||seen[a]||a==head{continue};seen[a]=true
  d:=l.read(a,48);if d==nil||d[0x19]!=0{continue}
  stack=append(stack,chimePtr(d),chimePtr(d[16:]))
  if l.domain(chimePtr(d[32:]))!=domain{continue}
  c:=l.read(chimePtr(d[40:]),24);if c==nil||int(binary.LittleEndian.Uint32(c))!=l.count{continue}
  k,v:=chimePtr(c[8:]),chimePtr(c[16:])
  if !chimeAddress(k)||!chimeAddress(v){continue}
  good:=true
  for i:=0;i<16;i++{s:=l.slots[i*(len(l.slots)-1)/15];target:=s.Initial;if t,ok:=l.applied[s.ID];ok{target=t};if _,ok:=l.verifySlot(k,v,s,target);!ok{good=false;break}}
  if good{return k,v,true}
 }
 return 0,0,false
}
// Suspend only threads belonging to the verified child process, with an
// unconditional resume for each successful suspend. No system-wide freeze.
func(l *chimeLive) paused(f func(time.Time))bool{
 snap,_,_:=probeKernel32.NewProc("CreateToolhelp32Snapshot").Call(4,0);if snap==^uintptr(0){return false};defer chimeCloseHandle(snap)
 var t chimeThread;t.Size=uint32(unsafe.Sizeof(t))
 ok,_,_:=probeKernel32.NewProc("Thread32First").Call(snap,uintptr(unsafe.Pointer(&t)))
 var handles []uintptr
 defer func(){for i:=len(handles)-1;i>=0;i--{probeKernel32.NewProc("ResumeThread").Call(handles[i]);chimeCloseHandle(handles[i])}}()
 start:=time.Now()
 for ok!=0{
  if t.PID==l.pid{
   h,_,_:=probeKernel32.NewProc("OpenThread").Call(0x2|0x800,0,uintptr(t.ID));if h==0{return false}
   pid,_,_:=probeKernel32.NewProc("GetProcessIdOfThread").Call(h);if uint32(pid)!=l.pid{chimeCloseHandle(h);return false}
   prev,_,_:=probeKernel32.NewProc("SuspendThread").Call(h);if uint32(prev)==0xffffffff{chimeCloseHandle(h);return false}
   handles=append(handles,h);if len(handles)>128||time.Since(start)>40*time.Millisecond{return false}
  }
  t.Size=uint32(unsafe.Sizeof(t));ok,_,_=probeKernel32.NewProc("Thread32Next").Call(snap,uintptr(unsafe.Pointer(&t)))
 }
 if len(handles)==0{return false}
 f(start);return true
}
func(l *chimeLive) update(targets map[string]string)(int,string){
 if len(targets)==0{return 0,"waiting-translations"}
 _,_,ok:=l.locate();if !ok{return 0,"catalog-not-verified"}
 var pending []chimeSlot
 for _,s:=range l.slots{t,ok:=targets[s.Source];if !ok||t==s.Initial||l.applied[s.ID]==t||len(t)>=s.Size-len(s.Marker)||strings.ContainsRune(t,0){continue};pending=append(pending,s);if len(pending)>=16{break}}
 if len(pending)==0{return 0,"catalog-verified"}
 changed:=0;state:="catalog-verified"
 if !l.paused(func(start time.Time){
  keys,vals,ok:=l.locate();if !ok{state="catalog-changed";return}
  for _,s:=range pending{
   if time.Since(start)>45*time.Millisecond{break}
   old:=s.Initial;if t,ok:=l.applied[s.ID];ok{old=t}
   addr,ok:=l.verifySlot(keys,vals,s,old);if !ok{state="slot-mismatch";break}
   target:=targets[s.Source];if !chimeValidTarget(s.Source,target){state="target-invalid";break};b:=s.bytes(target);front:=b[:s.Size-len(s.Marker)]
   var n uintptr
   okWrite,_,_:=probeKernel32.NewProc("WriteProcessMemory").Call(l.handle,addr,uintptr(unsafe.Pointer(&front[0])),uintptr(len(front)),uintptr(unsafe.Pointer(&n)))
   if okWrite==0||n!=uintptr(len(front))||!bytes.Equal(l.read(addr,len(b)),b){
    // Best-effort restore within the same validated allocation if failed.
    oldBytes:=s.bytes(old);restore:=oldBytes[:len(front)]
    probeKernel32.NewProc("WriteProcessMemory").Call(l.handle,addr,uintptr(unsafe.Pointer(&restore[0])),uintptr(len(restore)),uintptr(unsafe.Pointer(&n)))
    state="write-unverified";break
   }
   l.applied[s.ID]=target;changed++
  }
 }){return 0,"thread-pause-unavailable"}
 if changed>0&&state=="catalog-verified"{state="catalog-updated"}
 return changed,state
}
