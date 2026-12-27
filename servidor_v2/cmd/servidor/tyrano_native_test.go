package main
import("crypto/sha256";"fmt";"encoding/binary";"encoding/json";"bytes";"os";"path/filepath";"runtime";"testing")

func TestTYRANONativeNWAndASAR(t *testing.T){
 if runtime.GOOS!="windows"{t.Skip("Windows PE fixture")}
 self,e:=os.Executable();if e!=nil{t.Fatal(e)}
 prefix,e:=os.ReadFile(self);if e!=nil{t.Fatal(e)}
 f:=tyranoFixture(t,"native.exe",prefix,"node_modules/example/native.node")
 original,e:=os.ReadFile(f);if e!=nil{t.Fatal(e)}
 p,e:=tyranoNativeDetect(f);if e!=nil||p.profile!="nw-exe"{t.Fatal(p,e)}
 if b,e:=os.ReadFile(f);e!=nil||!bytes.Equal(b,original){t.Fatal("EXE changed")}
 if _,e=os.Stat(filepath.Join(filepath.Dir(f),"IA Traductora"));!os.IsNotExist(e){t.Fatal("copy created")}
 dir:=t.TempDir();exe:=filepath.Join(dir,"electron.exe")
 if e=os.WriteFile(exe,prefix,0600);e!=nil{t.Fatal(e)}
 if e=os.Mkdir(filepath.Join(dir,"resources"),0700);e!=nil{t.Fatal(e)}
 files:=tyranoASARFixtureFiles();files["data/unrelated/native.dll"]="host resource must not block marker detection"
 a:=tyranoASARFixture(t,files);asar:=filepath.Join(dir,"resources","app.asar")
 if e=os.WriteFile(asar,a,0600);e!=nil{t.Fatal(e)}
 p,e=tyranoNativeDetect(exe);if e!=nil||p.profile!="electron-asar"{t.Fatal(p,e)}
 if b,e:=os.ReadFile(asar);e!=nil||!bytes.Equal(b,a){t.Fatal("ASAR changed")}
 if _,e=os.Stat(filepath.Join(dir,"IA Traductora"));!os.IsNotExist(e){t.Fatal("copy created")}
}

