package main
import("bytes";"os";"path/filepath";"runtime";"testing")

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
