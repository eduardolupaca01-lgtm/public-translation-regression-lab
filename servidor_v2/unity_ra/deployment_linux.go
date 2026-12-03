//go:build linux

package unityra

import (
 "errors"
 "os"
 "path/filepath"
 "syscall"
)

// Linux supports the contract harness only; never install Windows DLLs
// through the production entry points on this platform.
func gameClosed(string)error{return errors.New("WINDOWS_REQUIRED")}
func lockDeployment(stage string)(func(),error){
 if !isDirectory(stage){return nil,errors.New("STAGE_UNSAFE")}
 p:=filepath.Join(stage,"operation.lock")
 if _,e:=os.Lstat(p);e==nil&&!isRegular(p){return nil,errors.New("LOCK_UNSAFE")}else if e!=nil&&!os.IsNotExist(e){return nil,errors.New("LOCK_UNSAFE")}
 f,e:=os.OpenFile(p,os.O_CREATE|os.O_RDWR,0600);if e!=nil{return nil,e}
 if e=syscall.Flock(int(f.Fd()),syscall.LOCK_EX|syscall.LOCK_NB);e!=nil{f.Close();return nil,errors.New("OPERATION_BUSY")}
 return func(){_ = syscall.Flock(int(f.Fd()),syscall.LOCK_UN);_ = f.Close()},nil
}

func reparseInfo(os.FileInfo)bool{return false}
