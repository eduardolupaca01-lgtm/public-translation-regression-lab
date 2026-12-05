//go:build windows

package srpgra

import ("os";"os/exec";"path/filepath";"syscall";"testing";"unsafe")
func TestSRPGWindowsNativePathAliases(t *testing.T){
    root:=filepath.Join(t.TempDir(),"Long SRPG fixture directory")
    if e:=os.Mkdir(root,0700);e!=nil{t.Fatal(e)}
    file:=filepath.Join(root,"Long synthetic executable.exe")
    b:=make([]byte,256);copy(b,[]byte("MZ"));b[60]=128;copy(b[128:],[]byte("PE\x00\x00"))
    if e:=os.WriteFile(file,b,0600);e!=nil{t.Fatal(e)}
    if e:=checkPE(file);e!=nil{t.Fatalf("long path: %v",e)}
    input,e:=syscall.UTF16PtrFromString(file);if e!=nil{t.Fatal(e)}
    buf:=make([]uint16,32768)
    n,_,_:=syscall.NewLazyDLL("kernel32.dll").NewProc("GetShortPathNameW").Call(uintptr(unsafe.Pointer(input)),uintptr(unsafe.Pointer(&buf[0])),uintptr(len(buf)))
    if n==0||n>=uintptr(len(buf)){t.Log("8.3 aliases unavailable; long path checked");return}
    if e:=checkPE(syscall.UTF16ToString(buf[:n]));e!=nil{t.Fatalf("native alias rejected: %v",e)}
}
func TestSRPGWindowsRejectsJunction(t *testing.T){
    root:=t.TempDir();real:=filepath.Join(root,"real");link:=filepath.Join(root,"junction")
    if e:=os.Mkdir(real,0700);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(filepath.Join(real,"file"),[]byte("fixture"),0600);e!=nil{t.Fatal(e)}
    out,e:=exec.Command("cmd.exe","/d","/c","mklink","/J",link,real).CombinedOutput()
    if e!=nil{t.Fatalf("cannot create test junction: %v (%s)",e,out)}
    defer os.Remove(link)
    if e:=ordinary(link,true);e==nil||e.Error()!="SRPG_LINK_REFUSED"{t.Fatalf("junction not rejected: %v",e)}
    if e:=ordinary(filepath.Join(link,"file"),false);e==nil||e.Error()!="SRPG_LINK_REFUSED"{t.Fatalf("junction ancestor not rejected: %v",e)}
}
