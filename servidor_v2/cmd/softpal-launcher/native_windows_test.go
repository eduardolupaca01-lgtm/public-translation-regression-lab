//go:build windows && amd64

package main

import (
    "bytes"
    "crypto/sha256"
    "encoding/hex"
    "debug/pe"
    "os"
    "os/exec"
    "path/filepath"
    "runtime"
    "syscall"
    "testing"
    "time"
    "unsafe"
)

func TestSoftpalNativeContextLayout(t *testing.T){
    if unsafe.Sizeof(nativeWOWContext{})!=716||unsafe.Offsetof(nativeWOWContext{}.Eip)!=184||
        unsafe.Offsetof(nativeWOWContext{}.Esp)!=196||unsafe.Sizeof(nativeDebugEvent{})!=176||
        unsafe.Offsetof(nativeDebugEvent{}.Data)!=16{t.Fatal("Windows ABI mismatch")}
}

func TestSoftpalNativeEncoding(t *testing.T){
    if got:=string(nativeEncode("¿Cómo estás, niño?",260));got!="Como estas, nino?\x00"{t.Fatalf("encoded: %q",got)}
    for _,s:=range []string{"<c1>bad","foo\x00bar","one\ntwo",string(bytes.Repeat([]byte("a"),256))}{
        if nativeEncode(s,260)!=nil{t.Fatal("accepted unsafe translation")}
    }
    if nativeEncode("12345",5)!=nil{t.Fatal("buffer overflow accepted")}
    if nativeSource([]byte("Open <c>door</c>")){t.Fatal("unsupported control accepted")}
    if !nativeSource([]byte("Open the <br> door.")){t.Fatal("known break rejected")}
    if !nativeSource([]byte("Open the door.\x81\xf4")){t.Fatal("known note glyph rejected")}
    if !nativeSource([]byte("Open \x81\x01 the door.")){t.Fatal("verified malformed separator rejected")}
    if !nativeSource([]byte("Open \x81\x01<br>the door.")){t.Fatal("separator before break rejected")}
    for _,raw:=range []string{"Open \x01 the door.","Open \x81\x02 the door.","\x81\x01Open the door."}{
        if nativeSource([]byte(raw)){t.Fatal("unknown control accepted")}
    }
    if nativeSourceReason([]byte("Open \x01 the door."))!="source-control-01"{t.Fatal("control code not diagnosed")}
    if nativeSourceReason([]byte("..."))!="source-nonlexical"{t.Fatal("punctuation not distinguished")}
    if nativeSourceReason([]byte("Open <c>door</c>"))!="source-markup"{t.Fatal("markup not distinguished")}
    if nativeWorkerReason("model-rejected")!="worker-model-rejected"||nativeWorkerReason("game text 123")!="worker-unspecified"{t.Fatal("invalid diagnostic code accepted")}
    l:=liveSession{}
    l.fail("worker-model-rejected","original conserved")
    if l.failed!=1||l.unsupported!=0||l.rejects["worker-model-rejected"]!=1{t.Fatal("failure classification lost")}
    l.preserve()
    if l.preserved!=1||l.failed!=1||l.translated!=0||l.shown!=0{t.Fatal("neutral expression counted as translation or failure")}
}

