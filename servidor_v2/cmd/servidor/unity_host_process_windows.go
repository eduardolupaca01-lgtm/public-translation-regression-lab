//go:build windows

package main

import (
	"os/exec"
	"syscall"
)

// The Unity worker uses stdout for its JSON protocol. Hide its console window
// while preserving the redirected standard handles used by the Server UI.
func unityPrepareProcess(command *exec.Cmd) {
	command.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
}

// Fail closed when the Unity game process cannot be queried. A dead worker
// must never make the UI assume that the game itself has exited.
func unityGameProcessExited(pid int) bool {
	if pid <= 0 { return false }
	openProcess := iaKernel32.NewProc("OpenProcess")
	waitForSingleObject := iaKernel32.NewProc("WaitForSingleObject")
	closeHandle := iaKernel32.NewProc("CloseHandle")
	handle, _, _ := openProcess.Call(0x00100000, 0, uintptr(uint32(pid))) // SYNCHRONIZE
	if handle == 0 { return false }
	defer closeHandle.Call(handle)
	result, _, _ := waitForSingleObject.Call(handle, 0)
	return result == 0 // WAIT_OBJECT_0
}
