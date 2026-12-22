//go:build windows

package main

import (
    "os"
    "os/exec"
    "syscall"
)
func isReparse(st os.FileInfo) bool {
    d,ok:=st.Sys().(*syscall.Win32FileAttributeData)
    return ok && d.FileAttributes & 0x400 != 0
}
func quiet(c *exec.Cmd) { c.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000} }
