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
