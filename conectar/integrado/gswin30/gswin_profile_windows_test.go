//go:build windows

package main

import (
 "crypto/sha256"
 "fmt"
 "os"
 "path/filepath"
 "testing"
)
func TestGsWinRootProfile(t *testing.T){
 src:=os.Getenv("GSWIN_TEST_X86")
 if src==""{t.Fatal("GSWIN_TEST_X86 missing")}
 ex,e:=os.ReadFile(src);if e!=nil{t.Fatal(e)}
 dir:=t.TempDir();game:=filepath.Join(dir,"Neutral.exe")
 if e=os.WriteFile(game,ex,0600);e!=nil{t.Fatal(e)}
 data:=[]byte("Neutral SCW5 location fixture, not the game archive")
 if e=os.WriteFile(filepath.Join(dir,"data.dxa"),data,0600);e!=nil{t.Fatal(e)}
 exePin,dataPin:=fmt.Sprintf("%x",sha256.Sum256(ex)),fmt.Sprintf("%x",sha256.Sum256(data))
 probe:=func()(gswinInfo,error){return gswinProbeExpected(game,exePin,dataPin,int64(len(ex)),int64(len(data)))}
 if _,e=probe();e==nil||e.Error()!="IA_GSWIN_SYSTEM_DAT_FALTA_O_INVALIDO"{t.Fatalf("wrong archive accepted: %v",e)}
 p:=filepath.Join(dir,"System.dat")
 if e=os.WriteFile(p,data,0600);e!=nil{t.Fatal(e)}
 if got,e:=probe();e!=nil||got.Format!="SCW5-X86"||got.Bytes!=int64(len(data)){t.Fatalf("nested profile rejected: %v %v",got,e)}
 data[0]^=1
 if e=os.WriteFile(p,data,0600);e!=nil{t.Fatal(e)}
 if _,e=probe();e==nil||e.Error()!="IA_GSWIN_DATA_HASH_NO_VERIFICADO"{t.Fatalf("modified content accepted: %v",e)}
 t.Log("GSWIN30_INSTALLER_ROOT_PROFILE_AND_HASH_CHECK_OK")
}
