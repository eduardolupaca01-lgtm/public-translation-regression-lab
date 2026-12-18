//go:build windows && amd64
package main
import("bytes";"encoding/binary";"os";"path/filepath";"syscall";"testing";"unsafe")
func TestQLIEWow64RemoteString(t *testing.T){
 var ctx wowContext;var event debugEvent
 if unsafe.Sizeof(ctx)!=716||unsafe.Offsetof(ctx.Edx)!=168||unsafe.Offsetof(ctx.Eip)!=184||unsafe.Offsetof(event.Data)!=16{t.Fatal("ABI mismatch")}
 exe:=filepath.Join(os.Getenv("WINDIR"),"SysWOW64","cmd.exe");command,_:=syscall.UTF16FromString("\""+exe+"\"")
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))};var pi syscall.ProcessInformation
 if err:=syscall.CreateProcess(syscall.StringToUTF16Ptr(exe),&command[0],nil,nil,false,4,nil,nil,&si,&pi);err!=nil{t.Fatal(err)}
 defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread));defer kernel32.NewProc("TerminateProcess").Call(uintptr(pi.Process),0)
 ipc:=t.TempDir();d:=debugger{handle:uintptr(pi.Process),base:0x400000,ipc:ipc,callers:map[uint32]bool{0x146e81:true},results:map[string]string{}}
 addr,_,_:=kernel32.NewProc("VirtualAllocEx").Call(d.handle,0,4096,0x3000,4);if addr==0||addr>0xffffffff{t.Fatal("neutral allocation")}
 a:=uint32(addr);stack:=a+32;source:=a+128;object:=a+256;name:=a+384
 raw:=delphiString([]byte("Thank you."));if !d.write(source,raw){t.Fatal("source write")}
 ret:=make([]byte,4);binary.LittleEndian.PutUint32(ret,0x546e81);d.write(stack,ret)
 descriptor:=make([]byte,8);binary.LittleEndian.PutUint32(descriptor[4:],name);d.write(object+0x20,descriptor);d.write(name,[]byte("0_MessageText,0\x00"))
 ctx=wowContext{Esp:stack,Edx:source+8,Edi:object}
 d.translate(&ctx);if ctx.Edx!=source+8||d.status.Pending!=1{t.Fatal("unexpected pending replacement")}
 k:=key("Thank you.");jsonFile(filepath.Join(ipc,"out-"+k+".json"),map[string]string{"schema":"ia-qlie-result-v1","id":k,"text":"Muchas gracias por tu ayuda."})
 d.translate(&ctx)
 if ctx.Edx==source+8||d.status.Applied!=1||!bytes.Equal(d.read(source,len(raw)),raw){t.Fatal("late result not applied or source modified")}
 if string(d.cstring(ctx.Edx))!="Muchas gracias por tu ayuda."{t.Fatal("wrong text")}
}
