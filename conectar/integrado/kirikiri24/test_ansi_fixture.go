//go:build windows

package main

import (
    "os"
    "syscall"
    "unsafe"
)

// Uses the ANSI Windows APIs that older engines use rather than the
// Unicode API. Test writes only a neutral marker in its working directory.
func main() {
    k := syscall.NewLazyDLL("kernel32.dll")
    var buf [32768]byte
    n, _, _ := k.NewProc("GetModuleFileNameA").Call(0, uintptr(unsafe.Pointer(&buf[0])), uintptr(len(buf)))
    if n == 0 || n >= uintptr(len(buf)) { os.Exit(2) }
    h, _, _ := k.NewProc("CreateFileA").Call(uintptr(unsafe.Pointer(&buf[0])), 0x80000000, 7, 0, 3, 0, 0)
    if h == ^uintptr(0) { os.Exit(3) }
    k.NewProc("CloseHandle").Call(h)
    if err := os.WriteFile("ansi-started.txt", buf[:n], 0600); err != nil { os.Exit(4) }
}
