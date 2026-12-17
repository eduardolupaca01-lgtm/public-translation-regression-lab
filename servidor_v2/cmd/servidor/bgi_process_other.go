//go:build !windows

package main

func bgiPIDAlive(pid int) bool { return false }
