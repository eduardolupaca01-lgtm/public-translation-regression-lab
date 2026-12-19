package main

import("encoding/binary";"os";"path/filepath";"testing")
func TestNEXASPACHeader(t *testing.T){
 raw:=make([]byte,18);copy(raw,[]byte("PAC\x00"));binary.LittleEndian.PutUint32(raw[4:],27);binary.LittleEndian.PutUint32(raw[8:],3);binary.LittleEndian.PutUint32(raw[14:],2)
 if !nexasPACHeader(raw,27)||nexasPACHeader(raw,19){t.Fatal("PAC header")}
 binary.LittleEndian.PutUint32(raw[14:],8);if nexasPACHeader(raw,27){t.Fatal("invalid index accepted")}
}
func TestNEXASRejectUnknown(t *testing.T){
 p:=filepath.Join(t.TempDir(),"game.exe");if e:=os.WriteFile(p,[]byte("MZ"),0600);e!=nil{t.Fatal(e)}
 if _,e:=nexasDetect(p);e==nil{t.Fatal("unknown profile accepted")}
}
func TestNEXASPackagedAssets(t *testing.T){
 path:=os.Getenv("IA_NEXAS_PACKAGE");if path==""{t.Skip("package not provided")}
 pkg,e:=readPackage(path);if e!=nil{t.Fatal(e)};defer pkg.Close()
 raw,e:=bgiReadPackageAsset(pkg,nexasAsset,32<<20);if e!=nil||!softpalX64PE(raw){t.Fatal("bad launcher",e)}
 for _,name:=range bgiModelAssets{if _,e=bgiReadPackageAsset(pkg,name,512<<20);e!=nil{t.Fatal(name,e)}}
}
