//go:build windows && amd64

package main
import("bytes";"testing";"unsafe")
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
