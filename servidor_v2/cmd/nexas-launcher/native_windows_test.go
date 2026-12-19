//go:build windows && amd64
package main
import (
 "encoding/binary"
 "os"
 "path/filepath"
 "runtime"
 "testing"
 "time"
 "unsafe"
)
// Original synthetic 32-bit PE, only code necessary to exercise the
// native copy-site protocol. No game data or executable is packaged.
func fixturePE()[]byte{
 b:=make([]byte,0x70600)
 put16:=func(i int,n uint16){binary.LittleEndian.PutUint16(b[i:],n)}
 put32:=func(i int,n uint32){binary.LittleEndian.PutUint32(b[i:],n)}
 copy(b,"MZ");put32(0x3c,0x80);copy(b[0x80:],"PE\x00\x00")
 put16(0x84,0x14c);put16(0x86,3);put16(0x94,224);put16(0x96,0x103)
 o:=0x98;put16(o,0x10b);put32(o+4,0x70000);put32(o+8,0x400)
 put32(o+16,0x1000);put32(o+20,0x1000);put32(o+24,0x71000)
 put32(o+28,0x400000);put32(o+32,0x1000);put32(o+36,0x200)
 put16(o+40,5);put16(o+48,5);put32(o+56,0x73000);put32(o+60,0x200)
 put16(o+68,2);put32(o+72,0x100000);put32(o+76,0x1000)
 put32(o+80,0x100000);put32(o+84,0x1000);put32(o+92,16)
 put32(o+104,0x72000);put32(o+108,40)
 put32(o+192,0x72050);put32(o+196,8)
 section:=func(i int,name string,rva,size,off,flags uint32){
  copy(b[i:i+8],name);put32(i+8,size);put32(i+12,rva);put32(i+16,size);put32(i+20,off);put32(i+36,flags)
 }
 section(0x178,".text",0x1000,0x70000,0x200,0x60000020)
 section(0x1a0,".data",0x71000,0x200,0x70200,0xc0000040)
 section(0x1c8,".idata",0x72000,0x200,0x70400,0xc0000040)
 at:=func(a uintptr)int{return int(a-0x401000)+0x200}
 // Parent object and reference string. Simulate normal source -> copy call.
 source:=[]byte{0xbe,0x00,0x11,0x47,0x00,0x6a,0xff,0x6a,0x00,0x68,0x00,0x10,0x47,0x00,0xe9}
 start:=at(0x401000);copy(b[start:],source);put32(start+len(source),uint32(nativeCopy)-0x401000-uint32(len(source)+4))
 copy(b[at(dialogueConstructor):],constructorSignature)
 for a,s:=range nativeSignatures{copy(b[at(a):],s)}
 // Copy-target fixture checks new inline string "Hola!" and returns 0.
 target:=[]byte{0x8b,0x54,0x24,0x04,0x83,0x7a,0x14,0x05,0x75,0x10,0x81,0x7a,0x04,0x48,0x6f,0x6c,0x61,0x75,0x07,0x80,0x7a,0x08,0x21,0x75,0x01,0x31,0xc0,0xc2,0x0c,0x00,0xb8,0x01,0x00,0x00,0x00,0xc2,0x0c,0x00}
 // Correct the three conditional branches to the failure instruction.
 target[9]=20;target[18]=11;target[24]=5
 copy(b[at(uintptr(nativeCopyTarget)):],target)
 copy(b[at(nativeCopy+5):],[]byte{0x50,0xff,0x15,0x50,0x20,0x47,0x00})
 str,_:=nativeString(0x471000,[]byte("Hello"));copy(b[0x70200:],str);put32(0x70300,dialogueVtable)
 i:=0x70400;put32(i,0x72040);put32(i+12,0x72070);put32(i+16,0x72050)
 put32(i+0x40,0x72080);put32(i+0x50,0x72080)
 copy(b[i+0x70:],"KERNEL32.dll\x00");copy(b[i+0x82:],"ExitProcess\x00")
 return b
}
func TestNEXASNativeWindowsDebugReplacement(t *testing.T){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 if unsafe.Sizeof(wowContext{})!=716||unsafe.Sizeof(debugEvent{})!=176{t.Fatal("Win32 context ABI")}
 root:=t.TempDir();p:=filepath.Join(root,"fixture.exe");if e:=os.WriteFile(p,fixturePE(),0700);e!=nil{t.Fatal(e)}
 d,e:=startNative(p,root);if e!=nil{t.Fatal(e)};defer d.close()
 defer k32.NewProc("TerminateProcess").Call(uintptr(d.pi.Process),1)
 deadline:=time.Now().Add(15*time.Second);n:=0
 for time.Now().Before(deadline){
  done,e:=d.step(func(src []byte,_ bool)[]byte{n++;if string(src)!="Hello"{return nil};return []byte("Hola!")})
  if e!=nil{t.Fatal(e)}
  if done{
   var code uint32
   ok,_,_:=k32.NewProc("GetExitCodeProcess").Call(uintptr(d.pi.Process),uintptr(unsafe.Pointer(&code)))
   if n!=1||d.applied!=1||ok==0||code!=0{t.Fatalf("native replacement failed: captures=%d applied=%d status=%d",n,d.applied,code)}
   return
  }
 }
 t.Fatal("debug fixture timeout")
}
