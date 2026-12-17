//go:build windows && amd64

package main

// Native dialogue adapter for the verified x86 executable ONLY. Four CPU
// execution breakpoints bracket the two verified native renderer calls.
// A temporary buffer is restored before the original game appends/logs it.
// No code, resource tables, instructions, choice values or saves are patched.
import (
    "bytes"
    "crypto/sha256"
    "encoding/binary"
    "encoding/hex"
    "encoding/json"
    "fmt"
    "os"
    "path/filepath"
    "strings"
    "syscall"
    "time"
    "unsafe"
)

const (
    nativeContinue = 0x00010002
    nativeUnhandled = 0x80010001
    nativeContextFlags = 0x10013 // WOW64_CONTEXT_CONTROL | DEBUG_REGISTERS
    nativeBreakpoint = 0x80000003
    nativeSingleStep = 0x80000004
    nativeWX86Breakpoint = 0x4000001f
    nativeWX86SingleStep = 0x4000001e
)
var nativeSites = [4]uint32{0x22440,0x22445,0x2223a,0x2223f}
var nativeSignatures = [4][]byte{
    {0xe8,0x2b,0xf4,0xff,0xff,0x83,0xc4,0x28},
    {0x83,0xc4,0x28,0x8b,0x4d,0x0c,0x89,0x41,0x2c},
    {0xe8,0x31,0xf6,0xff,0xff,0x83,0xc4,0x28},
    {0x83,0xc4,0x28,0x8b,0x4d,0x0c,0x03,0x41,0x2c},
}
type nativeWOWContext struct{
    Flags uint32
    DR [4]uint32
    DR6,DR7 uint32
    Float [112]byte
    SegGs,SegFs,SegEs,SegDs uint32
    Edi,Esi,Ebx,Edx,Ecx,Eax uint32
    Ebp,Eip,SegCs,EFlags,Esp,SegSs uint32
    Extended [512]byte
}
type nativeDebugEvent struct{
    Code,PID,TID uint32
    _ uint32
    Data [160]byte
}
type nativePending struct {address uint32; original []byte; site int}
type nativeDebugger struct{
    l *liveSession
    base uint32
    threads map[uint32]bool
    pending map[uint32]nativePending
    initial,wxinitial bool
    verified bool
}
func nativeThread(tid uint32) uintptr {
    h,_,_:=kernel32.NewProc("OpenThread").Call(0x58,0,uintptr(tid))
    return h
}
func nativeGet(h uintptr)(nativeWOWContext,bool){
    c:=nativeWOWContext{Flags:nativeContextFlags}
    ok,_,_:=kernel32.NewProc("Wow64GetThreadContext").Call(h,uintptr(unsafe.Pointer(&c)))
    return c,ok!=0
}
func nativeSet(h uintptr,c *nativeWOWContext)bool{
    ok,_,_:=kernel32.NewProc("Wow64SetThreadContext").Call(h,uintptr(unsafe.Pointer(c)))
    return ok!=0
}
func (d *nativeDebugger) arm(tid uint32)bool{
    h:=nativeThread(tid);if h==0{return false}
    defer kernel32.NewProc("CloseHandle").Call(h)
    c,ok:=nativeGet(h);if !ok{return false}
    // Do not overwrite hardware breakpoints owned by another tool.
    for i:=0;i<4;i++{
        if c.DR7&(3<<uint(i*2))!=0&&c.DR[i]!=d.base+nativeSites[i]{return false}
    }
    for i,rva:=range nativeSites {c.DR[i]=d.base+rva}
    c.DR7=(c.DR7&0x0000ff00)|0x55
    c.DR6&^=0xf
    return nativeSet(h,&c)
}
func nativeCheckSites(read liveRead,base uint32)bool{
    if base<0x10000||base>0xfff00000{return false}
    for i,rva:=range nativeSites {
        if !bytes.Equal(read(base+rva,len(nativeSignatures[i])),nativeSignatures[i]){return false}
    }
    return true
}
// Bind to the actual DRAW call, before its first instruction. The preceding
// expansion routine advances its destination and source arguments in-place,
// so reading the first stack argument after that call returns the END of the
// string, not its start. The renderer instead receives 10 fresh cdecl args:
// sprite, text, &object.x, &object.y, width, height, size, ruby size,
// &object.runs, &object.metrics. Read only the expected buffer, not arbitrary
// pointers. Exact frame geometry follows the verified two callers.
func nativeBuffer(read liveRead,ctx uint32,c nativeWOWContext,site int)(uint32,[]byte,string){
    if ctx<0x10000||ctx>0xffe00000 {return 0,nil,"scenario"}
    if c.Ebp<0x10254||c.Ebp>0xfffffff0||c.Esp<0x10000||c.Esp>=c.Ebp{return 0,nil,"frame"}
    target,capacity,frame:=ctx+0x208,260,uint32(0x130)
    if site==2{target,capacity,frame=c.Ebp-0x208,256,0x254}else if site!=0{return 0,nil,"site"}
    if c.Ebp-c.Esp!=frame{return 0,nil,"frame"}
    caller:=read(c.Ebp+8,8)
    if len(caller)!=8||liveU32(caller,0)!=ctx{return 0,nil,"scenario-argument"}
    obj:=liveU32(caller,4)
    if obj!=ctx+8{return 0,nil,"dialogue-object"}
    args:=read(c.Esp,40)
    if len(args)!=40{return 0,nil,"draw-arguments"}
    if liveU32(args,4)!=target{return 0,nil,"draw-text-pointer"}
    if liveU32(args,8)!=obj+0x3c||liveU32(args,12)!=obj+0x40||
        liveU32(args,32)!=obj+0x1e8||liveU32(args,36)!=obj+0x1cc{return 0,nil,"draw-object-arguments"}
    raw:=read(target,capacity)
    if len(raw)!=capacity{return 0,nil,"buffer-read"}
    n:=bytes.IndexByte(raw,0)
    if n==0{return 0,nil,"empty"}
    if n<0||n>255{return 0,nil,"unterminated"}
    return target,raw,""
}
// PAL's ANSI glyph path maps ASCII to its native font. Use safe Latin
// transliteration until this exact engine's accented glyphs are verified.
// Preserve only its documented-by-disassembly line-break token. Never send
// other renderer markup, controls or unverified multibyte data to the game.
func nativeEncode(text string,capacity int)[]byte{
    text=strings.NewReplacer("á","a","é","e","í","i","ó","o","ú","u","ü","u","ñ","n",
        "Á","A","É","E","Í","I","Ó","O","Ú","U","Ü","U","Ñ","N","¿","","¡","",
        "’","'","‘","'","“","\"","”","\"","…","...","—","-","–","-").Replace(text)
    text=strings.TrimSpace(text)
    if len(text)==0||len(text)>=capacity||len(text)>255||strings.ContainsAny(text,"<>"){return nil}
    for _,c:=range text{if c<0x20||c>0x7e{return nil}}
    return append([]byte(text),0)
}
func nativeSourceReason(raw []byte)string{
    // The verified English table contains five malformed 81 01 separator
    // pairs. Permit only that pair between printable ASCII characters;
    // the worker repairs its textual copy, never the original native bytes.
    printable:=func(c byte)bool{return c>=0x20&&c<=0x7e}
    checked:=make([]byte,0,len(raw))
    for i:=0;i<len(raw);i++{
        if i>0&&i+1<len(raw)&&raw[i]==0x81&&raw[i+1]==0x01&&
            printable(raw[i-1])&&(i+2==len(raw)||printable(raw[i+2])){
            checked=append(checked,' ');i++;continue
        }
        checked=append(checked,raw[i])
    }
    // Unknown native tags are not ordinary dialogue and must survive intact.
    raw=bytes.ReplaceAll(checked,[]byte("<br>"),[]byte(" "))
    alpha:=false
    for _,c:=range raw{
        if c=='<'||c=='>'{return "source-markup"}
        if c<0x20{return fmt.Sprintf("source-control-%02x",c)}
        if c>='A'&&c<='Z'||c>='a'&&c<='z'{alpha=true}
    }
    if !alpha{return "source-nonlexical"}
    return ""
}
func nativeSource(raw []byte)bool{return nativeSourceReason(raw)==""}

