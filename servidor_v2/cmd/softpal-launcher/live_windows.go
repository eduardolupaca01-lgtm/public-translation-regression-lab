//go:build windows

package main

// Verified scenario discovery and bounded native dialogue IPC.
// The original executable and scenario files remain unchanged.
import (
    "bytes"
    "encoding/binary"
    "encoding/json"
    "fmt"
    "os"
    "path/filepath"
    "strings"
    "syscall"
    "time"
    "unsafe"
)

const liveGameSHA="ca0dcdb2b1eceaaa01c97f8ecc5c6761ae38dcd617efc699f1ae6cab80556682"
const livePALSHA="7036f55c330e4e2dfad5b248cd7d4bc64aa28536728ca4123b29c55c6d5f04c9"

type liveRead func(addr uint32,n int) []byte
func liveU32(b []byte,off int)uint32{
    if off<0||off+4>len(b){return 0}
    return binary.LittleEndian.Uint32(b[off:off+4])
}
func livePtr(read liveRead,address uint32)uint32{return liveU32(read(address,4),0)}

// PAL's verified scheduler has a bounded graph of task descriptors. Identify
// CTaskAdv by its exact data size, then independently check the in-memory
// resource headers and lengths against the unmodified files on disk.
func liveContext(read liveRead,palBase uint32,script,table []byte)uint32{
    if len(script)<64||len(table)<64{return 0}
    g:=livePtr(read,palBase+0x30aca70)
    if g==0{return 0}
    root:=livePtr(read,g+0x2bc)
    if root==0{return 0}
    queue:=[]uint32{root,livePtr(read,root+0x1c)}
    seen:=map[uint32]bool{}
    for len(queue)>0&&len(seen)<128{
        at:=queue[0];queue=queue[1:]
        if at<0x10000||seen[at]{continue}
        seen[at]=true
        node:=read(at,0x28)
        if len(node)!=0x28{continue}
        if liveU32(node,4)==0x11e19c&&bytes.Equal(read(liveU32(node,0x14),9),[]byte("CTaskAdv\x00")){
            ctx:=liveU32(node,0)
            if ctx>=0x10000{
                // The loader keeps File.dat, Text.dat, Mem.dat and Point.dat
                // in separate fields. Script.src has its own loader struct.
                // The Text.dat consumer dereferences field +4 of the former.
                textResource:=read(ctx+0xc17fc,0x1c)
                scriptResource:=read(ctx+0xc7a6c,8)
                tp,sp:=liveU32(textResource,4),liveU32(scriptResource,0)
                if tp>=0x10000&&sp>=0x10000&&
                    liveU32(textResource,0x14)==uint32(len(table))&&
                    liveU32(scriptResource,4)==uint32(len(script))&&
                    bytes.Equal(read(tp,64),table[:64])&&
                    bytes.Equal(read(sp,64),script[:64]){return ctx}
            }
        }
        for _,offset:=range []int{0x1c,0x20,0x24}{queue=append(queue,liveU32(node,offset))}
    }
    return 0
}

// Read the text renderer's active, already-expanded text buffer, including
// dynamically composed text. The native table reference bounds are checked.
func liveDialogue(read liveRead,ctx uint32,table []byte)[]byte{
    if ctx==0{return nil}
    b:=read(ctx,0x30c)
    // Native renderer changes low flag 1 (animating) to 2 (waiting)
    // when the characters finish appearing. Both states remain visible.
    if len(b)!=0x30c||liveU32(b,8)==0||liveU32(b,0x14)==0||liveU32(b,0x1c)&3==0{return nil}
    raw:=b[0x208:0x30c]
    end:=bytes.IndexByte(raw,0)
    if end<1||end>256{return nil}
    raw=raw[:end]
    // Use the active rendered text itself, supporting dynamic strings.
    // The record reference is only a supplementary sanity check.
    off:=liveU32(b,0x3c)
    if off>0&&off<0x10000000&&off>=uint32(len(table)){return nil}
    alpha:=false
    for _,c:=range raw{if c>='A'&&c<='Z'||c>='a'&&c<='z'{alpha=true;break}}
    if !alpha{return nil}
    return append([]byte(nil),raw...)
}

