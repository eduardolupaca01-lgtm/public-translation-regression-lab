//go:build windows && amd64

package main

import (
 "encoding/binary"
 "fmt"
 "os"
 "strings"
 "syscall"
 "time"
 "unsafe"
)

// DEBUG_PROCESS includes children, unlike DEBUG_ONLY_THIS_PROCESS. This
// is necessary for the original launcher, which uses QProcess::startDetached.
const debugProcess uint32=1

type initialBreaks struct{native,wow bool}
func(b *initialBreaks) exception(code uint32)uintptr{
 switch code{
 case 0x80000003:if !b.native{b.native=true;return continueEvent}
 case 0x4000001f:if !b.wow{b.wow=true;return continueEvent}
 }
 return unhandledEvent
}
func processImage(e debugEvent)string{
 if e.Code!=3{return ""}
 h:=uintptr(binary.LittleEndian.Uint64(e.Data[8:16]))
 buf:=make([]uint16,32768);n:=uint32(len(buf))
 if h!=0{
  ok,_,_:=kernel32.NewProc("QueryFullProcessImageNameW").Call(h,0,uintptr(unsafe.Pointer(&buf[0])),uintptr(unsafe.Pointer(&n)))
  if ok!=0&&n>0&&n<uint32(len(buf)){return syscall.UTF16ToString(buf[:n])}
 }
 f:=uintptr(binary.LittleEndian.Uint64(e.Data[:8]))
 if f!=0&&f!=^uintptr(0){
  got,_,_:=kernel32.NewProc("GetFinalPathNameByHandleW").Call(f,uintptr(unsafe.Pointer(&buf[0])),uintptr(len(buf)),0)
  if got>0&&got<uintptr(len(buf)){return syscall.UTF16ToString(buf[:got])}
 }
 return ""
}
func regularSameFile(actual,expected string)bool{
 if actual==""||expected==""{return false}
 // QueryFullProcessImageName returns DOS paths; handle fallback may return
 // extended paths. SameFile also handles aliases, without accepting an
 // arbitrary process with the same executable name.
 if strings.HasPrefix(actual,`\\?\UNC\`){actual=`\\`+actual[8:]}else if strings.HasPrefix(actual,`\\?\`){actual=actual[4:]}
 a,e:=os.Lstat(actual);if e!=nil||!a.Mode().IsRegular(){return false}
 b,e:=os.Lstat(expected);return e==nil&&b.Mode().IsRegular()&&os.SameFile(a,b)
}
func verifiedGameEvent(e debugEvent,game,want string)bool{
 if e.Code!=3||want==""||!regularSameFile(processImage(e),game){return false}
 return digest(game)==want
}

// Hooks are deliberately confined to the process selected by the callback.
// Drain the entire debug tree, not merely the original process. The initial
// launcher can exit before its detached child sends its first debug event.
func superviseDebugTree(program string,args []string,root string,grace time.Duration,onStart func(uint32),onEvent func(debugEvent)uintptr,idle func())error{
 app:=syscall.StringToUTF16Ptr(program)
 command:=syscall.EscapeArg(program)
 for _,a:=range args{command+=" "+syscall.EscapeArg(a)}
 cmd,e:=syscall.UTF16FromString(command);if e!=nil{return fmt.Errorf("IA_MAGES_LAUNCHER_ARGUMENTOS")}
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))};var pi syscall.ProcessInformation
 if e=syscall.CreateProcess(app,&cmd[0],nil,nil,false,debugProcess,nil,syscall.StringToUTF16Ptr(root),&si,&pi);e!=nil{return fmt.Errorf("IA_MAGES_LAUNCHER_NO_ABRIO")}
 defer closeHandle(uintptr(pi.Process));defer closeHandle(uintptr(pi.Thread))
 // Do not terminate the original launcher/game merely because the
 // supervisor terminates. No integrity check or launcher rule is bypassed.
 kernel32.NewProc("DebugSetProcessKillOnExit").Call(0)
 active:=map[uint32]bool{pi.ProcessId:true}
 wait:=kernel32.NewProc("WaitForDebugEvent");cont:=kernel32.NewProc("ContinueDebugEvent")
 onStart(pi.ProcessId)
 var emptySince time.Time
 for{
  idle()
  var event debugEvent
  ok,_,err:=wait.Call(uintptr(unsafe.Pointer(&event)),50)
  if ok==0{
   if err==syscall.Errno(121)||err==syscall.Errno(258){
    if len(active)==0&&!emptySince.IsZero()&&time.Since(emptySince)>=grace{return nil}
    continue
   }
   // ERROR_INVALID_HANDLE / ERROR_NO_MORE_ITEMS after a completely
   // drained tree are also normal on versions of Windows that return these.
   if len(active)==0&&(err==syscall.Errno(6)||err==syscall.Errno(259)){return nil}
   return fmt.Errorf("IA_MAGES_DEBUG_EVENT")
  }
  if event.Code==3{active[event.PID]=true;emptySince=time.Time{}}
  code:=onEvent(event)
  // The image-file handles belong to the debugger; process and thread
  // handles in debug events are released by Windows on exit continuation.
  if event.Code==3||event.Code==6{
   f:=uintptr(binary.LittleEndian.Uint64(event.Data[:8]));if f!=^uintptr(0){closeHandle(f)}
  }
  if ok,_,_:=cont.Call(uintptr(event.PID),uintptr(event.TID),code);ok==0{return fmt.Errorf("IA_MAGES_CONTINUE")}
  if event.Code==5{
   delete(active,event.PID)
   if len(active)==0{emptySince=time.Now()}
  }
 }
}
