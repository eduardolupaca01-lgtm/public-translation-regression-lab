package unityra

import (
 "os"
 "path/filepath"
 "testing"
)

func TestRA08BuiltArchives(t *testing.T){
 dir:=os.Getenv("RA08_NATIVE_DIR")
 if dir==""{t.Skip("real adapters are built only in the native CI stage")}
 pins,e:=InstallProfiles();if e!=nil{t.Fatal(e)}
 if len(pins)!=2{t.Fatalf("want two experimental pins, got %d",len(pins))}
 for _,p:=range pins{
  if !IsExperimentalPin(p){t.Fatal("unexpected certification")}
  b,e:=os.ReadFile(filepath.Join(dir,"archives",p.ID+".zip"));if e!=nil{t.Fatal(e)}
  if _,e=VerifyAdapter(p,b);e!=nil{t.Fatal(e)}
  if _,e=CertifiedProfileByID(p.ID);e==nil{t.Fatal("trial became certified")}
 }
}
