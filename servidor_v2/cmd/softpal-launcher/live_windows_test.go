//go:build windows

package main

import (
    "bytes"
    "encoding/binary"
    "testing"
    "os"
    "os/exec"
    "strconv"
    "strings"
    "time"
    "unsafe"
)

func testLiveFixture(base uint32,write func(uint32,[]byte))([]byte,[]byte,uint32,uint32){
    // Synthetic task graph and synthetic text; no game assets involved.
    pal:=base
    glob:=base+0x1000;root:=base+0x2000;node:=base+0x3000
    ctx:=base+0x4000;tp:=base+0xd0000;sp:=base+0xd1000
    script:=append([]byte("Sv20"),bytes.Repeat([]byte{0x10},60)...)
    table:=append([]byte("_TEXT_LIST__"),bytes.Repeat([]byte{0x20},52)...)
    ptr:=func(address,val uint32){var b [4]byte;binary.LittleEndian.PutUint32(b[:],val);write(address,b[:])}
    ptr(pal+0x30aca70,glob);ptr(glob+0x2bc,root);ptr(root+0x1c,node)
    ptr(node,ctx);ptr(node+4,0x11e19c);ptr(node+0x24,node)
    ptr(node+0x14,base+0x3500);write(base+0x3500,[]byte("CTaskAdv\x00"))
    // File.dat and Mem.dat are deliberately distinct; the dialogue table
    // lives at +4 of the resource block and script has its own struct.
    ptr(ctx+0xc17fc,base+0xd2000);ptr(ctx+0xc1804,base+0xd3000)
    ptr(ctx+0xc1800,tp);ptr(ctx+0xc1810,uint32(len(table)))
    ptr(ctx+0xc7a6c,sp);ptr(ctx+0xc7a70,uint32(len(script)))
    write(tp,table);write(sp,script)
    ptr(ctx+8,1);ptr(ctx+0x14,1);ptr(ctx+0x1c,0x10001)
    write(ctx+0x208,[]byte("How are you?\x00"))
    return script,table,pal,ctx
}
func TestSoftpalLiveFixtureReadOnly(t *testing.T){
    mem:=map[uint32]byte{}
    write:=func(addr uint32,b []byte){for i,v:=range b{mem[addr+uint32(i)]=v}}
    read:=func(addr uint32,n int)[]byte{out:=make([]byte,n);for i:=range out{out[i]=mem[addr+uint32(i)]};return out}
    script,table,pal,ctx:=testLiveFixture(0x10000000,write)
    if got:=liveContext(read,pal,script,table);got!=ctx{t.Fatalf("context=%x want %x",got,ctx)}
    if got:=string(liveDialogue(read,ctx,table));got!="How are you?"{t.Fatalf("dialogue=%q",got)}
    write(ctx+0x208,[]byte("A dynamic line.\x00"))
    if got:=string(liveDialogue(read,ctx,table));got!="A dynamic line."{t.Fatal("stale dialogue",got)}
    write(ctx+0x1c,[]byte{2,0,1,0})
    if got:=string(liveDialogue(read,ctx,table));got!="A dynamic line."{t.Fatal("completed dialogue must stay visible",got)}
    write(ctx+0x1c,[]byte{0,0,0,0})
    if liveDialogue(read,ctx,table)!=nil{t.Fatal("inactive renderer should not show stale text")}
    table[0]^=1
    if liveContext(read,pal,script,table)!=0{t.Fatal("wrong resource header accepted")}
}
// The actual Windows API is exercised against a child process that owns an
// artificial engine-like memory graph. No proprietary binaries are executed.
func TestSoftpalLiveChildFixture(t *testing.T){
    if os.Getenv("IA_SOFTPAL_LIVE_CHILD")!="1"{return}
    // Reserve a sparse 52MB range at a 32-bit address. Commit only fixture pages.
    base,_,_:=kernel32.NewProc("VirtualAlloc").Call(0x24000000,0x3100000,0x3000,4)
    if base==0||base>0xffffffff{t.Fatal("fixture allocation")}
    defer kernel32.NewProc("VirtualFree").Call(base,0,0x8000)
    write:=func(addr uint32,b []byte){dst:=unsafe.Slice((*byte)(unsafe.Pointer(uintptr(addr))),len(b));copy(dst,b)}
    _,_,pal,_:=testLiveFixture(uint32(base),write)
    if err:=os.WriteFile(os.Getenv("IA_SOFTPAL_LIVE_SIGNAL"),[]byte(strconv.FormatUint(uint64(pal),16)),0600);err!=nil{t.Fatal(err)}
    time.Sleep(15*time.Second)
}
func TestSoftpalLiveActualReadProcessMemory(t *testing.T){
    signal:=t.TempDir()+"\\ready"
    cmd:=exec.Command(os.Args[0],"-test.run=^TestSoftpalLiveChildFixture$")
    cmd.Env=append(os.Environ(),"IA_SOFTPAL_LIVE_CHILD=1","IA_SOFTPAL_LIVE_SIGNAL="+signal)
    if e:=cmd.Start();e!=nil{t.Fatal(e)}
    defer func(){_ = cmd.Process.Kill();_ = cmd.Wait()}()
    var pal uint64
    for deadline:=time.Now().Add(8*time.Second);time.Now().Before(deadline);{
        if file,e:=os.ReadFile(signal);e==nil{pal,_=strconv.ParseUint(strings.TrimSpace(string(file)),16,32);if pal!=0{break}}
        time.Sleep(50*time.Millisecond)
    }
    if pal==0{t.Fatal("fixture process did not become ready")}
    h,_,_:=kernel32.NewProc("OpenProcess").Call(0x1010,0,uintptr(cmd.Process.Pid))
    if h==0{t.Fatal("read-only process handle")}
    l:=liveSession{handle:h}
    defer l.close()
    noop:=func(uint32,[]byte){}
    script,table,_,ctx:=testLiveFixture(uint32(pal),noop)
    got:=liveContext(l.read,uint32(pal),script,table)
    if got!=ctx||string(liveDialogue(l.read,got,table))!="How are you?"{t.Fatalf("native read failed: %x",got)}
}
