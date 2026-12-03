//go:build windows

package unityra

import (
 "errors"
 "os"
 "path/filepath"
 "strings"
 "syscall"
 "unsafe"
)
var raKernel=syscall.NewLazyDLL("kernel32.dll")

type raProcessEntry struct{
 Size, Usage, ProcessID uint32
 Heap uintptr
 Module, Threads, Parent uint32
 Priority int32
 Flags uint32
 Exe [260]uint16
}

// Conservative check: any process with the selected executable basename
// blocks writing, even in a different directory. No process is terminated.
func gameClosed(exe string)error{
 snap,_,_:=raKernel.NewProc("CreateToolhelp32Snapshot").Call(2,0)
 if snap==^uintptr(0)||snap==0{return errors.New("PROCESS_QUERY_FAILED")}
 defer syscall.CloseHandle(syscall.Handle(snap))
 var entry raProcessEntry
 entry.Size=uint32(unsafe.Sizeof(entry))
 first:=raKernel.NewProc("Process32FirstW");next:=raKernel.NewProc("Process32NextW")
 ok,_,_:=first.Call(snap,uintptr(unsafe.Pointer(&entry)));if ok==0{return errors.New("PROCESS_QUERY_FAILED")}
 for{
  if strings.EqualFold(syscall.UTF16ToString(entry.Exe[:]),filepath.Base(exe)){return errors.New("GAME_PROCESS_RUNNING")}
  ok,_,err:=next.Call(snap,uintptr(unsafe.Pointer(&entry)));if ok==0{if err!=syscall.Errno(18){return errors.New("PROCESS_QUERY_FAILED")};break}
 }
 return nil
}

func lockDeployment(stage string)(func(),error){
 if !isDirectory(stage){return nil,errors.New("STAGE_UNSAFE")}
 p:=filepath.Join(stage,"operation.lock")
 if _,e:=os.Lstat(p);e==nil&&!isRegular(p){return nil,errors.New("LOCK_UNSAFE")}else if e!=nil&&!os.IsNotExist(e){return nil,errors.New("LOCK_UNSAFE")}
 f,e:=os.OpenFile(p,os.O_CREATE|os.O_RDWR,0600);if e!=nil{return nil,e}
 var ol syscall.Overlapped
 ok,_,_:=raKernel.NewProc("LockFileEx").Call(f.Fd(),3,0,1,0,uintptr(unsafe.Pointer(&ol)))
 if ok==0{f.Close();return nil,errors.New("OPERATION_BUSY")}
 return func(){raKernel.NewProc("UnlockFileEx").Call(f.Fd(),0,1,0,uintptr(unsafe.Pointer(&ol)));f.Close()},nil
}

func reparseInfo(st os.FileInfo)bool{
 if data,ok:=st.Sys().(*syscall.Win32FileAttributeData);ok{return data.FileAttributes&0x400!=0}
 return true // fail closed if Windows metadata is unavailable
}