// Reasons are descriptive codes, never dialogue contents or unbounded keys.
func nativeWorkerReason(reason string)string{
    if len(reason)==0||len(reason)>64{return "worker-unspecified"}
    for _,c:=range reason{
        if (c<'a'||c>'z')&&c!='-'{return "worker-unspecified"}
    }
    return "worker-"+reason
}
func (l *liveSession) write(addr uint32,data []byte)bool{
    if l.handle==0||addr<0x10000||len(data)<1||len(data)>260||uint64(addr)+uint64(len(data))>1<<32{return false}
    var n uintptr
    ok,_,_:=kernel32.NewProc("WriteProcessMemory").Call(l.handle,uintptr(addr),uintptr(unsafe.Pointer(&data[0])),uintptr(len(data)),uintptr(unsafe.Pointer(&n)))
    return ok!=0&&n==uintptr(len(data))&&bytes.Equal(l.read(addr,len(data)),data)
}
func nativePump(){
    var m msg
    for{
        result,_,_:=user32.NewProc("PeekMessageW").Call(uintptr(unsafe.Pointer(&m)),0,0,0,1)
        if result==0{break}
        translateMessage.Call(uintptr(unsafe.Pointer(&m)))
        dispatch.Call(uintptr(unsafe.Pointer(&m)))
    }
}
const nativeWaitBudget=750*time.Millisecond
type nativeLiveResult struct{Schema,ID,Status,Text,Reason string}

