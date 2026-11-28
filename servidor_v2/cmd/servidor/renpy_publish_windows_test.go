//go:build windows

package main

import (
 "os"
 "path/filepath"
 "syscall"
 "testing"
)

// Exercise an actual Windows directory handle which does not share delete
// access: MoveFile cannot rename it, but its readable files can be copied.
// Do not merely substitute a successful mock for the reported failure.
func TestRenpyNativeWindowsDeniedRenameFallback(t *testing.T){
 exe:=renpyFixture(t);d,e:=detectRenpy(exe);if e!=nil{t.Fatal(e)}
 p:=renpyFakePackage(t);want,e:=renpyPayload(p);if e!=nil{t.Fatal(e)}
 stage,m,e:=renpyPreparePublication(d,p,want,nil);if e!=nil{t.Fatal(e)}
 ptr,e:=syscall.UTF16PtrFromString(stage);if e!=nil{t.Fatal(e)}
 handle,e:=syscall.CreateFile(ptr,syscall.GENERIC_READ,syscall.FILE_SHARE_READ|syscall.FILE_SHARE_WRITE,nil,syscall.OPEN_EXISTING,0x02000000,0)
 if e!=nil{t.Fatal(e)}
 defer syscall.CloseHandle(handle)
 side:=filepath.Join(d.Root,renpySide);observed:=false
 move:=func(src,dst string)error{
  err:=os.Rename(src,dst)
  if err!=nil&&renpyPublicationBlocked(err){observed=true}
  return err
 }
 if e=renpyPublishVerifiedStage(stage,side,m,move);e!=nil{t.Fatal(e)}
 if !observed{t.Fatal("native Windows sharing denial was not exercised")}
 if e=renpyVerifySide(side,m,want);e!=nil{t.Fatal(e)}
 t.Log("RENPY_REAL_WINDOWS_RENAME_DENIAL_COPY_PASS")
}
