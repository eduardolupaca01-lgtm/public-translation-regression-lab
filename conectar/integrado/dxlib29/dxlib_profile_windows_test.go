//go:build windows

package main

import (
 "crypto/sha256"
 "fmt"
 "os"
 "path/filepath"
 "testing"
)
func TestDxLibNestedProfile(t *testing.T){
 src:=os.Getenv("DXLIB_TEST_X86")
 if src==""{t.Fatal("DXLIB_TEST_X86 missing")}
 ex,e:=os.ReadFile(src);if e!=nil{t.Fatal(e)}
 dir:=t.TempDir();game:=filepath.Join(dir,"Juuyoku-No-Jousai.exe")
 if e=os.WriteFile(game,ex,0600);e!=nil{t.Fatal(e)}
 data:=[]byte("Neutral DXA location fixture, not the game archive")
 if e=os.WriteFile(filepath.Join(dir,"data.dxa"),data,0600);e!=nil{t.Fatal(e)}
 exePin,dataPin:=fmt.Sprintf("%x",sha256.Sum256(ex)),fmt.Sprintf("%x",sha256.Sum256(data))
 probe:=func()(dxlibInfo,error){return dxlibProbeExpected(game,exePin,dataPin,int64(len(ex)),int64(len(data)))}
 if _,e=probe();e==nil||e.Error()!="IA_DXLIB_CARPETA_DATA_FALTA_O_INVALIDA"{t.Fatalf("root archive did not fail correctly: %v",e)}
 if e=os.Mkdir(filepath.Join(dir,"data"),0700);e!=nil{t.Fatal(e)}
 if _,e=probe();e==nil||e.Error()!="IA_DXLIB_DATA_DXA_FALTA_O_INVALIDO"{t.Fatalf("missing nested archive: %v",e)}
 p:=filepath.Join(dir,"data","data.dxa")
 if e=os.WriteFile(p,data,0600);e!=nil{t.Fatal(e)}
 if got,e:=probe();e!=nil||got.Format!="DXA-V4-X86"||got.Bytes!=int64(len(data)){t.Fatalf("nested profile rejected: %v %v",got,e)}
 data[0]^=1
 if e=os.WriteFile(p,data,0600);e!=nil{t.Fatal(e)}
 if _,e=probe();e==nil||e.Error()!="IA_DXLIB_DATA_HASH_NO_VERIFICADO"{t.Fatalf("modified content accepted: %v",e)}
 t.Log("DXLIB29_INSTALLER_NESTED_PROFILE_AND_HASH_CHECK_OK")
}
