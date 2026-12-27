//go:build windows

package main

import (
    "os"
    "strconv"
    "time"
    "runtime"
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
    acp,_,_ := k.NewProc("GetACP").Call()
    if err := os.WriteFile("ansi-acp.txt", []byte(strconv.Itoa(int(acp))), 0600); err != nil { os.Exit(5) }
    // CP932 character U+8868 ends in 0x5C. Under CP1252 that byte
    // becomes a literal backslash immediately before a closing quote.
    sample := []byte{0x22,0x95,0x5c,0x22}
    var text [8]uint16
    size,_,_ := k.NewProc("MultiByteToWideChar").Call(0,0,uintptr(unsafe.Pointer(&sample[0])),uintptr(len(sample)),uintptr(unsafe.Pointer(&text[0])),uintptr(len(text)))
    if size>0 && size<=8 {
        if err:=os.WriteFile("ansi-script.txt",[]byte(string(syscall.UTF16ToString(text[:size]))),0600);err!=nil {os.Exit(9)}
    }
    cmd,_,_ := k.NewProc("GetCommandLineA").Call()
    if cmd == 0 { os.Exit(6) }
    var args []byte
    for i:=uintptr(0); i<32768; i++ { v:=*(*byte)(unsafe.Pointer(cmd+i)); if v==0 {break}; args=append(args,v) }
    if err := os.WriteFile("ansi-args.txt", args, 0600); err != nil {os.Exit(7)}
    if err := os.WriteFile("ansi-started.txt", buf[:n], 0600); err != nil { os.Exit(4) }
    if err := os.WriteFile("ansi-pid.txt", []byte(strconv.Itoa(os.Getpid())), 0600); err != nil { os.Exit(8) }
    runtime.LockOSThread()
    u:=syscall.NewLazyDLL("user32.dll")
    cls,_:=syscall.UTF16PtrFromString("STATIC")
    title,_:=syscall.UTF16PtrFromString("Neutral Japanese locale window")
    hwnd,_,_:=u.NewProc("CreateWindowExW").Call(0,uintptr(unsafe.Pointer(cls)),uintptr(unsafe.Pointer(title)),0x10cf0000,100,120,480,270,0,0,0,0)
    if hwnd!=0 {
        u.NewProc("ShowWindow").Call(hwnd,5)
        _=os.WriteFile("ansi-hwnd.txt",[]byte(strconv.FormatUint(uint64(hwnd),10)),0600)
    }
    time.Sleep(3*time.Second)
    if hwnd!=0 {u.NewProc("DestroyWindow").Call(hwnd)}
    runtime.UnlockOSThread()
}
