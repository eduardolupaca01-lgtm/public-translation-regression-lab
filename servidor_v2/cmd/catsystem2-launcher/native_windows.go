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
 "time"
 "unsafe"
)

var kernel32=syscall.NewLazyDLL("kernel32.dll")
const (
 catContinue=0x10002
 catUnhandled=0x80010001
)
// Exact parser and both verified return sites, not the short string copier.
var sites=[3]uint32{0x1b8580,0x1b8158,0x1b824e}
var signatures=[3][]byte{
 {0x56,0x57,0x8b,0x7c,0x24,0x0c,0x8b,0xf1,0x85,0xff,0x75,0x07},
 {0x8b,0xf8,0x85,0xff,0x75,0x1c},
 {0x8b,0xd8,0x85,0xdb,0x75,0x1c},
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
type pendingScene struct{remote,stack,ret,instance uint32;original []byte;applied int}
type liveStatus struct{
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 State string `json:"state"`
 Status string `json:"status"`
 Eligible int `json:"eligible"`
 StartApplied int `json:"applied_at_start"`
 Loaded int `json:"scenes_loaded"`
 NativeScenes int `json:"native_scenes"`
 NativeRecords int `json:"native_records"`
 Pending int `json:"scenes_pending"`
 Unrecognized int `json:"unrecognized_scenes"`
 Failed int `json:"failed"`
 Verified bool `json:"native_verified"`
}
type autoProgress struct{
 State string
 Eligible,Cached int
 InitialReady int `json:"initial_ready"`
 InitialTarget int `json:"initial_target"`
 New int `json:"new_segments"`
 Rejected int `json:"rejected_segments"`
 OPError bool `json:"op_error"`
}
type debugger struct{
 handle uintptr;pid,base uint32
 ipc,folder string
 status liveStatus
 mapping map[string]sceneEntry
 pending map[uint32]pendingScene
 retry map[uint32]bool
 initial,wxinitial bool
 progress autoProgress
 lastProgress time.Time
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
 c.DR7=(c.DR7&^uint32(0x0fff003f))|0x15;c.DR6&^=7
 return setContext(h,&c)
}
func (d *debugger) read(addr uint32,n int)[]byte{
 if addr<0x10000||n<1||n>maxScene+16||uint64(addr)+uint64(n)>1<<32{return nil}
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
 if len(b)==0{return false}
 var n uintptr
 ok,_,_:=kernel32.NewProc("WriteProcessMemory").Call(d.handle,uintptr(addr),uintptr(unsafe.Pointer(&b[0])),uintptr(len(b)),uintptr(unsafe.Pointer(&n)))
 return ok!=0&&n==uintptr(len(b))&&bytes.Equal(d.read(addr,len(b)),b)
}
func jsonFile(path string,v any){
 b,e:=json.Marshal(v);if e!=nil{return}
 temp:=path+".tmp";if os.WriteFile(temp,b,0600)==nil{_ =os.Rename(temp,path)}
}
func (d *debugger) report(){jsonFile(filepath.Join(d.folder,"live-status.json"),d.status)}
func readJSON(path string,limit int,v any)bool{
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular()||st.Size()>int64(limit){return false}
 b,e:=os.ReadFile(path);return e==nil&&len(b)<=limit&&json.Unmarshal(b,v)==nil
}
func (d *debugger) release(addr uint32){
 if addr!=0{kernel32.NewProc("VirtualFreeEx").Call(d.handle,uintptr(addr),0,0x8000)}
}
func (d *debugger) redirect(c *wowContext,original,blob []byte,applied int)(pendingScene,error){
 var p pendingScene
 if len(original)!=12||!validSceneBlob(blob){return p,nil}
 addr,_,_:=kernel32.NewProc("VirtualAllocEx").Call(d.handle,0,uintptr(len(blob)),0x3000,4)
 if addr==0{return p,nil}
 if addr>0xffffffff{kernel32.NewProc("VirtualFreeEx").Call(d.handle,addr,0,0x8000);return p,nil}
 remote:=uint32(addr)
 args:=sceneArguments(remote,len(blob))
 if args==nil||!d.write(remote,blob){d.release(remote);return p,nil}
 // Only the two verified parser arguments are replaced. The caller still
 // owns its original pointer. The engine allocates its own decoded scene.
 if !d.write(c.Esp+4,args){
  d.release(remote)
  if !d.write(c.Esp+4,original[4:]){return p,catError("IA_CATSYSTEM2_RESTAURACION_FALLO")}
  return p,nil
 }
 return pendingScene{remote:remote,stack:c.Esp,ret:binary.LittleEndian.Uint32(original),instance:c.Ecx,original:original,applied:applied},nil
}
func (d *debugger) loadScene(tid uint32,c *wowContext)error{
 if d.retry[tid]{delete(d.retry,tid);return nil}
 if _,ok:=d.pending[tid];ok{return catError("IA_CATSYSTEM2_PARSER_REENTRANTE")}
 original:=d.read(c.Esp,12);if len(original)!=12{return nil}
 ret,ptr,n:=binary.LittleEndian.Uint32(original),binary.LittleEndian.Uint32(original[4:]),binary.LittleEndian.Uint32(original[8:])
 if (ret!=d.base+sites[1]&&ret!=d.base+sites[2])||ptr<0x10008||n<32||n>maxScene+16{return nil}
 raw:=d.read(ptr-8,int(n));if !validSceneBlob(raw){d.status.Unrecognized++;return nil}
 entry,ok:=d.mapping[sourceID(raw)];if !ok{d.status.Unrecognized++;return nil}
 d.status.Loaded++
 jsonFile(filepath.Join(d.ipc,"active.json"),map[string]string{"id":entry.ID})
 var r sceneResult
 if !readJSON(filepath.Join(d.ipc,"result-"+entry.ID+".json"),4096,&r)||r.ID!=entry.ID||!validID(r.SHA256)||r.Applied<=entry.Applied||r.Size<32||r.Size>maxScene+16{
  if entry.Applied==0{d.status.Pending++;d.status.Status="Escena original; OPUS preparando siguientes"}else{d.status.Status="Espanol cargado desde KIF"}
  return nil
 }
 path:=filepath.Join(d.ipc,"scene-"+r.ID+"-"+r.SHA256+".cst")
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular()||st.Size()!=int64(r.Size){d.status.Failed++;return nil}
 blob,e:=os.ReadFile(path)
 if e!=nil||!acceptSceneResult(entry,r,blob){d.status.Failed++;return nil}
 p,e:=d.redirect(c,original,blob,r.Applied)
 if e!=nil{return e}
 if p.remote==0{d.status.Failed++;return nil}
 d.pending[tid]=p
 return nil
}
func (d *debugger) returned(tid uint32,c *wowContext)error{
 p,ok:=d.pending[tid];if !ok{delete(d.retry,tid);return nil}
 if c.Eip!=p.ret||c.Esp!=p.stack+12{return catError("IA_CATSYSTEM2_PARSER_RETORNO")}
 delete(d.pending,tid);d.release(p.remote)
 if c.Eax==1{
  d.status.NativeScenes++;d.status.NativeRecords+=p.applied;d.status.Status="Espanol cargado por parser CatSystem2"
  return nil
 }
 // The parser rejected the alternate CST. Repeat the original call with
 // the unmodified input and instance instead of letting the caller fail.
 d.status.Failed++
 if !d.write(p.stack,p.original){return catError("IA_CATSYSTEM2_RESTAURACION_FALLO")}
 c.Esp=p.stack;c.Eip=d.base+sites[0];c.Ecx=p.instance
 d.retry[tid]=true
 d.status.Status="CST alternativo rechazado; KIF original"
 return nil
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
 case 4:if p,ok:=d.pending[e.TID];ok{d.release(p.remote);delete(d.pending,e.TID)};delete(d.retry,e.TID)
 case 6:closeHandle(uintptr(binary.LittleEndian.Uint64(e.Data[:8])))
 case 1:
  code:=binary.LittleEndian.Uint32(e.Data[:4])
  if (code==0x80000003&&!d.initial)||(code==0x4000001f&&!d.wxinitial){
   if code==0x80000003{d.initial=true}else{d.wxinitial=true}
   if d.status.Verified{if d.arm(e.TID){d.status.Status="CST/KIF: esperando escena nativa"}else{d.status.Status="Hilo nativo no disponible"}}
   return catContinue,nil
  }
  if !d.status.Verified||(code!=0x80000004&&code!=0x4000001e){return catUnhandled,nil}
  h:=thread(e.TID);if h==0{return catUnhandled,nil};defer closeHandle(h)
  c,ok:=getContext(h);if !ok{return catUnhandled,nil}
  site:=-1
  for i,rva:=range sites{if c.Eip==d.base+rva&&c.DR6&(1<<uint(i))!=0{site=i}}
  if site<0{return catUnhandled,nil}
  c.EFlags|=0x10000;c.DR6&^=7
  var err error
  if site==0{err=d.loadScene(e.TID,&c)}else{err=d.returned(e.TID,&c)}
  if err!=nil{return catContinue,err}
  if !setContext(h,&c){return catContinue,catError("IA_CATSYSTEM2_HILO_NO_REANUDADO")}

  d.report()
 }
 return catContinue,nil
}
func debugGame(root string,rc install,d *debugger,ready sceneReady)error{
 var manifest struct{Schema string;Scenes map[string]sceneEntry}
 if !readJSON(filepath.Join(d.ipc,"manifest.json"),1<<20,&manifest)||manifest.Schema!="ia-catsystem2-scene-map-v2"||len(manifest.Scenes)==0||len(manifest.Scenes)>4096{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")}
 for k,v:=range manifest.Scenes{if !validID(k)||!validID(v.ID)||v.Applied<0||v.Applied>ready.Eligible{return catError("IA_CATSYSTEM2_INDICE_INVALIDO")}}
 d.mapping=manifest.Scenes
 game:=filepath.Join(root,rc.GameEXE)
 app:=syscall.StringToUTF16Ptr(game);command,_:=syscall.UTF16FromString("\""+game+"\"")
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))};var pi syscall.ProcessInformation
 if err:=syscall.CreateProcess(app,&command[0],nil,nil,false,2,nil,syscall.StringToUTF16Ptr(root),&si,&pi);err!=nil{return catError("IA_CATSYSTEM2_JUEGO_NO_ABRIO")}
 defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread))
 d.handle=uintptr(pi.Process);d.pid=pi.ProcessId
 d.pending=map[uint32]pendingScene{};d.retry=map[uint32]bool{}
 d.status=liveStatus{Schema:"ia-catsystem2-scene-live-v2",Profile:sceneProfile,State:"running",Status:"Verificando parser nativo",Eligible:ready.Eligible,StartApplied:ready.Applied}
 start:=time.Now()
 session:=map[string]any{"schema":"ia-catsystem2-session-v1","state":"running","pid":pi.ProcessId,"started_unix":start.Unix(),"profile":sceneProfile,"applied_at_start":ready.Applied,"patch_sha256":ready.PatchSHA}
 jsonFile(filepath.Join(d.folder,"session.json"),session)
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
   jsonFile(filepath.Join(d.folder,"session.json"),session)
   kernel32.NewProc("WaitForSingleObject").Call(d.handle,5000)
   jsonFile(filepath.Join(d.ipc,"stop.json"),map[string]bool{"normal":fatal==nil&&binary.LittleEndian.Uint32(e.Data[:4])==0});return fatal
  }
 }
}
