//go:build !windows

package main

import "os/exec"

func unityPrepareProcess(command *exec.Cmd) {}
