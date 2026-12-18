//go:build windows && amd64

package main

import(
 "encoding/binary"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
 "syscall"
 "testing"
 "time"
 "unsafe"
)

func nameEvent()debugEvent{
 e:=debugEvent{Code:1,PID:123,TID:456}
 binary.LittleEndian.PutUint32(e.Data[:4],msVCThreadName)
 binary.LittleEndian.PutUint32(e.Data[24:28],4)
 binary.LittleEndian.PutUint64(e.Data[32:40],0x1000)
 binary.LittleEndian.PutUint64(e.Data[40:48],0x123400)
 binary.LittleEndian.PutUint64(e.Data[48:56],0xffffffff)
 binary.LittleEndian.PutUint32(e.Data[152:156],1)
 return e
}

func TestMAGESThreadNameNotificationPolicy(t *testing.T){
 d:=debugger{folder:t.TempDir()}
 good:=nameEvent()
 if got:=d.step(good);got!=continueEvent||d.status.ThreadNames!=1||d.status.UnhandledEvents!=0{
  t.Fatalf("valid thread name not acknowledged: decision=%x status=%+v",got,d.status)
 }
 // Only a valid first-chance, continuable, four-parameter x86 notification
 // may be acknowledged. All other exceptions keep the usual Windows policy.
 cases:=[]struct{name string;change func(*debugEvent)}{
  {"noncontinuable",func(e *debugEvent){binary.LittleEndian.PutUint32(e.Data[4:8],1)}},
  {"wrong count",func(e *debugEvent){binary.LittleEndian.PutUint32(e.Data[24:28],3)}},
  {"wrong type",func(e *debugEvent){binary.LittleEndian.PutUint64(e.Data[32:40],0x2000)}},
  {"null name",func(e *debugEvent){binary.LittleEndian.PutUint64(e.Data[40:48],0)}},
  {"invalid thread",func(e *debugEvent){binary.LittleEndian.PutUint64(e.Data[48:56],0x100000000)}},
  {"reserved flags",func(e *debugEvent){binary.LittleEndian.PutUint64(e.Data[56:64],1)}},
  {"last chance",func(e *debugEvent){binary.LittleEndian.PutUint32(e.Data[152:156],0)}},
  {"access violation",func(e *debugEvent){binary.LittleEndian.PutUint32(e.Data[:4],0xc0000005)}},
  {"illegal instruction",func(e *debugEvent){binary.LittleEndian.PutUint32(e.Data[:4],0xc000001d)}},
  {"last chance access violation",func(e *debugEvent){binary.LittleEndian.PutUint32(e.Data[:4],0xc0000005);binary.LittleEndian.PutUint32(e.Data[152:156],0)}},
 }
 for _,tc:=range cases{
  t.Run(tc.name,func(t *testing.T){
   e:=good;tc.change(&e)
   if got:=d.step(e);got!=unhandledEvent{t.Fatalf("unexpectedly consumed exception: %x",got)}
  })
 }
 if d.status.ThreadNames!=1||d.status.UnhandledEvents!=len(cases)||d.status.LastChance!="0xC0000005"{
  t.Fatalf("incorrect diagnostic: %+v",d.status)
 }
}

// Exercise the actual kernel event layout, not merely a synthetic struct.
// The neutral 32-bit fixture starts normally, then emits the exact MSVC
// notification while our 64-bit debugger is attached. Reaching the marker
// and exiting zero are required; passing the exception would fail the test.
func TestMAGESActualWOW64ThreadNameNotification(t *testing.T){
 dir:=t.TempDir()
 fixture:=filepath.Join(dir,"threadnotify.exe")
 build:=exec.Command("go","build","-o",fixture,"./testdata/threadnotify")
 build.Env=append(os.Environ(),"GOOS=windows","GOARCH=386","CGO_ENABLED=0")
 if output,err:=build.CombinedOutput();err!=nil{t.Fatalf("build x86 fixture: %v\n%s",err,output)}
 ready,trigger,marker:=filepath.Join(dir,"ready"),filepath.Join(dir,"trigger"),filepath.Join(dir,"continued")
 cmd:=exec.Command(fixture,ready,trigger,marker)
 if err:=cmd.Start();err!=nil{t.Fatal(err)}
 defer func(){_ =cmd.Process.Kill();_ =cmd.Wait()}()
 deadline:=time.Now().Add(15*time.Second)
 for{
  if _,err:=os.Stat(ready);err==nil{break}
  if time.Now().After(deadline){t.Fatal("fixture did not start normally")}
  time.Sleep(25*time.Millisecond)
 }
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 pid:=uintptr(cmd.Process.Pid)
 if ok,_,err:=kernel32.NewProc("DebugActiveProcess").Call(pid);ok==0{t.Fatalf("attach fixture: %v",err)}
 attached:=true
 defer func(){if attached{kernel32.NewProc("DebugActiveProcessStop").Call(pid)}}()
 if ok,_,err:=kernel32.NewProc("DebugSetProcessKillOnExit").Call(0);ok==0{t.Fatalf("fixture debug lifetime: %v",err)}
 if err:=os.WriteFile(trigger,[]byte("emit"),0600);err!=nil{t.Fatal(err)}
 d:=debugger{folder:dir}
 wait:=kernel32.NewProc("WaitForDebugEvent");cont:=kernel32.NewProc("ContinueDebugEvent")
 deadline=time.Now().Add(20*time.Second)
 for{
  if time.Now().After(deadline){t.Fatal("timed out waiting for fixture exit")}
  var e debugEvent
  ok,_,err:=wait.Call(uintptr(unsafe.Pointer(&e)),100)
  if ok==0{
   if err==syscall.Errno(121)||err==syscall.Errno(258){continue}
   t.Fatalf("fixture debug event: %v",err)
  }
  decision:=uintptr(continueEvent)
  if e.Code==1{
   decision=d.step(e)
   if binary.LittleEndian.Uint32(e.Data[:4])==msVCThreadName&&decision!=continueEvent{
    t.Errorf("WOW64 notification not accepted: flags=%x params=%d firstChance=%t type=%x",binary.LittleEndian.Uint32(e.Data[4:8]),binary.LittleEndian.Uint32(e.Data[24:28]),firstChance(e),binary.LittleEndian.Uint64(e.Data[32:40]))
   }
  }
  if e.Code==3||e.Code==6{
   f:=uintptr(binary.LittleEndian.Uint64(e.Data[:8]));if f!=^uintptr(0){closeHandle(f)}
  }
  if ok,_,err:=cont.Call(uintptr(e.PID),uintptr(e.TID),decision);ok==0{t.Fatalf("fixture continue: %v",err)}
  if e.Code==5{
   attached=false
   if code:=binary.LittleEndian.Uint32(e.Data[:4]);code!=0{t.Fatalf("fixture exited abnormally: 0x%08X",code)}
   break
  }
 }
 if d.status.ThreadNames!=1{t.Fatalf("expected a real notification, got %d",d.status.ThreadNames)}
 if data,err:=os.ReadFile(marker);err!=nil||string(data)!="continued"{t.Fatalf("fixture did not continue after notification: %v",err)}
}
