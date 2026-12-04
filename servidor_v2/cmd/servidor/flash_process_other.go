//go:build !windows

package main

import (
	"fmt"
	"os/exec"
)

func flashHideProcess(c *exec.Cmd) {}
func flashShowError(s string)      { fmt.Println(s) }
