//go:build !windows

package main

import "os/exec"

func siglusConfigureCommand(command *exec.Cmd) {}

// Non-Windows builds keep the core package testable; the graphical installer
// is Windows-only and is the only caller that publishes the native adapter.
func siglusEnsureGameClosed(string) error { return nil }
