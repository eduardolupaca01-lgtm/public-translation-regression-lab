//go:build !windows

package main

import "os/exec"

func siglusConfigureCommand(command *exec.Cmd) {}
