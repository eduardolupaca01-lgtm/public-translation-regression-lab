//go:build windows && amd64

package main

import (
 "bytes"
 "encoding/binary"
 "encoding/json"
 "fmt"
 "os"
 "path/filepath"
 "syscall"
 "strings"
 "time"
 "unsafe"
)

var kernel32=syscall.NewLazyDLL("kernel32.dll")
const (
 catContinue=0x10002
 catUnhandled=0x80010001
)
var sites=[2]uint32{0x1111e0,0x111212}
var signatures=[2][]byte{
 {0xbe,0xd8,0xd6,0x89,0x00,0x8b,0xc8,0x2b,0xf0,0x8d,0xa4,0x24,0,0,0,0},
 {0xb8,2,0,0,0,0x5e,0xc2,0x10,0},
}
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
type pendingWrite struct{address uint32; data []byte}
type liveStatus struct{
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 State string `json:"state"`
 Status string `json:"status"`
 Eligible int `json:"eligible"`
 Captured int `json:"captured"`
 Translated int `json:"translated"`
 Applied int `json:"native_replacements"`
 Deferred int `json:"deferred"`
 Unsupported int `json:"unsupported"`
 TooLong int `json:"capacity_rejected"`
 Failed int `json:"failed"`
 Verified bool `json:"native_verified"`
}
type debugger struct{
 handle uintptr;pid,base uint32
 ipc,folder string
 done <-chan error
 status liveStatus
 known,unsupported,requested map[string]bool
 pending map[uint32]pendingWrite
 initial,wxinitial bool
 lastTimeout time.Time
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
func (d *debugger) arm(tid uint32)bool{
 h:=thread(tid);if h==0{return false};defer closeHandle(h)
 c,ok:=getContext(h);if !ok{return false}
 for i,rva:=range sites{if c.DR7&(3<<uint(2*i))!=0&&c.DR[i]!=d.base+rva{return false}}
 for i,rva:=range sites{c.DR[i]=d.base+rva}
 c.DR7=(c.DR7&^uint32(0x00ff000f))|5;c.DR6&^=3
 return setContext(h,&c)
}
func (d *debugger) read(addr uint32,n int)[]byte{
 if addr<0x10000||n<1||n>maxSource+1||uint64(addr)+uint64(n)>1<<32{return nil}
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
type memoryInfo struct{Base,AllocationBase uintptr;AllocationProtect uint32;Partition uint16;_ uint16;RegionSize uintptr;State,Protect,Type uint32;_ uint32}
func (d *debugger) writable(addr uint32,n int)bool{
 var m memoryInfo
 ok,_,_:=kernel32.NewProc("VirtualQueryEx").Call(d.handle,uintptr(addr),uintptr(unsafe.Pointer(&m)),unsafe.Sizeof(m))
 return ok==unsafe.Sizeof(m)&&m.State==0x1000&&(m.Protect==4||m.Protect==8)&&uintptr(addr)>=m.Base&&uintptr(addr)+uintptr(n)<=m.Base+m.RegionSize
}
func (d *debugger) write(addr uint32,b []byte)bool{
 var n uintptr
 ok,_,_:=kernel32.NewProc("WriteProcessMemory").Call(d.handle,uintptr(addr),uintptr(unsafe.Pointer(&b[0])),uintptr(len(b)),uintptr(unsafe.Pointer(&n)))
 return ok!=0&&n==uintptr(len(b))&&bytes.Equal(d.read(addr,len(b)),b)
}
func jsonFile(path string,v any){
 b,e:=json.Marshal(v);if e!=nil{return}
 temp:=path+".tmp";if os.WriteFile(temp,b,0600)==nil{_ =os.Rename(temp,path)}
}
func (d *debugger) report(){jsonFile(filepath.Join(d.folder,"live-status.json"),d.status)}
type liveResult struct{Schema,ID,Status,Reason,Hex string}
func (d *debugger) result(path,id string)(liveResult,bool){
 var r liveResult
 b,e:=os.ReadFile(path);if e!=nil||len(b)>16384||json.Unmarshal(b,&r)!=nil||r.Schema!="ia-catsystem2-live-result-v1"||r.ID!=id{return r,false}
 return r,r.Status=="translated"||r.Status=="original"
}
func (d *debugger) translate(raw []byte)[]byte{
 id:=sourceID(raw);if !d.known[id]{return nil};d.status.Captured++;result:=filepath.Join(d.ipc,"result-"+id+".json")
 r,ok:=d.result(result,id)
 if !ok{
  if d.requested[id]{d.status.Deferred++;return nil}
  d.requested[id]=true
  // A single bounded wait for an active line, never an entire scene/model.
  req:=filepath.Join(d.ipc,"request-"+id+".json")
  jsonFile(req,map[string]string{"schema":"ia-catsystem2-live-request-v1","id":id})
  if time.Since(d.lastTimeout)<3*time.Second{d.status.Deferred++;return nil}
  deadline:=time.Now().Add(900*time.Millisecond)
  for !ok&&time.Now().Before(deadline){
   select{case <-d.done:d.status.Failed++;d.status.Status="OPUS no disponible";return nil;default:}
   d.pump();time.Sleep(15*time.Millisecond);r,ok=d.result(result,id)
  }
 }
 if !ok{d.lastTimeout=time.Now();d.status.Deferred++;d.status.Status="OPUS: pendiente; original conservado";return nil}
 if r.Status!="translated"{
  switch r.Reason{case "not-dialogue":d.status.Unsupported++;return nil
  case "native-capacity":d.status.TooLong++;d.status.Status="Texto mayor que el bufer nativo"
  default:d.status.Failed++;d.status.Status="OPUS: original conservado"}
  return nil
 }
 d.status.Translated++
 b:=nativeReplacement(raw,r.Hex);if b==nil{d.status.Failed++;return nil}
 return b
}
func (d *debugger) step(e debugEvent)(uintptr,error){
 switch e.Code{
 case 3:
  closeHandle(uintptr(binary.LittleEndian.Uint64(e.Data[:8])))
  base:=binary.LittleEndian.Uint64(e.Data[24:32])
  if base<=0xffffffff{d.base=uint32(base)}
  // This verified PE is fixed-base; reject rebasing/changed bytes rather
  // than assuming that the absolute destination operand is relocatable.
  d.status.Verified=d.base==0x400000
  for i,rva:=range sites{d.status.Verified=d.status.Verified&&bytes.Equal(d.read(d.base+rva,len(signatures[i])),signatures[i])}
  if d.status.Verified{d.arm(e.TID)}else{d.status.Status="Firma nativa no verificada; original conservado"}
 case 2:if d.status.Verified{d.arm(e.TID)}
 case 4:delete(d.pending,e.TID)
 case 6:closeHandle(uintptr(binary.LittleEndian.Uint64(e.Data[:8])))
 case 1:
  code:=binary.LittleEndian.Uint32(e.Data[:4])
  if (code==0x80000003&&!d.initial)||(code==0x4000001f&&!d.wxinitial){
   if code==0x80000003{d.initial=true}else{d.wxinitial=true}
   if d.status.Verified{if d.arm(e.TID){d.status.Status="OPUS: esperando dialogo nativo"}else{d.status.Status="Hilo nativo no disponible"}}
   return catContinue,nil
  }
  if !d.status.Verified||(code!=0x80000004&&code!=0x4000001e){return catUnhandled,nil}
  h:=thread(e.TID);if h==0{return catUnhandled,nil};defer closeHandle(h)
  c,ok:=getContext(h);if !ok{return catUnhandled,nil}
  site:=-1
  for i,rva:=range sites{if c.Eip==d.base+rva&&c.DR6&(1<<uint(i))!=0{site=i}}
  if site<0{return catUnhandled,nil}
  c.EFlags|=0x10000;c.DR6&^=3
  if !setContext(h,&c){return catContinue,catError("IA_CATSYSTEM2_HILO_NO_REANUDADO")}
  if site==0{
   delete(d.pending,e.TID)
   raw:=d.cstring(c.Eax)
   if len(raw)<2{return catContinue,nil}
   id:=sourceID(raw)
   if d.unsupported[id]{d.status.Unsupported++;d.report();return catContinue,nil}
   if !d.known[id]{return catContinue,nil}
   if !d.writable(c.Eax,len(raw)+1){d.status.Unsupported++;d.report();return catContinue,nil}
   // Only a catalogued full message is translated by the worker. Do not
   // redirect EAX: downstream expansion writes to this original pointer.
   b:=d.translate(raw)
   if b!=nil{
    before:=d.read(c.Eax,len(b));if len(before)!=len(b)||!bytes.Equal(d.cstring(c.Eax),raw){d.status.Failed++;return catContinue,nil}
    if !d.write(c.Eax,b){
     if !d.write(c.Eax,before){return catContinue,catError("IA_CATSYSTEM2_RESTAURACION_FALLO")}
     d.status.Failed++;return catContinue,nil
    }
    d.pending[e.TID]=pendingWrite{c.Eax,b}
   }
  }else if p,ok:=d.pending[e.TID];ok{
   delete(d.pending,e.TID)
   if bytes.Equal(d.read(p.address,len(p.data)),p.data){d.status.Applied++;d.status.Status="Espanol en texto nativo"}else{d.status.Failed++;d.status.Status="Motor modifico la cadena"}
  }else{return catContinue,nil}
  d.report()
 }
 return catContinue,nil
}
func debugGame(root string,rc install,ipc,folder string,eligible,unsupportedCount int,done <-chan error)error{
 hashes,err:=os.ReadFile(filepath.Join(ipc,"catalog.sha256"));if err!=nil||len(hashes)>8<<20{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")}
 known:=map[string]bool{};for _,id:=range strings.Fields(string(hashes)){if len(id)!=64{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")};known[id]=true};if len(known)!=eligible{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")}
 rejected,err:=os.ReadFile(filepath.Join(ipc,"unsupported.sha256"));if err!=nil||len(rejected)>8<<20{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")}
 unsupported:=map[string]bool{};for _,id:=range strings.Fields(string(rejected)){if len(id)!=64||known[id]{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")};unsupported[id]=true};if len(unsupported)!=unsupportedCount{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")}
 game:=filepath.Join(root,rc.GameEXE)
 app:=syscall.StringToUTF16Ptr(game);command,_:=syscall.UTF16FromString("\""+game+"\"")
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))};var pi syscall.ProcessInformation
 if err:=syscall.CreateProcess(app,&command[0],nil,nil,false,2,nil,syscall.StringToUTF16Ptr(root),&si,&pi);err!=nil{return catError("IA_CATSYSTEM2_JUEGO_NO_ABRIO")}
 defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread))
 d:=&debugger{handle:uintptr(pi.Process),pid:pi.ProcessId,ipc:ipc,folder:folder,done:done,known:known,unsupported:unsupported,requested:map[string]bool{},pending:map[uint32]pendingWrite{},status:liveStatus{Schema:"ia-catsystem2-live-status-v1",Profile:nativeProfile,State:"running",Status:"Verificando motor nativo",Eligible:eligible}}
 start:=time.Now()
 session:=map[string]any{"schema":"ia-catsystem2-session-v1","state":"running","pid":pi.ProcessId,"started_unix":start.Unix(),"profile":nativeProfile,"applied_at_start":0}
 jsonFile(filepath.Join(folder,"session.json"),session)
 d.initBadge();defer d.closeBadge()
 d.report()
 wait:=kernel32.NewProc("WaitForDebugEvent");cont:=kernel32.NewProc("ContinueDebugEvent")
 var fatal error
 for{
  d.pump()
  var e debugEvent
  ok,_,err:=wait.Call(uintptr(unsafe.Pointer(&e)),50)
  if ok==0{if err==syscall.Errno(121)||err==syscall.Errno(258){continue};return catError("IA_CATSYSTEM2_DEBUG_EVENT")}
  if e.PID!=pi.ProcessId{return catError("IA_CATSYSTEM2_PROCESO_INESPERADO")}
  code:=uintptr(catContinue)
  if fatal==nil{code,fatal=d.step(e)}
  if fatal!=nil{kernel32.NewProc("TerminateProcess").Call(d.handle,1)}
  if ok,_,_:=cont.Call(uintptr(e.PID),uintptr(e.TID),code);ok==0{return catError("IA_CATSYSTEM2_CONTINUE")}
  if e.Code==5{
   d.status.State="exited";d.report()
   session["state"]="exited";session["exit_code"]=fmt.Sprintf("0x%08X",binary.LittleEndian.Uint32(e.Data[:4]));session["duration_ms"]=time.Since(start).Milliseconds()
   jsonFile(filepath.Join(folder,"session.json"),session);return fatal
  }
 }
}
