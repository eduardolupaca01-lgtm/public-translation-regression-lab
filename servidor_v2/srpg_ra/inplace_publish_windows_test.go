//go:build windows

package srpgra

import (
    "os"
    "syscall"
    "testing"
)

// A genuine Windows handle without FILE_SHARE_DELETE blocks the native
// directory move, while individually readable files remain publishable.
func TestSRPGNativeWindowsDeniedRenameFallback(t *testing.T){
    game,stage,r,asset,original:=publicationFixture(t)
    ptr,e:=syscall.UTF16PtrFromString(stage);if e!=nil{t.Fatal(e)}
    handle,e:=syscall.CreateFile(ptr,syscall.GENERIC_READ,syscall.FILE_SHARE_READ|syscall.FILE_SHARE_WRITE,nil,syscall.OPEN_EXISTING,0x02000000,0)
    if e!=nil{t.Fatal(e)}
    defer syscall.CloseHandle(handle)
    denied:=false
    move:=func(src,dst string)error{
        e:=os.Rename(src,dst)
        if publicationBlocked(e){denied=true}
        return e
    }
    if e=publishInPlaceInstallation(stage,game,r,asset,move);e!=nil{t.Fatal(e)}
    if !denied{t.Fatal("native Windows rename denial was not exercised")}
    checkPublished(t,game,original)
    t.Log("SRPG_REAL_WINDOWS_RENAME_DENIAL_COPY_PASS")
}
