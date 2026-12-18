package main
import("encoding/binary";"os";"path/filepath";"testing")
func TestQLIEFooter(t *testing.T){
 p:=filepath.Join(t.TempDir(),"data0.pack");b:=make([]byte,100)
 copy(b[72:],"FilePackVer3.0");binary.LittleEndian.PutUint32(b[88:],3);binary.LittleEndian.PutUint64(b[92:],10)
 if e:=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
 if v,n,e:=qlieFooter(p);e!=nil||v!="FilePackVer3.0"||n!=3{t.Fatalf("footer %s %d %v",v,n,e)}
 binary.LittleEndian.PutUint64(b[92:],10000);os.WriteFile(p,b,0600)
 if _,_,e:=qlieFooter(p);e==nil{t.Fatal("out of file index accepted")}
}
func TestQLIEPackagedAssets(t *testing.T){
 f:=os.Getenv("IA_QLIE_PACKAGE");if f==""{t.Skip("requires packaged Servidor")}
 pkg,e:=readPackage(f);if e!=nil{t.Fatal(e)};defer pkg.Close()
 raw,e:=bgiReadPackageAsset(pkg,qlieAsset,32<<20);if e!=nil||!softpalX64PE(raw){t.Fatalf("QLIE launcher missing: %v",e)}
 for _,name:=range bgiModelAssets{if pkg.files[name]==nil{t.Fatalf("missing OPUS asset %s",name)}}
}
