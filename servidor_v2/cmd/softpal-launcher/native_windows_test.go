//go:build windows && amd64

package main

import (
    "bytes"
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
}

func TestSoftpalNativeBufferBinding(t *testing.T){
    mem:=map[uint32]byte{}
    write:=func(a uint32,b []byte){for i,v:=range b{mem[a+uint32(i)]=v}}
    read:=func(a uint32,n int)[]byte{b:=make([]byte,n);for i:=range b{b[i]=mem[a+uint32(i)]};return b}
    put:=func(a,v uint32){write(a,[]byte{byte(v),byte(v>>8),byte(v>>16),byte(v>>24)})}
    ctx:=uint32(0x100000);c:=nativeWOWContext{Ebp:0x200000,Esp:0x1ffef0}
    put(c.Ebp+8,ctx);put(c.Ebp+12,ctx+8);put(c.Esp,ctx+0x208)
    write(ctx+0x208,[]byte("Hello\x00"))
    if a,b:=nativeBuffer(read,ctx,c,0);a!=ctx+0x208||len(b)!=260{t.Fatal("main buffer rejected")}
    put(c.Esp,c.Ebp-0x208);c.Esp=c.Ebp-0x234;put(c.Esp,c.Ebp-0x208)
    write(c.Ebp-0x208,[]byte("World\x00"))
    if a,b:=nativeBuffer(read,ctx,c,2);a!=c.Ebp-0x208||len(b)!=256{t.Fatal("append buffer rejected")}
    put(c.Ebp+12,ctx+16)
    if a,_:=nativeBuffer(read,ctx,c,2);a!=0{t.Fatal("unrelated object accepted")}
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
    markers:=[2][]byte{{0xb9,0x19,0x23,0x14,0x67},{0xb9,0x1a,0x23,0x14,0x67}}
    var sites [2]uint32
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
        c.DR[0]=base+sites[0];c.DR[1]=base+sites[1];c.DR7=(c.DR7&0xff00)|5;c.DR6&^=0xf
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
                if c.Eip==base+sites[0]&&c.DR6&1!=0{
                    buffer=c.Eax;original=l.read(buffer,6)
                    if string(original)!="Hello\x00"||!l.write(buffer,[]byte("Salve\x00")){t.Fatal("fixture substitute")}
                    hits++
                }else if c.Eip==base+sites[1]&&c.DR6&2!=0{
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
            if e!=nil||hits!=2{t.Fatalf("native render/restore fixture: hits=%d, exit=%v",hits,e)}
            return
        }
    }
    t.Fatal("native renderer fixture timed out")
}
