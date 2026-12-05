//go:build windows

package srpgra

import (
    "strings"
    "syscall"
    "unsafe"
)
// Fail conservatively for a matching process name; never terminate any game.
// This also covers old RA02 clones and an independently opened original.
func ensureClosed(name string)error{
    h,e:=syscall.CreateToolhelp32Snapshot(0x2,0);if e!=nil{return Err("PROCESS_CHECK")}
    defer syscall.CloseHandle(h)
    var p syscall.ProcessEntry32;p.Size=uint32(unsafe.Sizeof(p))
    if e=syscall.Process32First(h,&p);e!=nil{return Err("PROCESS_CHECK")}
    for{
        if strings.EqualFold(syscall.UTF16ToString(p.ExeFile[:]),name){return Err("CLOSE_GAME_FIRST")}
        e=syscall.Process32Next(h,&p)
        if e==syscall.Errno(18){return nil}
        if e!=nil{return Err("PROCESS_CHECK")}
    }
}
