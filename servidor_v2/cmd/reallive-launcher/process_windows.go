//go:build windows && amd64

package main

import (
 "fmt"
 "os"
 "strings"
 "syscall"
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

