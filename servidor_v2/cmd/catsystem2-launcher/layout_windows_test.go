//go:build windows && amd64

package main
import("bytes";"testing";"unsafe";"encoding/binary";"encoding/hex";"os";"path/filepath";"syscall")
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

// Build a neutral CatScene instance and its native record tables in a
// suspended x86 address space. A result that arrives after the scene was
// loaded changes only EAX; the original allocation remains identical.
func TestCatSystem2LateDialogue(t *testing.T){
 exe:=filepath.Join(os.Getenv("WINDIR"),"SysWOW64","cmd.exe")
 command,_:=syscall.UTF16FromString("\""+exe+"\"")
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))}
 var pi syscall.ProcessInformation
 if e:=syscall.CreateProcess(syscall.StringToUTF16Ptr(exe),&command[0],nil,nil,false,4,nil,nil,&si,&pi);e!=nil{t.Fatal(e)}
 defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread))
 defer kernel32.NewProc("TerminateProcess").Call(uintptr(pi.Process),0)
 d:=debugger{handle:uintptr(pi.Process),base:0x400000,ipc:t.TempDir(),callers:map[uint32]bool{0x11554a:true}}
 addr,_,_:=kernel32.NewProc("VirtualAllocEx").Call(d.handle,0,4096,0x3000,4)
 if addr==0||addr>0xffffffff{t.Fatal("fixture allocation")}
 defer d.release(uint32(addr))
 base:=uint32(addr);instance,stack,allocation:=base+0x100,base+0x200,base+0x300
 table,offsets,data:=allocation+16,allocation+24,allocation+28
 raw:=[]byte("Hello.");native:=append([]byte{1,0x20},append(raw,0)...)
 object:=make([]byte,0x28);put:=func(b []byte,i int,v uint32){binary.LittleEndian.PutUint32(b[i:],v)}
 put(object,4,1);put(object,0xc,allocation);put(object,0x10,table);put(object,0x14,offsets);put(object,0x18,data);put(object,0x1c,uint32(len(native)))
 inputs:=make([]byte,12);put(inputs,0,1)
 args:=make([]byte,12);put(args,0,d.base+0x11554a)
 if !d.write(instance,object)||!d.write(table,inputs)||!d.write(data,native)||!d.write(stack,args){t.Fatal("fixture write")}
 hash,id:=sourceID([]byte("scene")),sourceID([]byte("id"))
 d.scenes=map[uint32]string{instance:hash};d.mapping=map[string]sceneEntry{hash:{ID:id}}
 c:=wowContext{Ecx:data,Eax:data+2,Edx:instance,Esp:stack}
 d.dialogue(&c)
 if c.Eax!=data+2||d.status.LinePending!=1{t.Fatal("missing result should leave original")}
 out:=[]byte("Hola, esta frase es mucho mas larga.")
 jsonFile(filepath.Join(d.ipc,"messages-"+id+".json"),lineTable{Schema:"ia-catsystem2-line-map-v3",ID:id,Records:map[int]lineEntry{0:{Source:sourceID(raw),Hex:hex.EncodeToString(out)}}})
 d.dialogue(&c)
 if c.Eax==data+2||!bytes.Equal(d.read(c.Eax,len(out)+1),append(out,0)){t.Fatal("late result not delivered")}
 if !bytes.Equal(d.read(data,len(native)),native)||!bytes.Equal(d.read(instance,len(object)),object){t.Fatal("original scene mutated")}
 // Type 0x30 is not a dialogue. Even identical text never redirects.
 native[1]=0x30;if !d.write(data,native){t.Fatal("fixture write")}
 c.Eax=data+2;d.dialogue(&c)
 if c.Eax!=data+2{t.Fatal("non-dialogue redirected")}
}