func TestSoftpalNativeLiveNeverWaitsForDeadWorker(t *testing.T){
    previous:=sideDir
    sideDir=t.TempDir()
    defer func(){sideDir=previous}()
    batch:=filepath.Join(sideDir,"batch")
    if e:=os.Mkdir(batch,0700);e!=nil{t.Fatal(e)}
    if e:=clearLiveReady(batch);e!=nil{t.Fatal(e)}
    l:=liveSession{workerRunning:func()bool{return false}}
    started:=time.Now()
    if got:=l.request([]byte("Please open the door."));got!=""{t.Fatal("unexpected translation")}
    if time.Since(started)>500*time.Millisecond||l.deferred!=1||l.failed!=0{t.Fatal("dead OPUS blocked the draw")}
    // Exact ready responses remain usable even when the worker has died.
    raw:=[]byte("Good morning.")
    hash:=sha256.Sum256(raw)
    id:=hex.EncodeToString(hash[:])
    if e:=liveJSON(filepath.Join(batch,liveReadyFolder,id+".json"),map[string]any{
        "schema":"ia-softpal-live-result-v1","id":id,"status":"translated","text":"Buenos dias.","reason":"",
    });e!=nil{t.Fatal(e)}
    if got:=l.request(raw);got!="Buenos dias."||l.readyHits!=1{t.Fatal("ready response not reused")}
    l.workerRunning=func()bool{return true}
    started=time.Now()
    if got:=l.request([]byte("The bus is here."));got!=""{t.Fatal("unexpected result")}
    if time.Since(started)>1500*time.Millisecond||l.timedOut!=1||l.deferred!=2||l.failed!=0{
        t.Fatal("unresponsive OPUS exceeded bounded draw wait")
    }
}
func TestSoftpalNativeBufferBinding(t *testing.T){
    mem:=map[uint32]byte{}
    write:=func(a uint32,b []byte){for i,v:=range b{mem[a+uint32(i)]=v}}
    read:=func(a uint32,n int)[]byte{b:=make([]byte,n);for i:=range b{b[i]=mem[a+uint32(i)]};return b}
    put:=func(a,v uint32){write(a,[]byte{byte(v),byte(v>>8),byte(v>>16),byte(v>>24)})}
    ctx:=uint32(0x100000)
    c:=nativeWOWContext{Ebp:0x200000}
    obj:=ctx+8
    put(c.Ebp+8,ctx);put(c.Ebp+12,obj)
    setup:=func(site int,target uint32){
        frame:=uint32(0x130);if site==2{frame=0x254}
        c.Esp=c.Ebp-frame
        for i,v:=range []uint32{1,target,obj+0x3c,obj+0x40,640,120,16,8,obj+0x1e8,obj+0x1cc}{
            put(c.Esp+uint32(i*4),v)
        }
    }
    target:=ctx+0x208
    write(target,[]byte("Hello\x00"))
    setup(0,target)
    if a,b,r:=nativeBuffer(read,ctx,c,0);a!=target||len(b)!=260||r!=""{t.Fatalf("main buffer rejected: %s",r)}
    // Regression: the expansion routine modifies its arguments. The old
    // site would see the NUL/end pointer, not the beginning.
    c.Esp=c.Ebp-0x110;put(c.Esp,target+5)
    if a,_,r:=nativeBuffer(read,ctx,c,0);a!=0||r!="frame"{t.Fatal("preparation frame accepted as draw frame")}
    setup(0,target+5)
    if a,_,r:=nativeBuffer(read,ctx,c,0);a!=0||r!="draw-text-pointer"{t.Fatal("advanced cursor accepted")}
    setup(0,target);put(c.Esp+8,obj+0x40)
    if a,_,r:=nativeBuffer(read,ctx,c,0);a!=0||r!="draw-object-arguments"{t.Fatal("foreign draw object accepted")}
    target=c.Ebp-0x208
    write(target,[]byte("World\x00"))
    setup(2,target)
    if a,b,r:=nativeBuffer(read,ctx,c,2);a!=target||len(b)!=256||r!=""{t.Fatalf("append buffer rejected: %s",r)}
    put(c.Ebp+12,ctx+16)
    if a,_,r:=nativeBuffer(read,ctx,c,2);a!=0||r!="dialogue-object"{t.Fatal("unrelated object accepted")}
    put(c.Ebp+12,obj)
    write(target,bytes.Repeat([]byte("x"),256))
    if a,_,r:=nativeBuffer(read,ctx,c,2);a!=0||r!="unterminated"{t.Fatal("unterminated text accepted")}
}

