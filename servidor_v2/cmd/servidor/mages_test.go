package main
import("encoding/binary";"os";"testing")
func TestMAGESMPKHeader(t *testing.T){
 b:=make([]byte,320);copy(b,"MPK\x00");binary.LittleEndian.PutUint32(b[4:],0x20000);binary.LittleEndian.PutUint32(b[8:],1)
 if n,ok:=magesMPKCount(b);!ok||n!=1{t.Fatal("valid MPK rejected")}
 binary.LittleEndian.PutUint32(b[8:],2);if _,ok:=magesMPKCount(b);ok{t.Fatal("truncated directory accepted")}
}
func TestMAGESPackagedAssets(t *testing.T){
 f:=os.Getenv("IA_MAGES_PACKAGE");if f==""{t.Skip("requires packaged Servidor")}
 pkg,e:=readPackage(f);if e!=nil{t.Fatal(e)};defer pkg.Close()
 raw,e:=bgiReadPackageAsset(pkg,magesAsset,32<<20);if e!=nil||!softpalX64PE(raw){t.Fatalf("MAGES launcher missing: %v",e)}
 for _,name:=range bgiModelAssets{if pkg.files[name]==nil{t.Fatalf("missing OPUS asset %s",name)}}
}
