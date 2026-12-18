package main
import("encoding/binary";"os";"testing")
func TestREALLIVESeen(t *testing.T){
 b:=make([]byte,80000+0x1d0);binary.LittleEndian.PutUint32(b,80000);binary.LittleEndian.PutUint32(b[4:],0x1d0);binary.LittleEndian.PutUint32(b[80000:],0x1d0);binary.LittleEndian.PutUint32(b[80004:],10002)
 if n,ok:=realliveSceneCount(b);!ok||n!=1{t.Fatal("valid Seen rejected")}
 copy(b[8:16],b[:8]);if _,ok:=realliveSceneCount(b);ok{t.Fatal("overlap accepted")}
}
func TestREALLIVEPackagedAssets(t *testing.T){
 f:=os.Getenv("IA_REALLIVE_PACKAGE");if f==""{t.Skip("requires packaged Servidor")}
 pkg,e:=readPackage(f);if e!=nil{t.Fatal(e)};defer pkg.Close()
 raw,e:=bgiReadPackageAsset(pkg,realliveAsset,32<<20);if e!=nil||!softpalX64PE(raw){t.Fatalf("REALLIVE launcher missing: %v",e)}
 for _,name:=range bgiModelAssets{if pkg.files[name]==nil{t.Fatalf("missing OPUS asset %s",name)}}
}
