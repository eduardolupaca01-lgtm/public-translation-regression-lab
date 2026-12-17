package main

import(
 "encoding/binary"
 "os"
 "path/filepath"
 "testing"
)
func TestCatSystem2KIFHeader(t *testing.T){
 file:=filepath.Join(t.TempDir(),"scene.int")
 blob:=make([]byte,80);copy(blob,"KIF\x00");binary.LittleEndian.PutUint32(blob[4:8],1)
 if e:=os.WriteFile(file,blob,0600);e!=nil{t.Fatal(e)}
 if n,e:=catKIFHeader(file);e!=nil||n!=1{t.Fatalf("valid header %d %v",n,e)}
 binary.LittleEndian.PutUint32(blob[4:8],100)
 if e:=os.WriteFile(file,blob,0600);e!=nil{t.Fatal(e)}
 if _,e:=catKIFHeader(file);e==nil{t.Fatal("accepted out-of-file table")}
}
func TestCatSystem2PackagedAssets(t *testing.T){
 f:=os.Getenv("IA_CATSYSTEM2_PACKAGE");if f==""{t.Skip("requires packaged Servidor")}
 pkg,e:=readPackage(f);if e!=nil{t.Fatal(e)};defer pkg.Close()
 raw,e:=bgiReadPackageAsset(pkg,catAsset,32<<20);if e!=nil||!softpalX64PE(raw){t.Fatalf("CatSystem2 launcher absent or invalid: %v",e)}
 for _,name:=range bgiModelAssets{if pkg.files[name]==nil{t.Fatalf("missing OPUS asset %s",name)}}
}