func readNativeLiveResult(path,id string)(nativeLiveResult,bool){
    var r nativeLiveResult
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||!liveNoReparse(info)||info.Size()>8192{return r,false}
    data,e:=os.ReadFile(path)
    if e!=nil||json.Unmarshal(data,&r)!=nil||r.Schema!="ia-softpal-live-result-v1"||r.ID!=id{return r,false}
    switch r.Status{
    case "translated":return r,r.Text!=""
    case "preserved":return r,r.Reason=="already-local"&&r.Text==""
    case "unchanged","failed":return r,r.Text==""
    }
    return r,false
}
func (l *liveSession) useResult(r nativeLiveResult)string{
    if r.Status=="translated"{l.translated++;return r.Text}
    if r.Status=="preserved"{l.preserve();return ""}
    reason:=nativeWorkerReason(r.Reason)
    l.fail(reason,"OPUS: sin resultado ("+reason+")")
    return ""
}
func (l *liveSession) deferDraw(reason string,timeout bool){
    l.deferred++
    if timeout{l.timedOut++}
    l.countReason(reason)
    l.status="OPUS pendiente; juego reanudado con texto original"
}
func (l *liveSession) request(raw []byte)string{
    started:=time.Now()
    h:=sha256.Sum256(raw);id:=hex.EncodeToString(h[:])
    l.captured++
    readyPath:=filepath.Join(sideDir,"batch",liveReadyFolder,id+".json")
    readyResult,ready:=readNativeLiveResult(readyPath,id)
    ready=ready&&(readyResult.Status=="translated"||readyResult.Status=="preserved")
    // Notify OPUS even on a ready hit: the exact current line advances the
    // bounded background lookahead. The native draw never waits on a hit.
    request:=map[string]any{"schema":"ia-softpal-live-request-v1","id":id,"raw_b64":raw}
    var sent bool
    for attempt:=0;attempt<3;attempt++{
        if e:=liveJSON(filepath.Join(sideDir,"batch","live.request.json"),request);e==nil{sent=true;break}
        if ready||time.Since(started)>=nativeWaitBudget{break}
        time.Sleep(10*time.Millisecond)
    }
    if ready{l.readyHits++;return l.useResult(readyResult)}
    if !sent{l.deferDraw("request-write",false);return ""}
    if l.workerRunning!=nil&&!l.workerRunning(){l.deferDraw("worker-restarting",false);return ""}
    l.status="OPUS: preparando diálogo nativo"
    l.diagnostic()
    mailbox:=filepath.Join(sideDir,"batch","live.result.json")
    for deadline:=started.Add(nativeWaitBudget);time.Now().Before(deadline);{
        if r,ok:=readNativeLiveResult(readyPath,id);ok&&(r.Status=="translated"||r.Status=="preserved"){return l.useResult(r)}
        if r,ok:=readNativeLiveResult(mailbox,id);ok{return l.useResult(r)}
        if l.workerRunning!=nil&&!l.workerRunning(){l.deferDraw("worker-restarting",false);return ""}
        nativePump()
        time.Sleep(15*time.Millisecond)
    }
    l.deferDraw("worker-deferred",true)
    return ""
}
func (d *nativeDebugger) hit(tid uint32,c nativeWOWContext,site int)error{
    l:=d.l
    if site==1||site==3{
        if p,ok:=d.pending[tid];ok{
            if p.site!=site-1||!l.write(p.address,p.original){return fmt.Errorf("IA_SOFTPAL_RESTAURACION_BUFFER_FALLO")}
            delete(d.pending,tid);l.restored++;l.shown++;l.status="Español dibujado por SoftPAL";l.diagnostic()
        }
        return nil
    }
    if _,ok:=d.pending[tid];ok{return fmt.Errorf("IA_SOFTPAL_BUFFER_REENTRANTE")}
    if l.palBase==0{
        if base,ok:=livePalBase(gamePID);ok{l.palBase=base}else{l.reject("pal");return nil}
    }
    l.context=liveContext(l.read,l.palBase,l.script,l.table)
    addr,original,reason:=nativeBuffer(l.read,l.context,c,site)
    if addr==0{l.reject(reason);return nil}
    l.bound++

    end:=bytes.IndexByte(original,0)
    if why:=nativeSourceReason(original[:end]);why!=""{l.reject(why);return nil}
    translated:=l.request(original[:end])
    if translated==""{l.diagnostic();return nil}
    encoded:=nativeEncode(translated,len(original))
    if encoded==nil{l.fail("target-encoding-or-capacity","Traducción no compatible con el buffer nativo");l.diagnostic();return nil}
    // Write only the changed prefix and terminating NUL, not unrelated bytes.
    before:=append([]byte(nil),original[:len(encoded)]...)
    if !l.write(addr,encoded){
        if !l.write(addr,before){return fmt.Errorf("IA_SOFTPAL_RESTAURACION_BUFFER_FALLO")}
        l.fail("buffer-write","No se pudo sustituir el texto");l.diagnostic();return nil
    }
    d.pending[tid]=nativePending{addr,before,site}
    return nil
}

