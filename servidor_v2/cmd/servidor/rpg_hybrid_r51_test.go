package main
import("os";"path/filepath";"testing";"bytes")
func TestR51HybridInstallRestore(t *testing.T){
 root:=t.TempDir()
 original:=[]byte(`<html><body><div id="uiLayer"></div><script src="js/lib/phaser.min.js"></script><script src="js/lib/mv/Game_Message.js"></script><script src="js/lib/mv/Game_Interpreter.js"></script><script src="data/bundle.js"></script><script src="js/core/ui.js"></script><script src="js/core/storage.js"></script><script src="js/mv/bridge.js"></script><script src="js/boot.js?v=1.00"></script></body></html>`)
 files:=map[string][]byte{"Game.exe":[]byte("MZ"),"nw.dll":[]byte("fixture"),"package.json":[]byte("{\"main\":\"www/index.html\"}"),"www/index.html":original,"www/data/mv/System.json":[]byte("{}")}
 for _,p:=range []string{"js/lib/phaser.min.js","js/lib/mv/Game_Message.js","js/lib/mv/Game_Interpreter.js","data/bundle.js","js/core/ui.js","js/core/storage.js","js/mv/bridge.js","js/boot.js"}{files["www/"+p]=[]byte("fixture")}
 for p,b:=range files{f:=filepath.Join(root,filepath.FromSlash(p));if e:=os.MkdirAll(filepath.Dir(f),0700);e!=nil{t.Fatal(e)};if e:=os.WriteFile(f,b,0600);e!=nil{t.Fatal(e)}}
 exe:=filepath.Join(root,"Game.exe")
 if k,e:=detectInstallTarget(exe);e!=nil||k!=hybridKind{t.Fatal(k,e)}
 pkg,e:=readPackage(fakePackage(t));if e!=nil{t.Fatal(e)};defer pkg.Close()
 if e=Install(exe,pkg);e!=nil{t.Fatal(e)}
 if _,e=installedPackageIdentity(exe,pkg);e!=nil{t.Fatal(e)}
 if e=Install(exe,pkg);e!=nil{t.Fatal(e)}
 index:=filepath.Join(root,"www","index.html");b,e:=os.ReadFile(index);if e!=nil||!bytes.Contains(b,[]byte(hybridTag)){t.Fatal(e)}
 if e=RecoverGame(exe);e!=nil{t.Fatal(e)}
 b,e=os.ReadFile(index);if e!=nil||!bytes.Equal(b,original){t.Fatal("restore",e)}
 if e=RecoverGame(exe);e!=nil{t.Fatal(e)}
 if e=Install(exe,pkg);e!=nil{t.Fatal(e)}
 if e=os.WriteFile(index,append(append([]byte{},original...),[]byte("changed")...),0600);e!=nil{t.Fatal(e)}
 if e=RecoverGame(exe);e==nil{t.Fatal("foreign index overwritten")}
 for p,want:=range files{if p=="www/index.html"{continue};got,e:=os.ReadFile(filepath.Join(root,filepath.FromSlash(p)));if e!=nil||!bytes.Equal(got,want){t.Fatal("game data altered",p)}}
}
