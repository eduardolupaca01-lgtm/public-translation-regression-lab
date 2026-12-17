//go:build windows

package main

import (
    "crypto/sha256"
    "encoding/hex"
    "path/filepath"
    "strings"
    "syscall"
    "testing"
    "unsafe"
)

func TestSoftpalCacheMutexProtectsGameFolderDuringPublication(t *testing.T){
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
    if !softpalCacheActive(root){
        t.Fatal("Restore safety check did not see the active cache publisher")
    }
    kernel.NewProc("ReleaseMutex").Call(handle)
    if softpalCacheActive(root){
        t.Fatal("completed cache publisher still blocks game folder")
    }
}