func nativeEventPtr(ev nativeDebugEvent,off int)uintptr{
    return uintptr(binary.LittleEndian.Uint64(ev.Data[off:off+8]))
}
func (d *nativeDebugger) step(ev nativeDebugEvent)(uintptr,error){
    switch ev.Code {
    case 3: // CREATE_PROCESS_DEBUG_EVENT
        if file:=nativeEventPtr(ev,0);file!=0{kernel32.NewProc("CloseHandle").Call(file)}
        base:=nativeEventPtr(ev,24)
        if base<=0xffffffff {d.base=uint32(base)}
        d.threads[ev.TID]=true
        d.verified=nativeCheckSites(d.l.read,d.base)
        if d.verified{d.arm(ev.TID)}else{d.l.status="Firmas nativas distintas; original conservado"}
    case 2: // CREATE_THREAD_DEBUG_EVENT
        d.threads[ev.TID]=true
        if d.verified{d.arm(ev.TID)}
    case 4: // EXIT_THREAD_DEBUG_EVENT
        if _,ok:=d.pending[ev.TID];ok{return nativeContinue,fmt.Errorf("IA_SOFTPAL_HILO_FINALIZADO")}
        delete(d.threads,ev.TID)
    case 6: // LOAD_DLL_DEBUG_EVENT
        if file:=nativeEventPtr(ev,0);file!=0{kernel32.NewProc("CloseHandle").Call(file)}
    case 1: // EXCEPTION_DEBUG_EVENT
        code:=liveU32(ev.Data[:],0)
        if code==nativeBreakpoint&&!d.initial||code==nativeWX86Breakpoint&&!d.wxinitial{
            if code==nativeBreakpoint{d.initial=true}else{d.wxinitial=true}
            if d.verified{
                if d.arm(ev.TID){d.l.status="Motor nativo preparado"}else{d.l.status="No se pudo preparar el hilo nativo"}
                d.l.diagnostic()
            }
            return nativeContinue,nil
        }
        if code!=nativeSingleStep&&code!=nativeWX86SingleStep{return nativeUnhandled,nil}
        if !d.verified{return nativeUnhandled,nil}
        h:=nativeThread(ev.TID);if h==0{return nativeUnhandled,nil}
        defer kernel32.NewProc("CloseHandle").Call(h)
        c,ok:=nativeGet(h);if !ok{return nativeUnhandled,nil}
        site:=-1
        for i,rva:=range nativeSites{
            if c.Eip==d.base+rva&&c.DR6&(1<<uint(i))!=0{site=i;break}
        }
        if site<0{return nativeUnhandled,nil}
        // Set Resume Flag so execution resumes at the stopped instruction,
        // rather than triggering the same hardware breakpoint indefinitely.
        c.EFlags|=0x10000
        c.DR6&^=0xf
        if !nativeSet(h,&c){return nativeContinue,fmt.Errorf("IA_SOFTPAL_HILO_NO_REANUDADO")}
        return nativeContinue,d.hit(ev.TID,c,site)
    }
    return nativeContinue,nil
}
func (d *nativeDebugger) run(pid uint32)error{
    wait:=kernel32.NewProc("WaitForDebugEvent")
    cont:=kernel32.NewProc("ContinueDebugEvent")
    var fatal error
    for{
        // The child is not stopped in an outstanding debug event here.
        // Restart a dead owned worker outside the renderer call.
        if d.l.maintainWorker!=nil{d.l.maintainWorker()}
        nativePump()
        var ev nativeDebugEvent
        ok,_,e:=wait.Call(uintptr(unsafe.Pointer(&ev)),50)
        if ok==0{
            if e==syscall.Errno(121)||e==syscall.Errno(258){continue}
            return fmt.Errorf("IA_SOFTPAL_DEBUG_EVENT: %w",e)
        }
        if ev.PID!=pid{return fmt.Errorf("IA_SOFTPAL_PROCESO_INESPERADO")}
        status:=uintptr(nativeContinue)
        if fatal==nil{
            var err error
            status,err=d.step(ev)
            if err!=nil{
                // Leave no modified buffer running on fatal restoration failure.
                fatal=err
                if ok,_,_:=kernel32.NewProc("TerminateProcess").Call(d.l.handle,1);ok==0{
                    return fatal
                }
                status=nativeContinue
            }
        }
        if ok,_,e:=cont.Call(uintptr(ev.PID),uintptr(ev.TID),status);ok==0{return fmt.Errorf("IA_SOFTPAL_CONTINUE: %w",e)}
        if ev.Code==5{return fatal}
    }
}
