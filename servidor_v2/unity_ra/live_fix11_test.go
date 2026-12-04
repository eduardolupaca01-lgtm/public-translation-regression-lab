package unityra
import (
 "encoding/binary"
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func fix11PE(imports []string,exports bool)[]byte{
 b:=make([]byte,4096);copy(b,peFixture(true))
 section:=88+240
 binary.LittleEndian.PutUint32(b[section+8:],3584)
 binary.LittleEndian.PutUint32(b[section+12:],0x1000)
 binary.LittleEndian.PutUint32(b[section+16:],3584)
 binary.LittleEndian.PutUint32(b[section+20:],512)
 dir:=88+112
 if len(imports)>0 {
  binary.LittleEndian.PutUint32(b[dir+8:],0x1000)
  binary.LittleEndian.PutUint32(b[dir+12:],uint32(20*(len(imports)+1)))
  for i,name:=range imports{
   binary.LittleEndian.PutUint32(b[512+i*20+12:],uint32(0x1100+i*40))
   copy(b[768+i*40:],name)
  }
 }
 if exports{
  binary.LittleEndian.PutUint32(b[dir:],0x1200)
  binary.LittleEndian.PutUint32(b[dir+4:],40)
  binary.LittleEndian.PutUint32(b[1024+24:],3)
  binary.LittleEndian.PutUint32(b[1024+32:],0x1280)
  for i,name:=range []string{"GetFileVersionInfoW","GetFileVersionInfoSizeW","VerQueryValueW"}{
   binary.LittleEndian.PutUint32(b[1152+i*4:],uint32(0x1300+i*40));copy(b[1280+i*40:],name)
  }
 }
 return b
}
func TestFix11SingleProxyInstallAndRestore(t *testing.T){
 exe,data:=game(t,true,"2023.2.10f1",false)
 put(t,exe,fix11PE([]string{"version.dll"},false))
 files:=raFixtureFiles(false,true);files["winhttp.dll"]=fix11PE(nil,true)
 a:=raAdapter(t,exe,files)
 if chooseActivation(exe)!="version.dll"{t.Fatal("missed verified direct import")}
 bound,e:=bindActivation(exe,a);if e!=nil||activationName(bound)!="version.dll"{t.Fatalf("%v",e)}
 if activationName(a)!="winhttp.dll"{t.Fatal("modified trusted source package")}
 if e=installWithGuard(exe,a,qaClosed,nil);e!=nil{t.Fatal(e)}
 root:=filepath.Dir(exe)
 if !isRegular(filepath.Join(root,"version.dll"))||isRegular(filepath.Join(root,"winhttp.dll")){t.Fatal("two activation proxies")}
 if state:=InspectDeployment(exe,a);state.State!="files-installed"{t.Fatalf("%+v",state)}
 save:=filepath.Join(data,"save");put(t,save,[]byte("original"))
 if e=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
 if isRegular(filepath.Join(root,"version.dll"))||!isRegular(save){t.Fatal("incorrect restore ownership")}
}
func TestFix11DefaultAndForeignProxyProtection(t *testing.T){
 for _,names:=range [][]string{nil,{"winhttp.dll"},{"winhttp.dll","version.dll"}}{
  exe,_:=game(t,true,"2021.3.45f2",false);put(t,exe,fix11PE(names,false))
  if chooseActivation(exe)!="winhttp.dll"{t.Fatal("changed working default")}
 }
 exe,_:=game(t,true,"2023.2.10f1",false);put(t,exe,fix11PE([]string{"version.dll"},false))
 files:=raFixtureFiles(false,true);files["winhttp.dll"]=fix11PE(nil,true);a:=raAdapter(t,exe,files)
 foreign:=filepath.Join(filepath.Dir(exe),"version.dll");put(t,foreign,[]byte("not ours"))
 if e:=installWithGuard(exe,a,qaClosed,nil);e==nil{t.Fatal("foreign DLL replaced")}
 if b,_:=os.ReadFile(foreign);string(b)!="not ours"{t.Fatal("foreign content changed")}
}
func TestFix11ProxyExportsAndBrokenImports(t *testing.T){
 if versionProxyExports(peFixture(true))||!versionProxyExports(fix11PE(nil,true)){t.Fatal("unchecked proxy exports")}
 exe,_:=game(t,true,"2023.2.10f1",false)
 b:=fix11PE([]string{"version.dll"},false)
 binary.LittleEndian.PutUint32(b[512+12:],0xfffffff0);put(t,exe,b)
 if chooseActivation(exe)!="winhttp.dll"{t.Fatal("guessed from corrupted import metadata")}
 if p:=os.Getenv("RA11_CHECK_PROXY");p!=""{raw,e:=os.ReadFile(p);if e!=nil||!versionProxyExports(raw){t.Fatal("real pinned proxy missing required exports",e)}}
}
func TestFix11MetadataReasonsStayFailClosed(t *testing.T){
 for _,c:=range []struct{raw []byte;code string}{
  {[]byte{1,2},"METADATA_HEADER_TRUNCATED"},
  {[]byte("not-meta"),"METADATA_SIGNATURE_UNSUPPORTED"},
  {[]byte{0xaf,0x1b,0xb1,0xfa,0,0,0,0},"METADATA_VERSION_INVALID"},
 }{
  exe,d:=game(t,true,"6000.0.62f1",true)
  put(t,filepath.Join(d,"il2cpp_data","Metadata","global-metadata.dat"),c.raw)
  r:=Inspect(exe)
  if r.Code!="IL2CPP_METADATA_INCOMPLETE"||r.State=="candidate-detected"||!strings.Contains(r.Summary(),c.code){t.Fatalf("%+v",r)}
  if strings.Contains(r.Summary(),filepath.Dir(exe)){t.Fatal("private path in diagnostic")}
 }
}
func TestFix11BootReportVersionAndFailureCode(t *testing.T){
 stage:=t.TempDir()
 put(t,filepath.Join(stage,"native-boot-v1.json"),[]byte(`{"schema":"unity-ra-boot-v1","revision":"0.8.11","pid":123,"utc_ticks":10,"phase":"IA_UNITY_RA_DEPLOYMENT_FILES"}`))
 if got:=bootSummary(stage);!strings.Contains(got,"IA_UNITY_RA_DEPLOYMENT_FILES")||strings.Contains(got,"INVALID"){t.Fatal(got)}
}
