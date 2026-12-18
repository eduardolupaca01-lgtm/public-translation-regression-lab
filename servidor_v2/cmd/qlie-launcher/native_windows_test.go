//go:build windows && amd64
package main
import("bytes";"encoding/binary";"os";"path/filepath";"syscall";"testing";"time";"unsafe")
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
 // Two physical calls in quick succession must preserve separate
 // request files, and a contextual suffix must override a generic one.
 second:=a+1024
 raw2:=delphiString([]byte("At last."));if !d.write(second,raw2){t.Fatal("second source")}
 k2:=key("At last.")
 jsonFile(filepath.Join(ipc,"out-"+k2+".json"),map[string]string{"schema":"ia-qlie-result-v1","id":k2,"text":"Al fin."})
 jsonFile(filepath.Join(ipc,"out-"+k+"-"+k2+".json"),map[string]string{"schema":"ia-qlie-result-v1","id":k2,"previous":k,"text":"Finalmente."})
 ctx=wowContext{Esp:stack,Edx:second+8,Edi:object}
 d.translate(&ctx)
 if string(d.cstring(ctx.Edx))!="Finalmente."||d.status.Pending!=0{t.Fatal("contextual physical substitution failed")}
 d.lastRequest=time.Time{};d.flushRequest()
 if _,e:=os.Stat(filepath.Join(ipc,"req-"+k+".json"));e!=nil{t.Fatal("first mailbox lost")}
 if _,e:=os.Stat(filepath.Join(ipc,"req-"+k2+"-"+k+".json"));e!=nil{t.Fatal("second mailbox lost")}
 if !bytes.Equal(d.read(second,len(raw2)),raw2){t.Fatal("second source modified")}
 // The second line begins with a literal brace (previously rejected).
 third:=a+1536
 raw3:=delphiString([]byte("{Meet me tomorrow}.\x81\x76"))
 if !d.write(third,raw3){t.Fatal("third source")}
 k3:=key("'Meet me tomorrow'.")
 jsonFile(filepath.Join(ipc,"out-"+k3+".json"),map[string]string{"schema":"ia-qlie-result-v1","id":k3,"text":"'Nos vemos manana'."})
 ctx=wowContext{Esp:stack,Edx:third+8,Edi:object}
 d.translate(&ctx)
 if string(d.cstring(ctx.Edx))!="'Nos vemos manana'.\x81\x76"||d.status.LiteralQuotes!=1||d.status.FormatRejected!=0{t.Fatal("literal quote substitution failed")}
 if !bytes.Equal(d.read(third,len(raw3)),raw3){t.Fatal("third source modified")}
 unchanged:=a+2048
 raw4:=delphiString([]byte("OK."))
 if !d.write(unchanged,raw4){t.Fatal("unchanged source")}
 k4:=key("OK.")
 jsonFile(filepath.Join(ipc,"out-"+k4+".json"),map[string]string{"schema":"ia-qlie-result-v1","id":k4,"text":"OK."})
 ctx=wowContext{Esp:stack,Edx:unchanged+8,Edi:object}
 d.translate(&ctx)
 if ctx.Edx!=unchanged+8||d.status.Preserved!=1||d.status.Pending!=0||d.status.TargetRejected!=0{t.Fatal("valid unchanged fragment misclassified")}
}

func TestQLIEBadgeMeasuresContent(t *testing.T){
 dc,_,_:=user32.NewProc("GetDC").Call(0)
 if dc==0{t.Skip("no Windows display DC")}
 user32.NewProc("ReleaseDC").Call(0,dc)
 shortW,shortH:=detailSize("IA Traductora | QLIE | F10",520,200)
 longW,longH:=detailSize("IA Traductora | QLIE | F10\nOPUS: traduccion en segundo plano\nCapturas: 21 · sustituidas: 12 · pendientes: 9",520,200)
 if shortW<=16||shortH<=16||longW<=shortW||longH<=shortH||longW>520||longH>200{t.Fatalf("incorrect text size: %dx%d / %dx%d",shortW,shortH,longW,longH)}
 w,h:=detailSize("IA Traductora | QLIE | F10\nOPUS: traduccion en segundo plano",140,150)
 if w>140||h>150||w<32||h<16{t.Fatal("panel outside client area")}
}
