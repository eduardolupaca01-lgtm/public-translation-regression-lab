//go:build windows

package main

import (
	"syscall"
	"unsafe"
)

func bgiPIDAlive(pid int) bool {
	if pid <= 0 {
		return false
	}
	kernel := syscall.NewLazyDLL("kernel32.dll")
	open := kernel.NewProc("OpenProcess")
	getExit := kernel.NewProc("GetExitCodeProcess")
	closeHandle := kernel.NewProc("CloseHandle")
	handle, _, _ := open.Call(0x1000, 0, uintptr(uint32(pid)))
	if handle == 0 {
		return false
	}
	defer closeHandle.Call(handle)
	var code uint32
	result, _, _ := getExit.Call(handle, uintptr(unsafe.Pointer(&code)))
	return result != 0 && code == 259
}
