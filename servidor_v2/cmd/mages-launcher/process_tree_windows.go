//go:build windows && amd64

package main

import (
 "fmt"
 "os"
 "path/filepath"
 "strings"
 "syscall"
 "time"
 "unsafe"
)

// Open the original launcher like Explorer does, with no debug or suspended
// creation flags. Observe only its verified, newly-created game process.
const queryProcess = 0x1000 | 0x100000
type observedProcess struct{pid,parent uint32; name string}
type gameProcess struct{pid uint32; handle uintptr}

func processList() ([]observedProcess,error) {
 snap,e:=syscall.CreateToolhelp32Snapshot(2,0)
 if e!=nil{return nil,e}
 defer syscall.CloseHandle(snap)
 var pe syscall.ProcessEntry32
 pe.Size=uint32(unsafe.Sizeof(pe))
 if e=syscall.Process32First(snap,&pe);e!=nil{return nil,e}
 var out []observedProcess
 for {
  out=append(out,observedProcess{pe.ProcessID,pe.ParentProcessID,syscall.UTF16ToString(pe.ExeFile[:])})
  if e=syscall.Process32Next(snap,&pe);e!=nil {
   if e==syscall.Errno(18){return out,nil}
   return nil,e
  }
 }
}
func processImage(h uintptr)string{
 buf:=make([]uint16,32768);n:=uint32(len(buf))
 ok,_,_:=kernel32.NewProc("QueryFullProcessImageNameW").Call(h,0,uintptr(unsafe.Pointer(&buf[0])),uintptr(unsafe.Pointer(&n)))
 if ok==0||n==0||n>=uint32(len(buf)){return ""}
 return syscall.UTF16ToString(buf[:n])
}
func regularSameFile(actual,expected string)bool{
 if actual==""||expected==""{return false}
 if strings.HasPrefix(actual,`\\?\UNC\`){actual=`\\`+actual[8:]}else if strings.HasPrefix(actual,`\\?\`){actual=actual[4:]}
 a,e:=os.Lstat(actual);if e!=nil||!a.Mode().IsRegular(){return false}
 b,e:=os.Lstat(expected);return e==nil&&b.Mode().IsRegular()&&os.SameFile(a,b)
}
func createdAt(h uintptr)uint64{
 var created,closed,kernel,user uint64
 ok,_,_:=kernel32.NewProc("GetProcessTimes").Call(h,uintptr(unsafe.Pointer(&created)),uintptr(unsafe.Pointer(&closed)),uintptr(unsafe.Pointer(&kernel)),uintptr(unsafe.Pointer(&user)))
 if ok==0{return 0};return created
}
func processRunning(h uintptr)bool{
 v,_,_:=kernel32.NewProc("WaitForSingleObject").Call(h,0);return v==258
}
func exitCode(h uintptr)string{
 var code uint32
 if ok,_,_:=kernel32.NewProc("GetExitCodeProcess").Call(h,uintptr(unsafe.Pointer(&code)));ok!=0{return fmt.Sprintf("0x%08X",code)};return ""
}
func openProcess(pid uint32,access uintptr)uintptr{
 h,_,_:=kernel32.NewProc("OpenProcess").Call(access,0,uintptr(pid));return h
}

// EnumWindows: the game's own visible, non-minimized client must be large
// enough to be the actual game (not an error/message box).
var windowSearchPID uint32
var windowSearchFound bool
var windowSearchCallback=syscall.NewCallback(func(w,l uintptr)uintptr{
 var pid uint32
 user32.NewProc("GetWindowThreadProcessId").Call(w,uintptr(unsafe.Pointer(&pid)))
 if pid!=windowSearchPID{return 1}
 visible,_,_:=user32.NewProc("IsWindowVisible").Call(w)
 minimized,_,_:=user32.NewProc("IsIconic").Call(w)
 var r rectangle
 ok,_,_:=user32.NewProc("GetClientRect").Call(w,uintptr(unsafe.Pointer(&r)))
 if visible!=0&&minimized==0&&ok!=0&&r.Right-r.Left>=480&&r.Bottom-r.Top>=270{windowSearchFound=true;return 0}
 return 1
})
func gameWindow(pid uint32)bool{
 windowSearchPID=pid;windowSearchFound=false
 user32.NewProc("EnumWindows").Call(windowSearchCallback,0)
 return windowSearchFound
}

type launchCallbacks struct{
 started func(uint32)
 detected func(gameProcess)
 ready func(gameProcess)
 gameExit func(string)
 launcherExit func(string)
 idle func()
}

// Only the original launcher's descendants qualify, even if the launcher
// exits first. The creation time and file identity keep already-open or
// unrelated same-name processes outside this session.
func observeOriginalLauncher(program string,args []string,root,game,want string,grace,stable time.Duration,visible func(uint32)bool,cb launchCallbacks)error{
 if want==""||digest(game)!=want{return fmt.Errorf("IA_MAGES_JUEGO_NO_VERIFICADO")}
 list,e:=processList();if e!=nil{return fmt.Errorf("IA_MAGES_LISTA_PROCESOS")}
 before:=map[uint32]bool{}
 for _,p:=range list{
  before[p.pid]=true
  if strings.EqualFold(p.name,filepath.Base(game))||strings.EqualFold(p.name,filepath.Base(program)){
   h:=openProcess(p.pid,queryProcess)
   if h!=0{
    img:=processImage(h);closeHandle(h)
    if regularSameFile(img,game)||regularSameFile(img,program){return fmt.Errorf("IA_MAGES_JUEGO_O_LAUNCHER_ABIERTO")}
   }
  }
 }
 command:=syscall.EscapeArg(program)
 for _,a:=range args{command+=" "+syscall.EscapeArg(a)}
 cmd,e:=syscall.UTF16FromString(command);if e!=nil{return fmt.Errorf("IA_MAGES_LAUNCHER_ARGUMENTOS")}
 si:=syscall.StartupInfo{Cb:uint32(unsafe.Sizeof(syscall.StartupInfo{}))};var pi syscall.ProcessInformation
 if e=syscall.CreateProcess(syscall.StringToUTF16Ptr(program),&cmd[0],nil,nil,false,0,nil,syscall.StringToUTF16Ptr(root),&si,&pi);e!=nil{return fmt.Errorf("IA_MAGES_LAUNCHER_NO_ABRIO")}
 defer closeHandle(uintptr(pi.Process));closeHandle(uintptr(pi.Thread))
 launchTime:=createdAt(uintptr(pi.Process))
 if launchTime==0{return fmt.Errorf("IA_MAGES_LAUNCHER_IDENTIDAD")}
 lineage:=map[uint32]bool{pi.ProcessId:true}
 cb.started(pi.ProcessId)
 var launcherClosed,visibleSince time.Time
 var selected gameProcess
 defer func(){closeHandle(selected.handle)}()
 ready:=false
 for {
  cb.idle()
  if launcherClosed.IsZero()&&!processRunning(uintptr(pi.Process)){
   launcherClosed=time.Now();cb.launcherExit(exitCode(uintptr(pi.Process)))
  }
  if selected.handle==0{
   processes,e:=processList()
   if e==nil{
    // Resolve a chain in any snapshot order. Children may be detached;
    // their recorded parent PID remains the process that created them.
    for changed:=true;changed;{
     changed=false
     for _,p:=range processes{
      if !lineage[p.pid]&&!before[p.pid]&&lineage[p.parent]{
       h:=openProcess(p.pid,queryProcess);if h==0{continue}
       born:=createdAt(h);closeHandle(h)
       if born>=launchTime{lineage[p.pid]=true;changed=true}
      }
     }
    }
    for _,p:=range processes{
     if p.pid==pi.ProcessId||!lineage[p.pid]||!strings.EqualFold(p.name,filepath.Base(game)){continue}
     h:=openProcess(p.pid,queryProcess);if h==0{continue}
     if !processRunning(h)||createdAt(h)<launchTime||!regularSameFile(processImage(h),game)||digest(game)!=want{closeHandle(h);continue}
     selected=gameProcess{p.pid,h};cb.detected(selected);break
    }
   }
   if selected.handle==0&&!launcherClosed.IsZero()&&time.Since(launcherClosed)>=grace{return nil}
  }
  if selected.handle!=0{
   if !processRunning(selected.handle){cb.gameExit(exitCode(selected.handle));return nil}
   if !ready{
    if visible(selected.pid){
     if visibleSince.IsZero(){visibleSince=time.Now()}
     if time.Since(visibleSince)>=stable{
      ready=true
      cb.ready(selected)
      // The callback may monitor the game to exit or decline attaching.
      // Either way, the original game is never terminated by this observer.
      if !processRunning(selected.handle){cb.gameExit(exitCode(selected.handle));return nil}
     }
    }else{visibleSince=time.Time{}}
   }
  }
  time.Sleep(100*time.Millisecond)
 }
}