type liveModuleEntry struct{
    Size,ModuleID,ProcessID,GlobalUsage,ProcessUsage uint32
    Base uintptr
    BaseSize uint32
    Module uintptr
    Name [256]uint16
    Path [260]uint16
}
func livePalBase(pid uint32)(uint32,bool){
    snap,_,_:=kernel32.NewProc("CreateToolhelp32Snapshot").Call(0x18,uintptr(pid))
    if snap==0||snap==^uintptr(0){return 0,false}
    defer kernel32.NewProc("CloseHandle").Call(snap)
    var entry liveModuleEntry
    entry.Size=uint32(unsafe.Sizeof(entry))
    ok,_,_:=kernel32.NewProc("Module32FirstW").Call(snap,uintptr(unsafe.Pointer(&entry)))
    for ok!=0{
        if strings.EqualFold(syscall.UTF16ToString(entry.Name[:]),"PAL.dll"){
            h,e:=hashFile(syscall.UTF16ToString(entry.Path[:]),64<<20)
            return uint32(entry.Base),e==nil&&h==livePALSHA&&entry.Base<=0xffffffff
        }
        ok,_,_=kernel32.NewProc("Module32NextW").Call(snap,uintptr(unsafe.Pointer(&entry)))
    }
    return 0,false
}
type liveSession struct{
    handle uintptr
    palBase,context uint32
    script,table []byte
    captured,translated,shown,failed,restored,timedOut,unsupported,bound,preserved int
    rejects map[string]int
    status,nativeFiles string
    workerRunning func()bool
    maintainWorker func()
    readyHits,deferred,restarts int
    lastWorkerCode string
}
var live *liveSession

func openSoftpalLive(root string,rc receipt,pid uint32)*liveSession{
    l:=&liveSession{status:"Esperando el motor SoftPAL",nativeFiles:"verified-at-start"}
    if rc.GameSHA!=liveGameSHA{
        l.status="Edición sin perfil nativo; juego original"
        return l
    }
    var e error
    l.script,e=os.ReadFile(filepath.Join(root,"data","script.src"))
    if e!=nil{return l}
    l.table,e=os.ReadFile(filepath.Join(root,"data","TEXT.DAT"))
    if e!=nil{return l}
    // Only the verified child: TERMINATE (fatal restoration only) | VM_OPERATION | VM_READ | VM_WRITE | QUERY_LIMITED_INFORMATION.
    l.handle,_,_=kernel32.NewProc("OpenProcess").Call(0x1039,0,uintptr(pid))
    if l.handle==0{l.status="No se pudo abrir el proceso nativo"}
    return l
}
func(l *liveSession) read(addr uint32,n int)[]byte{
    if l.handle==0||addr<0x10000||n<1||n>4096||uint64(addr)+uint64(n)>1<<32{return nil}
    out:=make([]byte,n)
    var actual uintptr
    ok,_,_:=kernel32.NewProc("ReadProcessMemory").Call(l.handle,uintptr(addr),uintptr(unsafe.Pointer(&out[0])),uintptr(n),uintptr(unsafe.Pointer(&actual)))
    if ok==0||actual!=uintptr(n){return nil}
    return out
}
const liveReadyFolder="live-ready-v3"

