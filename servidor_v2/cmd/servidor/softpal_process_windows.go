//go:build windows
package main

import (
    "crypto/sha256"
    "errors"
    "runtime"
    "encoding/hex"
    "path/filepath"
    "strings"
    "syscall"
    "unsafe"
)

// The launcher holds this named mutex for the exact lifetime of the game.
// The OPUS worker takes it only after the game exits, before writing scripts.
func softpalGameActive(root string)bool{
    full,e:=filepath.Abs(root)
    if e!=nil{return true}
    canonical,e:=filepath.EvalSymlinks(full)
    if e!=nil{return true}
    h:=sha256.Sum256([]byte(strings.ToLower(canonical)))
    name:="Local\\IA_SOFTPAL_GAME_"+hex.EncodeToString(h[:])[:24]
    kernel:=syscall.NewLazyDLL("kernel32.dll")
    open:=kernel.NewProc("OpenMutexW")
    handle,_,callErr:=open.Call(0x00100001,0,
        uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(name))))
    if handle==0{
        if callErr==syscall.Errno(2){return false}
        return true // fail closed if the mutex state cannot be inspected
    }
    defer kernel.NewProc("CloseHandle").Call(handle)
    result,_,_:=kernel.NewProc("WaitForSingleObject").Call(handle,0)
    if result==258{return true}
    if result==0||result==0x80{
        kernel.NewProc("ReleaseMutex").Call(handle)
        return false
    }
    return true
}

func softpalCacheActive(root string)bool{
    full,e:=filepath.Abs(root)
    if e!=nil{return true}
    canonical,e:=filepath.EvalSymlinks(full)
    if e!=nil{return true}
    h:=sha256.Sum256([]byte(strings.ToLower(canonical)))
    name:="Local\\IA_SOFTPAL_CACHE_"+hex.EncodeToString(h[:])[:24]
    kernel:=syscall.NewLazyDLL("kernel32.dll")
    handle,_,callErr:=kernel.NewProc("OpenMutexW").Call(0x00100001,0,
        uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(name))))
    if handle==0{
        if callErr==syscall.Errno(2){return false}
        return true // fail closed if the mutex state cannot be inspected
    }
    defer kernel.NewProc("CloseHandle").Call(handle)
    result,_,_:=kernel.NewProc("WaitForSingleObject").Call(handle,0)
    if result==258{return true}
    if result==0||result==0x80{
        kernel.NewProc("ReleaseMutex").Call(handle)
        return false
    }
    return true
}

// Acquire the same thread-owned mutex as the launcher for the ENTIRE
// restoration, rather than testing it and leaving a time-of-check race.
func softpalAcquireRestoreGuard(root string)(func(),error){
    full,e:=filepath.Abs(root)
    if e!=nil{return nil,e}
    canonical,e:=filepath.EvalSymlinks(full)
    if e!=nil{return nil,e}
    h:=sha256.Sum256([]byte(strings.ToLower(canonical)))
    name:="Local\\IA_SOFTPAL_GAME_"+hex.EncodeToString(h[:])[:24]
    runtime.LockOSThread()
    kernel:=syscall.NewLazyDLL("kernel32.dll")
    handle,_,_:=kernel.NewProc("CreateMutexW").Call(0,0,
        uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(name))))
    if handle==0{
        runtime.UnlockOSThread()
        return nil,errors.New("IA_SOFTPAL_MUTEX_NO_DISPONIBLE")
    }
    result,_,_:=kernel.NewProc("WaitForSingleObject").Call(handle,0)
    if result!=0&&result!=0x80{
        kernel.NewProc("CloseHandle").Call(handle)
        runtime.UnlockOSThread()
        return nil,errors.New("IA_SOFTPAL_CIERRA_EL_JUEGO_Y_LA_TRADUCCION")
    }
    return func(){
        kernel.NewProc("ReleaseMutex").Call(handle)
        kernel.NewProc("CloseHandle").Call(handle)
        runtime.UnlockOSThread()
    },nil
}
