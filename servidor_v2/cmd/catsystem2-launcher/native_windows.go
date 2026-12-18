//go:build windows && amd64

package main

import (
 "bytes"
 "encoding/binary"
 "encoding/hex"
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
var sites=[4]uint32{0x1b8580,0x1b8158,0x1b824e,0x1b82ea}
var signatures=[4][]byte{
 {0x56,0x57,0x8b,0x7c,0x24,0x0c,0x8b,0xf1,0x85,0xff,0x75,0x07},
 {0x8b,0xf8,0x85,0xff,0x75,0x1c},
 {0x8b,0xd8,0x85,0xdb,0x75,0x1c},
 {0xc2,8,0},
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
// The four native consumers below copy the returned dialogue into their
// existing game-owned text destinations. No script/command caller is altered.
// The actual record type, scene allocation, table position and original hash
// are checked independently before changing the accessor's return value.
var lineCallers=map[uint32][]byte{
 0x11554a:{0x8b,0xc8,0x85,0xc9,0x74,0xd8},
 0x11a1fa:{0x8b,0xd6,0x2b,0xd0,0x8b,0xff},
 0x11c727:{0x8b,0xf0,0x8d,0xa4,0x24,0,0,0,0},
 0x0f5c2e:{0x85,0xc0,0x74,0x2d,0x8b,0xf0},
}
type cachedLineTable struct{stamp time.Time;size int64;table lineTable}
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
 LineVerified bool `json:"line_verified"`
 LineRequests int `json:"line_requests"`
 LineApplied int `json:"line_applied"`
 LinePending int `json:"line_pending"`
 LinePreserved int `json:"line_preserved"`
 WorkerStarted bool `json:"worker_started"`
}
type autoProgress struct{
 State string
 Eligible,Cached int
 InitialReady int `json:"initial_ready"`
 InitialTarget int `json:"initial_target"`
 New int `json:"new_segments"`
 ReadyRecords int `json:"ready_records"`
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
 lastProgress,lastManifest,lastReport time.Time
 scenes map[uint32]string
 tables map[string]cachedLineTable
 callers map[uint32]bool
 lastLine string
 lastLineApplied bool
 // Owned immutable text buffers remain valid for the game's lifetime.
 strings map[string]uint32
 arena,next,arenaBytes uint32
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
 n:=3;if d.status.LineVerified{n=4}
 for i,rva:=range sites[:n]{if c.DR7&(3<<uint(2*i))!=0&&c.DR[i]!=d.base+rva{return false}}
 for i,rva:=range sites[:n]{c.DR[i]=d.base+rva}
 if n==4{c.DR7=(c.DR7&^uint32(0xffff00ff))|0x55;c.DR6&^=15}else{c.DR7=(c.DR7&^uint32(0x0fff003f))|0x15;c.DR6&^=7}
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
 hash:=sourceID(raw)
 if d.scenes==nil{d.scenes=map[uint32]string{}}
 d.scenes[c.Ecx]=hash
 d.status.Loaded++
 d.refreshManifest()
 entry,ok:=d.mapping[hash]
 // Notify OPUS even before its catalogue is ready, or on a KIF hit.
 d.lastLine="";d.lastLineApplied=false
 jsonFile(filepath.Join(d.ipc,"line.json"),map[string]any{"scene":hash,"record":-1})
 jsonFile(filepath.Join(d.ipc,"active.json"),map[string]string{"scene":hash})
 if !ok{
  if d.mapping==nil{d.status.Pending++;d.status.Status="OPUS indexando en segundo plano"}else{d.status.Unrecognized++}
  return nil
 }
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
// Asynchronously acquire the catalog. Missing worker/index never delays
// startup or gameplay, and never prevents loading the retained KIF.
func (d *debugger) refreshManifest(){
 if d.mapping!=nil||time.Since(d.lastManifest)<200*time.Millisecond{return}
 d.lastManifest=time.Now()
 var manifest struct{Schema string;Scenes map[string]sceneEntry}
 if !readJSON(filepath.Join(d.ipc,"manifest.json"),1<<20,&manifest)||manifest.Schema!="ia-catsystem2-scene-map-v2"||len(manifest.Scenes)==0||len(manifest.Scenes)>4096{return}
 for k,v:=range manifest.Scenes{if !validID(k)||!validID(v.ID)||v.Applied<0||v.Applied>100000{return}}
 d.mapping=manifest.Scenes
}
func (d *debugger) refreshProgress(){
 if d.status.Eligible>0{return}
 var ready sceneReady
 if readJSON(filepath.Join(d.ipc,"ready.json"),4096,&ready)&&ready.Schema=="ia-catsystem2-auto-ready-v3"&&ready.Profile==sceneProfile&&ready.Eligible>0&&ready.Applied>=0&&ready.Applied<=ready.Eligible{
  d.status.Eligible=ready.Eligible
 }
}
// Recompute the record index and verify the complete record against the
// engine's own scene table. The returned pointer must be exactly record+2.
func (d *debugger) lineRecord(c *wowContext)(int,[]byte,bool){
 if c.Ecx<0x10000||uint64(c.Ecx)+2!=uint64(c.Eax){return 0,nil,false}
 obj:=d.read(c.Edx,0x28);args:=d.read(c.Esp,12)
 if len(obj)!=0x28||len(args)!=12{return 0,nil,false}
 u:=func(b []byte,i int)uint32{return binary.LittleEndian.Uint32(b[i:])}
 block,record:=int32(u(args,4)),int32(u(args,8))
 if block<0{block=int32(u(obj,0x20))};if record<0{record=int32(u(obj,0x24))}
 blocks,allocation,table,offsets,data,size:=u(obj,4),u(obj,0xc),u(obj,0x10),u(obj,0x14),u(obj,0x18),u(obj,0x1c)
 if block<0||record<0||blocks==0||blocks>100000||uint32(block)>=blocks||allocation<0x10000||table<allocation||offsets<table||data<offsets||size==0||size>maxScene||uint64(data)+uint64(size)>1<<32{return 0,nil,false}
 if uint64(table)+uint64(blocks)*8>uint64(offsets)||uint64(data)-uint64(offsets)>400000||(data-offsets)%4!=0{return 0,nil,false}
 b:=d.read(table+uint32(block)*8,8);if len(b)!=8||uint32(record)>=u(b,0){return 0,nil,false}
 idx:=uint64(u(b,4))+uint64(record);n:=uint64(data-offsets)/4
 if idx>=n{return 0,nil,false}
 row:=d.read(offsets+uint32(idx)*4,4);if len(row)!=4{return 0,nil,false}
 start:=u(row,0);end:=size
 if idx+1<n{row=d.read(offsets+uint32(idx+1)*4,4);if len(row)!=4{return 0,nil,false};end=u(row,0)}
 if start>=end||end>size||end-start<3||end-start>1027||uint64(data)+uint64(start)!=uint64(c.Ecx){return 0,nil,false}
 raw:=d.read(c.Ecx,int(end-start))
 if len(raw)<3||raw[0]!=1||raw[1]!=0x20||raw[len(raw)-1]!=0||bytes.IndexByte(raw[2:len(raw)-1],0)>=0{return 0,nil,false}
 return int(idx),raw[2:len(raw)-1],true
}
func (d *debugger) lookupLine(id string,index int)(lineEntry,bool){
 path:=filepath.Join(d.ipc,"messages-"+id+".json")
 st,e:=os.Lstat(path)
 if e!=nil||!st.Mode().IsRegular()||st.Size()>8<<20{return lineEntry{},false}
 if d.tables==nil{d.tables=map[string]cachedLineTable{}}
 c,ok:=d.tables[id]
 if !ok||c.size!=st.Size()||!c.stamp.Equal(st.ModTime()){
  var t lineTable
  if !readJSON(path,8<<20,&t)||t.Schema!="ia-catsystem2-line-map-v3"||t.ID!=id||len(t.Records)>100000{return lineEntry{},false}
  c=cachedLineTable{st.ModTime(),st.Size(),t};d.tables[id]=c
  // Bound cached metadata if the player visits many scenes.
  if len(d.tables)>16{for k:=range d.tables{if k!=id{delete(d.tables,k);break}}}
 }
 r,ok:=c.table.Records[index];return r,ok
}
func (d *debugger) keepLine(b []byte)uint32{
 if len(b)==0||len(b)>1025{return 0}
 if d.strings==nil{d.strings=map[string]uint32{}}
 key:=sourceID(b);if a:=d.strings[key];a!=0{return a}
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
func (d *debugger) dialogue(c *wowContext){
 ret:=d.read(c.Esp,4);if len(ret)!=4{return}
 caller:=binary.LittleEndian.Uint32(ret)
 if caller<d.base||!d.callers[caller-d.base]{return}
 hash:=d.scenes[c.Edx];if !validID(hash){return}
 index,raw,ok:=d.lineRecord(c);if !ok||len(raw)==0{return}
 d.refreshManifest()
 entry,known:=d.mapping[hash]
 // Report the latest position even if the scene already has Spanish.
 // This keeps OPUS ahead of the dialogue instead of a fixed scene queue.
 key:=fmt.Sprintf("%s:%d:%s",hash,index,sourceID(raw))
 fresh:=key!=d.lastLine
 if fresh{
  d.lastLine=key;d.lastLineApplied=false;d.status.LineRequests++
  jsonFile(filepath.Join(d.ipc,"line.json"),map[string]any{"scene":hash,"record":index,"source":sourceID(raw)})
 }
 if !known{if fresh{d.status.LinePending++};return}
 r,ok:=d.lookupLine(entry.ID,index)
 if !ok{if fresh{d.status.LinePending++};return}
 if b:=verifiedLine(raw,r);b!=nil{
  if addr:=d.keepLine(b);addr!=0{
   c.Eax=addr
   if !d.lastLineApplied{d.status.LineApplied++;d.lastLineApplied=true}
   d.status.Status="Espanol en dialogo nativo"
   return
  }
  d.status.Failed++
 }else if fresh{
  // If this record already equals the KIF translation, don't translate it
  // again or count it as missing. A hash mismatch is never overwritten.
  if sourceID(raw)!=r.Source&&(entry.Applied>0||hex.EncodeToString(raw)==r.Hex){d.status.LinePreserved++;return}
 }
 if fresh{d.status.LinePending++}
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
  for i,rva:=range sites[:3]{d.status.Verified=d.status.Verified&&bytes.Equal(d.read(d.base+rva,len(signatures[i])),signatures[i])}
  d.status.LineVerified=d.status.Verified&&bytes.Equal(d.read(d.base+sites[3]-6,9),[]byte{0x0f,0xb6,0x01,0x40,0x03,0xc1,0xc2,8,0})
  d.callers=map[uint32]bool{}
  if d.status.LineVerified{for rva,sig:=range lineCallers{if bytes.Equal(d.read(d.base+rva,len(sig)),sig){d.callers[rva]=true}};d.status.LineVerified=len(d.callers)==len(lineCallers)}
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
  n:=3;if d.status.LineVerified{n=4};for i,rva:=range sites[:n]{if c.Eip==d.base+rva&&c.DR6&(1<<uint(i))!=0{site=i}}
  if site<0{return catUnhandled,nil}
  c.EFlags|=0x10000;if n==4{c.DR6&^=15}else{c.DR6&^=7}
  var err error
  if site==0{err=d.loadScene(e.TID,&c)}else if site==3{d.dialogue(&c)}else{err=d.returned(e.TID,&c)}
  if err!=nil{return catContinue,err}
  if !setContext(h,&c){return catContinue,catError("IA_CATSYSTEM2_HILO_NO_REANUDADO")}

  if site!=3||time.Since(d.lastReport)>300*time.Millisecond{d.report();d.lastReport=time.Now()}
 }
 return catContinue,nil
}
func debugGame(root string,rc install,d *debugger,ready sceneReady,startWorker func()error)error{
 game:=filepath.Join(root,rc.GameEXE)
 app:=syscall.StringToUTF16Ptr(game);command,_:=syscall.UTF16FromString("\""+game+"\"")
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))};var pi syscall.ProcessInformation
 if err:=syscall.CreateProcess(app,&command[0],nil,nil,false,2,nil,syscall.StringToUTF16Ptr(root),&si,&pi);err!=nil{return catError("IA_CATSYSTEM2_JUEGO_NO_ABRIO")}
 defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread))
 d.handle=uintptr(pi.Process);d.pid=pi.ProcessId
 d.pending=map[uint32]pendingScene{};d.retry=map[uint32]bool{}
 d.status=liveStatus{Schema:"ia-catsystem2-scene-live-v3",Profile:sceneProfile,State:"running",Status:"OPUS en segundo plano",Eligible:ready.Eligible,StartApplied:ready.Applied}
 start:=time.Now()
 session:=map[string]any{"schema":"ia-catsystem2-session-v1","state":"running","pid":pi.ProcessId,"started_unix":start.Unix(),"profile":sceneProfile,"applied_at_start":ready.Applied,"patch_sha256":ready.PatchSHA}
 jsonFile(filepath.Join(d.folder,"session.json"),session)
 if e:=startWorker();e==nil{d.status.WorkerStarted=true}else{d.status.Status="OPUS no disponible; KIF conservado"}
 d.report()
 wait:=kernel32.NewProc("WaitForDebugEvent");cont:=kernel32.NewProc("ContinueDebugEvent")
 var fatal error
 for{
  d.refreshManifest();d.refreshProgress();d.pump()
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