// Real Windows x64->WOW64 debugger round trip; a neutral x86 program reads
// the temporary string, then verifies that it was restored before continuing.
// No game assets, generated game code or third-party binary is distributed.
func TestSoftpalNativeWindowsRoundTrip(t *testing.T){
    fixture:=filepath.Join(t.TempDir(),"native32.exe")
    build:=exec.Command("go","build","-o",fixture,"./testdata/native32")
    build.Env=append(os.Environ(),"GOOS=windows","GOARCH=386","CGO_ENABLED=0")
    if out,e:=build.CombinedOutput();e!=nil{t.Fatalf("x86 fixture build: %v %s",e,out)}
    p,e:=pe.Open(fixture);if e!=nil{t.Fatal(e)}
    section:=p.Section(".text");if section==nil{p.Close();t.Fatal("fixture text section")}
    code,e:=section.Data();rva:=section.VirtualAddress;p.Close();if e!=nil{t.Fatal(e)}
    markers:=[4][]byte{{0xb9,0x19,0x23,0x14,0x67},{0xb9,0x1a,0x23,0x14,0x67},{0xb9,0x1b,0x23,0x14,0x67},{0xb9,0x1c,0x23,0x14,0x67}}
    var sites [4]uint32
    for i,m:=range markers{
        at:=bytes.Index(code,m)
        if at<0||bytes.Count(code,m)!=1{t.Fatal("fixture marker not unique")}
        sites[i]=rva+uint32(at)
    }
    runtime.LockOSThread()
    defer runtime.UnlockOSThread()
    child:=exec.Command(fixture)
    child.SysProcAttr=&syscall.SysProcAttr{CreationFlags:2}
    child.Env=append(os.Environ(),"GOMAXPROCS=1")
    if e:=child.Start();e!=nil{t.Fatal(e)}
    pid:=uint32(child.Process.Pid)
    exited:=false
    defer func(){if !exited{_ = child.Process.Kill();kernel32.NewProc("DebugActiveProcessStop").Call(uintptr(pid));_ = child.Wait()}}()
    h,_,_:=kernel32.NewProc("OpenProcess").Call(0x1039,0,uintptr(pid))
    if h==0{t.Fatal("fixture process access")}
    l:=liveSession{handle:h}
    defer l.close()
    base:=uint32(0)
    arm:=func(tid uint32){
        thread:=nativeThread(tid);if thread==0{return}
        defer kernel32.NewProc("CloseHandle").Call(thread)
        c,ok:=nativeGet(thread);if !ok{return}
        for i,site:=range sites{c.DR[i]=base+site};c.DR7=(c.DR7&0xff00)|0x55;c.DR6&^=0xf
        nativeSet(thread,&c)
    }
    var original []byte
    var buffer uint32
    hits:=0
    deadline:=time.Now().Add(25*time.Second)
    for time.Now().Before(deadline){
        var ev nativeDebugEvent
        ok,_,err:=kernel32.NewProc("WaitForDebugEvent").Call(uintptr(unsafe.Pointer(&ev)),100)
        if ok==0{if err==syscall.Errno(121)||err==syscall.Errno(258){continue};t.Fatal(err)}
        status:=uintptr(nativeContinue)
        switch ev.Code{
        case 3:
            base=uint32(nativeEventPtr(ev,24))
            if x:=nativeEventPtr(ev,0);x!=0{kernel32.NewProc("CloseHandle").Call(x)}
            arm(ev.TID)
        case 2:arm(ev.TID)
        case 6:if x:=nativeEventPtr(ev,0);x!=0{kernel32.NewProc("CloseHandle").Call(x)}
        case 1:
            code:=liveU32(ev.Data[:],0)
            if code==nativeBreakpoint||code==nativeWX86Breakpoint{arm(ev.TID)}else if code==nativeSingleStep||code==nativeWX86SingleStep{
                h:=nativeThread(ev.TID)
                if h==0{t.Fatal("fixture thread")}
                c,ok:=nativeGet(h)
                if !ok{t.Fatal("fixture context")}
                site:=-1
                for i,rva:=range sites{if c.Eip==base+rva&&c.DR6&(1<<uint(i))!=0{site=i;break}}
                if site==0||site==2{
                    ctx:=livePtr(l.read,c.Ebp+8)
                    var originalFull []byte
                    var reason string
                    buffer,originalFull,reason=nativeBuffer(l.read,ctx,c,site)
                    if reason!=""{t.Fatalf("real x86 draw frame rejected: %s (site=%d)",reason,site)}
                    expected,replacement:="Hello\x00","Salve\x00"
                    if site==2{expected,replacement="World\x00","Mundo\x00"}
                    original=append([]byte(nil),originalFull[:len(replacement)]...)
                    if string(original)!=expected||!l.write(buffer,[]byte(replacement)){t.Fatal("fixture substitute")}
                    hits++
                }else if site==1||site==3{
                    if !l.write(buffer,original){t.Fatal("fixture restore")}
                    hits++
                }else{status=nativeUnhandled}
                if status==nativeContinue{c.EFlags|=0x10000;c.DR6&^=0xf;if !nativeSet(h,&c){t.Fatal("resume flag")}}
                kernel32.NewProc("CloseHandle").Call(h)
            }else{status=nativeUnhandled}
        }
        if ok,_,err:=kernel32.NewProc("ContinueDebugEvent").Call(uintptr(ev.PID),uintptr(ev.TID),status);ok==0{t.Fatal(err)}
        if ev.Code==5{
            e:=child.Wait();exited=true
            if e!=nil||hits!=4{t.Fatalf("native render/restore fixture: hits=%d, exit=%v",hits,e)}
            return
        }
    }
    t.Fatal("native renderer fixture timed out")
}
