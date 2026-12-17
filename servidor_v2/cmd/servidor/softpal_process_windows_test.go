//go:build windows

package main

import (
    "crypto/sha256"
    "encoding/hex"
    "path/filepath"
    "runtime"
    "strings"
    "syscall"
    "testing"
    "unsafe"
)

func TestSoftpalCacheMutexProtectsGameFolderDuringPublication(t *testing.T){
    runtime.LockOSThread()
    defer runtime.UnlockOSThread()
    root:=t.TempDir()
    absolute,e:=filepath.Abs(root)
    if e!=nil{t.Fatal(e)}
    canonical,e:=filepath.EvalSymlinks(absolute)
    if e!=nil{t.Fatal(e)}
    sum:=sha256.Sum256([]byte(strings.ToLower(canonical)))
    name:="Local\\IA_SOFTPAL_CACHE_"+hex.EncodeToString(sum[:])[:24]
    kernel:=syscall.NewLazyDLL("kernel32.dll")
    handle,_,callErr:=kernel.NewProc("CreateMutexW").Call(0,1,
        uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(name))))
    if handle==0{t.Fatalf("create cache mutex: %v",callErr)}
    defer kernel.NewProc("CloseHandle").Call(handle)
    probe:=func()bool{
        result:=make(chan bool,1)
        go func(){
            runtime.LockOSThread()
            defer runtime.UnlockOSThread()
            result<-softpalCacheActive(root)
        }()
        return <-result
    }
    // Probe from another OS thread; Windows mutex ownership is thread-based.
    if !probe(){
        t.Fatal("Restore safety check did not see the active cache publisher")
    }
    kernel.NewProc("ReleaseMutex").Call(handle)
    if probe(){
        t.Fatal("completed cache publisher still blocks game folder")
    }
}

func TestSoftpalRestoreGuardRejectsAnotherOwner(t *testing.T){
    root:=t.TempDir()
    release,e:=softpalAcquireRestoreGuard(root)
    if e!=nil{t.Fatal(e)}
    probe:=func()bool{
        result:=make(chan bool,1)
        go func(){
            second,err:=softpalAcquireRestoreGuard(root)
            if err==nil{second()}
            result<-err!=nil
        }()
        return <-result
    }
    if !probe(){release();t.Fatal("concurrent restore entered game mutex")}
    release()
    if probe(){t.Fatal("completed restore still owns game mutex")}
}
