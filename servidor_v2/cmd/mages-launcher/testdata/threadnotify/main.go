//go:build windows && 386

// Neutral WOW64 regression fixture. It is never included in the installer.
package main
import("os";"runtime";"syscall";"time";"unsafe")
func main(){
 if len(os.Args)!=4{os.Exit(2)}
 if err:=os.WriteFile(os.Args[1],[]byte("ready"),0600);err!=nil{os.Exit(3)}
 deadline:=time.Now().Add(30*time.Second)
 for {
  if _,err:=os.Stat(os.Args[2]);err==nil{break}
  if time.Now().After(deadline){os.Exit(4)}
  time.Sleep(25*time.Millisecond)
 }
 // This is an ordinary debugger notification; no SEH fallback is
 // installed by the fixture. The debugger should acknowledge it.
 name:=[]byte("MAGES neutral test thread\x00")
 args:=[4]uintptr{0x1000,uintptr(unsafe.Pointer(&name[0])),0xffffffff,0}
 syscall.NewLazyDLL("kernel32.dll").NewProc("RaiseException").Call(0x406d1388,0,4,uintptr(unsafe.Pointer(&args[0])))
 runtime.KeepAlive(name);runtime.KeepAlive(args)
 if err:=os.WriteFile(os.Args[3],[]byte("continued"),0600);err!=nil{os.Exit(5)}
}
