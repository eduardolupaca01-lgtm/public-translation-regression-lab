//go:build windows

package main

import (
	"os/exec"
	"syscall"
	"unsafe"
)

func flashHideProcess(c *exec.Cmd) {
	c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
}
func flashShowError(s string) {
	t, _ := syscall.UTF16PtrFromString("IA Traductora Flash")
	v, _ := syscall.UTF16PtrFromString(s + "\nConsulta Estado IA Traductora en Servidor.")
	syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(v)), uintptr(unsafe.Pointer(t)), 0x10)
}