func liveNoReparse(info os.FileInfo)bool{
    if info==nil{return false}
    if info.Mode()&os.ModeSymlink!=0{return false}
    if data,ok:=info.Sys().(*syscall.Win32FileAttributeData);ok&&data.FileAttributes&0x400!=0{return false}
    return true
}
func liveHexName(name string,n int)bool{
    if len(name)!=n{return false}
    for _,c:=range name{if (c<'0'||c>'9')&&(c<'a'||c>'f'){return false}}
    return true
}
// Only remove session-owned ready responses and bounded abandoned temp
// files. Never delete a directory tree or the durable SQLite memory.
func clearLiveReady(batch string)error{
    folder:=filepath.Join(batch,liveReadyFolder)
    info,e:=os.Lstat(folder)
    if os.IsNotExist(e){return os.Mkdir(folder,0700)}
    if e!=nil||!info.IsDir()||!liveNoReparse(info){return fmt.Errorf("IA_SOFTPAL_LIVE_CACHE_AJENA")}
    entries,e:=os.ReadDir(folder)
    if e!=nil||len(entries)>8192{return fmt.Errorf("IA_SOFTPAL_LIVE_CACHE_INVALIDA")}
    for _,entry:=range entries{
        name:=entry.Name()
        owned:=(strings.HasSuffix(name,".json")&&liveHexName(strings.TrimSuffix(name,".json"),64))||
            (strings.HasPrefix(name,".ia-")&&strings.HasSuffix(name,".tmp")&&liveHexName(strings.TrimSuffix(strings.TrimPrefix(name,".ia-"),".tmp"),24))
        path:=filepath.Join(folder,name)
        st,err:=os.Lstat(path)
        if !owned||err!=nil||!st.Mode().IsRegular()||!liveNoReparse(st)||st.Size()>8192{return fmt.Errorf("IA_SOFTPAL_LIVE_CACHE_AJENA")}
    }
    for _,entry:=range entries{
        if e:=os.Remove(filepath.Join(folder,entry.Name()));e!=nil{return fmt.Errorf("IA_SOFTPAL_LIVE_CACHE_NO_REINICIADA")}
    }
    return nil
}
func readLiveWorkerCode(path string)string{
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||!liveNoReparse(info)||info.Size()>1024{return ""}
    data,e:=os.ReadFile(path)
    var rec struct{Schema,Code string}
    if e!=nil||json.Unmarshal(data,&rec)!=nil||rec.Schema!="ia-traductora-startup-v1"||
        !strings.HasPrefix(rec.Code,"IA_")||len(rec.Code)>90{return ""}
    for _,r:=range rec.Code{if (r<'A'||r>'Z')&&(r<'0'||r>'9')&&r!='_'{return ""}}
    return rec.Code
}
func liveJSON(path string,value any)error{
    if info,e:=os.Lstat(path);e==nil&&(!info.Mode().IsRegular()||info.Size()>8192){return fmt.Errorf("IA_SOFTPAL_LIVE_ARCHIVO_AJENO")}
    data,e:=json.Marshal(value);if e!=nil{return e}
    f,e:=os.CreateTemp(filepath.Dir(path),".ia-live-*.tmp");if e!=nil{return e}
    defer os.Remove(f.Name())
    if _,e=f.Write(data);e!=nil{f.Close();return e}
    if e=f.Close();e!=nil{return e}
    return os.Rename(f.Name(),path)
}
func (l *liveSession) close(){
    if l.handle!=0{kernel32.NewProc("CloseHandle").Call(l.handle);l.handle=0}
}
func (l *liveSession) reject(reason string){
    l.unsupported++
    l.countReason(reason)
    l.status="Diálogo no sustituido ("+reason+")"
    l.diagnostic()
}
func (l *liveSession) countReason(reason string){
    if l.rejects==nil{l.rejects=map[string]int{}}
    // Keep the copied diagnostic bounded, even with a malformed result.
    if _,ok:=l.rejects[reason];!ok&&len(l.rejects)>=32{reason="other"}
    l.rejects[reason]++
}
func (l *liveSession) fail(reason,status string){
    l.failed++
    l.countReason(reason)
    l.status=status
}
func (l *liveSession) preserve(){
    l.preserved++
    l.status="Expresión válida en español; original conservado"
}
func (l *liveSession) diagnostic(){
    _=liveJSON(filepath.Join(sideDir,"batch","live.status.json"),map[string]any{
        "schema":"ia-softpal-live-status-v1","mode":"native-dialogue","profile":"draw-call-v3","captured":l.captured,
        "bound":l.bound,"reject_reasons":l.rejects,
        "translated_results":l.translated,"native_replacements":l.shown,"restored":l.restored,
        "failed":l.failed,"timeouts":l.timedOut,"unsupported":l.unsupported,"preserved":l.preserved,
        "recovery":map[string]any{"ready_hits":l.readyHits,"deferred":l.deferred,"worker_restarts":l.restarts,"last_worker_code":l.lastWorkerCode,"wait_limit_ms":int(nativeWaitBudget/time.Millisecond)},
        "status":l.status,"pal_verified":l.palBase!=0,"scenario_verified":l.context!=0,"native_files":l.nativeFiles})
}