// Synthetic PE images cover the same Windows architecture and trailing
// COFF metadata shape as Electron releases, without using game bytes.
func tyranoV7PEFixture(t *testing.T,dir string,x64 bool)string{
 t.Helper()
 raw:=make([]byte,2048);copy(raw[:2],"MZ")
 u:=binary.LittleEndian;u.PutUint32(raw[60:64],128);c:=raw[128:]
 copy(c[:4],"PE\x00\x00");machine,magic,opt:=uint16(0x14c),uint16(0x10b),uint16(224)
 if x64{machine,magic,opt=0x8664,0x20b,240}
 u.PutUint16(c[4:6],machine);u.PutUint16(c[6:8],1)
 // A trailing COFF table pointer with zero symbols is not a reason to
 // reject a valid image. Invalid debug metadata must not block Tyrano.
 u.PutUint32(c[12:16],2000);u.PutUint32(c[16:20],0)
 u.PutUint16(c[20:22],opt);u.PutUint16(c[22:24],0x22)
 o:=c[24:];u.PutUint16(o[:2],magic);u.PutUint32(o[16:20],4096);u.PutUint32(o[56:60],8192);u.PutUint32(o[60:64],1024)
 sec:=o[opt:];copy(sec[:8],".text");u.PutUint32(sec[8:12],512);u.PutUint32(sec[12:16],4096);u.PutUint32(sec[16:20],512);u.PutUint32(sec[20:24],1024)
 u.PutUint32(raw[2000:2004],0xffffffff)
 f:=filepath.Join(dir,"Original.exe");if e:=os.WriteFile(f,raw,0600);e!=nil{t.Fatal(e)}
 if e:=os.Mkdir(filepath.Join(dir,"resources"),0700);e!=nil{t.Fatal(e)}
 asar:=tyranoASARFixture(t,tyranoASARFixtureFiles())
 if e:=os.WriteFile(filepath.Join(dir,"resources","app.asar"),asar,0600);e!=nil{t.Fatal(e)}
 return f
}
func TestTYRANONativeElectronPEV7(t *testing.T){
 for _,x64:=range []bool{false,true}{
  d:=t.TempDir();f:=tyranoV7PEFixture(t,d,x64)
  if p,e:=tyranoNativeDetect(f);e!=nil||p.profile!="electron-asar"{t.Fatal(p,e)}
  original,e:=os.ReadFile(f);if e!=nil{t.Fatal(e)}
  // Reject actual malformed signatures, not unsupported debug sections.
  bad:=append([]byte(nil),original...);bad[128]='X';if e=os.WriteFile(f,bad,0600);e!=nil{t.Fatal(e)}
  if _,e=tyranoNativeDetect(f);e==nil{t.Fatal("invalid PE accepted")}
 }
}
func TestTYRANONativeInstallV8(t *testing.T){
 if len(tyranoNativeLauncherBytes)<1024||os.Getenv("CN_SERVER")==""{t.Skip("requires compiled integrated worker and exact base")}
 pkg,e:=readPackage(os.Getenv("CN_SERVER"));if e!=nil{t.Fatal(e)};defer pkg.Close()
 for _,x64:=range []bool{false,true}{
  d:=t.TempDir();source:=tyranoV7PEFixture(t,d,x64);original,_:=digestFile(source);asar:=filepath.Join(d,"resources","app.asar");oldasar,_:=digestFile(asar)
  f,e:=tyranoNativeInstall(source,pkg);if e!=nil{t.Fatal(e)}
  raw,e:=os.ReadFile(filepath.Join(d,tyranoMarkerName));if e!=nil{t.Fatal(e)}
  var m tyranoInstallMarker;if e=json.Unmarshal(raw,&m);e!=nil||m.GameSHA!=original||m.Motor!="TYRANO"||m.WorkerSHA!=m.LauncherSHA{t.Fatal(m,e)}
  if h,_:=digestFile(f);h!=m.LauncherSHA{t.Fatal("marker launcher hash")}
  if h,_:=digestFile(source);h!=original{t.Fatal("original changed")}
  if h,_:=digestFile(asar);h!=oldasar{t.Fatal("ASAR changed")}
  if _,e=tyranoNativeInstall(source,pkg);e!=nil{t.Fatal("reinstall",e)}
  // Simulate an owned V7 installation, retaining its SQLite/UI state.
  root:=tyranoNativeRoot(d)
  receipt,e:=tyranoNativeRead(d);if e!=nil{t.Fatal(e)}
  oldWorker:=[]byte("MZ synthetic owned V7 migration fixture")
  oldSHA:=fmt.Sprintf("%x",sha256.Sum256(oldWorker))
  if e=os.WriteFile(f,oldWorker,0600);e!=nil{t.Fatal(e)}
  receipt.Schema=tyranoV7Schema;receipt.LauncherSHA=oldSHA
  rb,e:=json.Marshal(receipt);if e!=nil{t.Fatal(e)}
  if e=os.WriteFile(filepath.Join(root,"receipt.json"),rb,0600);e!=nil{t.Fatal(e)}
  cache:=filepath.Join(root,"IA Traductora",".local","Rpg","cache")
  ui:=filepath.Join(root,"ui-cache")
  for _,dir:=range []string{cache,ui}{if e=os.MkdirAll(dir,0700);e!=nil{t.Fatal(e)};if e=os.WriteFile(filepath.Join(dir,"synthetic-state"),[]byte("preserve"),0600);e!=nil{t.Fatal(e)}}
  if _,e=tyranoNativeInstall(source,pkg);e!=nil{t.Fatal("migration",e)}
  for _,dir:=range []string{cache,ui}{if b,e:=os.ReadFile(filepath.Join(dir,"synthetic-state"));e!=nil||string(b)!="preserve"{t.Fatal("cache lost",dir,e)}}
  if receipt,e:=tyranoNativeRead(d);e!=nil||receipt.Schema!=tyranoNativeSchema{t.Fatal("V8 receipt",receipt,e)}
 }
}
