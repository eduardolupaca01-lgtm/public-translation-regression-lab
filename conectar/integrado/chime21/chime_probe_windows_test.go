//go:build windows

package main
import("testing";"unsafe";"path/filepath")
func TestChimeWindowsDialogABI(t *testing.T){
 if unsafe.Sizeof(uintptr(0))!=8{t.Skip("x64 only")}
 if unsafe.Sizeof(probeDialog{})!=152{t.Fatalf("OPENFILENAMEW %d",unsafe.Sizeof(probeDialog{}))}
 if unsafe.Sizeof(probeProcessEntry{})!=568{t.Fatalf("PROCESSENTRY32W %d",unsafe.Sizeof(probeProcessEntry{}))}
}
func TestChimeWindowsProcessCheck(t *testing.T){
 if e:=probeGameClosed();e!=nil{t.Fatal(e)}
}

func TestChimeDocumentsPathNative(t *testing.T){p:=chimeDocumentsPath();if p==""||!filepath.IsAbs(p){t.Fatal("Windows Documents resolution unavailable")}}
