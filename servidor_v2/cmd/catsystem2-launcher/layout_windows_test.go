//go:build windows && amd64

package main
import("bytes";"testing";"unsafe";"encoding/binary";"os";"path/filepath";"syscall")
func TestCatSystem2Wow64Layout(t *testing.T){
 var c wowContext;var e debugEvent;var m memoryInfo
 if unsafe.Sizeof(c)!=716||unsafe.Offsetof(c.Eax)!=176||unsafe.Offsetof(c.Eip)!=184||unsafe.Offsetof(e.Data)!=16||unsafe.Sizeof(m)!=48{t.Fatal("native structure ABI changed")}
}

func TestCatSystem2NativeMemory(t *testing.T){
    addr,_,_:=kernel32.NewProc("VirtualAlloc").Call(0x30000000,4096,0x3000,4)
    if addr==0||addr>0xffffffff{t.Fatal("cannot reserve neutral x86-sized memory")}
    defer kernel32.NewProc("VirtualFree").Call(addr,0,0x8000)
    process,_,_:=kernel32.NewProc("GetCurrentProcess").Call()
    d:=debugger{handle:process}
    raw:=[]byte("Thank you for your help.\x00NEUTRAL")
    if !d.writable(uint32(addr),len(raw))||!d.write(uint32(addr),raw){t.Fatal("fixture memory unavailable")}
    if !bytes.Equal(d.cstring(uint32(addr)),raw[:len(raw)-8]){t.Fatal("incorrect string boundary")}
    result:=nativeReplacement(d.cstring(uint32(addr)),"4772616369617320706f722074752061797564612e")
    if len(result)==0||!d.write(uint32(addr),result){t.Fatal("native write failed")}
    if !bytes.Equal(d.read(uint32(addr)+uint32(len(raw)-7),7),[]byte("NEUTRAL")){t.Fatal("neighboring bytes modified")}
}

// A real suspended WOW64 address space, using only neutral fixtures.
// Neither the original source nor the caller's return address is changed.
func TestCatSystem2SceneRemoteArguments(t *testing.T){
    exe:=filepath.Join(os.Getenv("WINDIR"),"SysWOW64","cmd.exe")
    if _,e:=os.Stat(exe);e!=nil{t.Fatal("WOW64 fixture unavailable",e)}
    command,_:=syscall.UTF16FromString("\""+exe+"\"")
    si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))}
    var pi syscall.ProcessInformation
    if e:=syscall.CreateProcess(syscall.StringToUTF16Ptr(exe),&command[0],nil,nil,false,4,nil,nil,&si,&pi);e!=nil{t.Fatal(e)}
    defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread))
    defer kernel32.NewProc("TerminateProcess").Call(uintptr(pi.Process),0)
    d:=debugger{handle:uintptr(pi.Process),pending:map[uint32]pendingScene{},retry:map[uint32]bool{}}
    addr,_,_:=kernel32.NewProc("VirtualAllocEx").Call(d.handle,0,4096,0x3000,4)
    if addr==0||addr>0xffffffff{t.Fatal("allocate x86 fixture")}
    defer d.release(uint32(addr))
    stack:=uint32(addr);source:=stack+128
    raw:=make([]byte,40);copy(raw,"CatScene");binary.LittleEndian.PutUint32(raw[12:],24)
    blob:=make([]byte,144);copy(blob,"CatScene");binary.LittleEndian.PutUint32(blob[12:],128)
    original:=make([]byte,12);binary.LittleEndian.PutUint32(original,0x500000)
    copy(original[4:],sceneArguments(source,len(raw)))
    if !d.write(stack,original)||!d.write(source,raw){t.Fatal("write fixture")}
    ctx:=wowContext{Esp:stack,Ecx:0x600000}
    pending,e:=d.redirect(&ctx,original,blob,12)
    if e!=nil||pending.remote==0{t.Fatal("redirect",e)}
    if !bytes.Equal(d.read(stack,4),original[:4])||!bytes.Equal(d.read(source,len(raw)),raw){t.Fatal("source or return address changed")}
    if !bytes.Equal(d.read(stack+4,8),sceneArguments(pending.remote,len(blob)))||!bytes.Equal(d.read(pending.remote,len(blob)),blob){t.Fatal("replacement arguments invalid")}
    d.pending[1]=pending
    ctx.Eip=pending.ret;ctx.Esp=stack+12;ctx.Eax=1
    if e:=d.returned(1,&ctx);e!=nil||d.status.NativeRecords!=12||d.read(pending.remote,1)!=nil{t.Fatal("temporary input not released",e)}
}
