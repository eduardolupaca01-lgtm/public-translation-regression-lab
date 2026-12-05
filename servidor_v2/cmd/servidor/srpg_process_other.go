//go:build !windows

package main
import "os/exec"
func srpgHideProcess(c *exec.Cmd){}
