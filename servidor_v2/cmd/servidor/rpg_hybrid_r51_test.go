package main
import("os";"path/filepath";"testing";"bytes";"encoding/json";"encoding/binary";"strings")
// Structural fixtures only; these are never executed.
func hybridFixturePE(machine uint16,dll bool,marker []byte)[]byte{
 raw:=make([]byte,1024)
 copy(raw,[]byte("MZ"));binary.LittleEndian.PutUint32(raw[60:],0x80)
 copy(raw[0x80:],[]byte("PE\x00\x00"))
 binary.LittleEndian.PutUint16(raw[0x84:],machine)
 binary.LittleEndian.PutUint16(raw[0x86:],1)
 binary.LittleEndian.PutUint16(raw[0x94:],0xf0)
 flags:=uint16(0x22);if dll{flags|=0x2000}
 binary.LittleEndian.PutUint16(raw[0x96:],flags)
 magic:=uint16(0x20b);if machine==0x014c{magic=0x10b}
 binary.LittleEndian.PutUint16(raw[0x98:],magic)
 binary.LittleEndian.PutUint32(raw[0x98+16:],0x1000)
 binary.LittleEndian.PutUint32(raw[0x98+56:],0x2000)
 copy(raw[512:],marker)
 return raw
}
func TestR51HybridLauncherIdentity(t *testing.T){
 root:=t.TempDir()
 write:=func(name string,raw []byte)string{
  p:=filepath.Join(root,name);if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)};return p
 }
 write("nw.dll",hybridFixturePE(0x8664,true,nil))
 good:=hybridFixturePE(0x8664,false,hybridWideASCII("nw.dll\x00"))
 for _,name:=range []string{"Game.exe","nw.exe","Juego japonés - copia.exe","物語.exe"}{
  if !hybridMainLauncher(write(name,good),root){t.Fatal("valid launcher rejected",name)}
 }
 resource:=append(hybridWideASCII("OriginalFilename\x00"),hybridWideASCII("nw.exe\x00")...)
 if !hybridMainLauncher(write("Otro nombre.exe",hybridFixturePE(0x8664,false,resource)),root){t.Fatal("original PE identity rejected")}
 cases:=map[string][]byte{
  "crashpad_handler.exe":good,
  "notification_helper.exe":good,
  "setup.exe":good,
  "IATraductora.exe":good,
  "Unrelated.exe":hybridFixturePE(0x8664,false,[]byte("unrelated")),
  "Wrong arch.exe":hybridFixturePE(0x014c,false,[]byte("nw.dll\x00")),
  "Dll renamed.exe":hybridFixturePE(0x8664,true,[]byte("nw.dll\x00")),
  "Not PE.exe":[]byte("nw.dll\x00"),
 }
 for name,raw:=range cases{if hybridMainLauncher(write(name,raw),root){t.Fatal("not the main launcher",name)}}
}
func TestR51HybridInstallRestore(t *testing.T){
 root:=t.TempDir()
 original:=[]byte(`<html><body><div id="uiLayer"></div><script src="js/lib/phaser.min.js"></script><script src="js/lib/mv/Game_Message.js"></script><script src="js/lib/mv/Game_Interpreter.js"></script><script src="data/bundle.js"></script><script src="js/core/ui.js"></script><script src="js/core/storage.js"></script><script src="js/mv/bridge.js"></script><script src="js/boot.js?v=1.00"></script></body></html>`)
 const gameName="Juego japonés - copia.exe"
 files:=map[string][]byte{gameName:hybridFixturePE(0x8664,false,hybridWideASCII("nw.dll\x00")),"nw.dll":hybridFixturePE(0x8664,true,nil),"package.json":[]byte("{\"main\":\"www/index.html\"}"),"www/index.html":original,"www/data/mv/System.json":[]byte("{}")}
 for _,p:=range []string{"js/lib/phaser.min.js","js/lib/mv/Game_Message.js","js/lib/mv/Game_Interpreter.js","data/bundle.js","js/core/ui.js","js/core/storage.js","js/mv/bridge.js","js/boot.js"}{files["www/"+p]=[]byte("fixture")}
 for p,b:=range files{f:=filepath.Join(root,filepath.FromSlash(p));if e:=os.MkdirAll(filepath.Dir(f),0700);e!=nil{t.Fatal(e)};if e:=os.WriteFile(f,b,0600);e!=nil{t.Fatal(e)}}
 exe:=filepath.Join(root,gameName)
 if k,e:=detectInstallTarget(exe);e!=nil||k!=hybridKind{t.Fatal(k,e)}
 helper:=filepath.Join(root,"Unrelated.exe")
 if e:=os.WriteFile(helper,hybridFixturePE(0x8664,false,nil),0600);e!=nil{t.Fatal(e)}
 if _,e:=detectInstallTarget(helper);e==nil||!strings.Contains(e.Error(),"IA_RPG_HIBRIDO_SELECCIONA_EXE_PRINCIPAL"){t.Fatal("auxiliary admitted",e)}
 pkg,e:=readPackage(fakePackage(t));if e!=nil{t.Fatal(e)};defer pkg.Close()
 if e=Install(exe,pkg);e!=nil{t.Fatal(e)}
 if _,e=installedPackageIdentity(exe,pkg);e!=nil{t.Fatal(e)}
 if e=Install(exe,pkg);e!=nil{t.Fatal(e)}
 index:=filepath.Join(root,"www","index.html");b,e:=os.ReadFile(index);if e!=nil||!bytes.Contains(b,[]byte(hybridTag)){t.Fatal(e)}
 if e=RecoverGame(exe);e!=nil{t.Fatal(e)}
 b,e=os.ReadFile(index);if e!=nil||!bytes.Equal(b,original){t.Fatal("restore",e)}
 if e=RecoverGame(exe);e!=nil{t.Fatal(e)}
 if e=Install(exe,pkg);e!=nil{t.Fatal(e)}
 // Simulate a previously installed R51 with an old worker and original
 // no-query script tag. The real production allowlist remains exact.
 legacy:=[]byte("authored historical adapter fixture")
 allow:=hybridPriorAdapterAllowed;hybridPriorAdapterAllowed=func(s string)bool{return s==hash(legacy)};defer func(){hybridPriorAdapterAllowed=allow}()
 oldIndex,e:=hybridPatchFor(original,hybridLegacyBuild);if e!=nil{t.Fatal(e)}
 _,adapter,_,receipt:=hybridPaths(root)
 if e=os.WriteFile(index,oldIndex,0600);e!=nil{t.Fatal(e)}
 if e=os.WriteFile(adapter,legacy,0600);e!=nil{t.Fatal(e)}
 previousWorker:=[]byte("older verified fixture worker");if e=os.WriteFile(hybridWorker(root),previousWorker,0600);e!=nil{t.Fatal(e)}
 ownerFile:=filepath.Join(root,brandFolder,"owner-v1.json");owner,e:=iaReadOwner(ownerFile);if e!=nil{t.Fatal(e)}
 owner.WorkerSHA=hash(previousWorker);marker,_:=json.Marshal(owner);if e=os.WriteFile(ownerFile,marker,0600);e!=nil{t.Fatal(e)}
 prior:=hybridReceipt{"ia-rpg-hybrid-v1",hybridLegacyBuild,hash(original),hash(oldIndex),hash(legacy),hash(previousWorker)}
 raw,_:=json.Marshal(prior);if e=os.WriteFile(receipt,raw,0600);e!=nil{t.Fatal(e)}
 cache:=filepath.Join(root,brandFolder,".local","Rpg","cache");if e=os.MkdirAll(cache,0700);e!=nil{t.Fatal(e)}
 cached:=filepath.Join(cache,"translation-memory-v2.sqlite3");if e=os.WriteFile(cached,[]byte("preserve cache"),0600);e!=nil{t.Fatal(e)}
 if e=Install(exe,pkg);e!=nil{t.Fatal("old R51 migration",e)}
 if _,e=installedPackageIdentity(exe,pkg);e!=nil{t.Fatal(e)}
 if hashMustRead(cached)!=hash([]byte("preserve cache")){t.Fatal("cache changed")}
 if hashMustRead(hybridWorker(root))!=pkg.manifest.Files["IATraductora.exe"]{t.Fatal("worker not upgraded")}
 if _,e=os.Lstat(hybridTransitionPath(root));!os.IsNotExist(e){t.Fatal("upgrade journal remained",e)}
 if e=RecoverGame(exe);e!=nil{t.Fatal(e)}
 if hashMustRead(index)!=hash(original){t.Fatal("legacy restore")}
 if e=Install(exe,pkg);e!=nil{t.Fatal(e)}
 if e=os.WriteFile(index,append(append([]byte{},original...),[]byte("changed")...),0600);e!=nil{t.Fatal(e)}
 if e=RecoverGame(exe);e==nil{t.Fatal("foreign index overwritten")}
 for p,want:=range files{if p=="www/index.html"{continue};got,e:=os.ReadFile(filepath.Join(root,filepath.FromSlash(p)));if e!=nil||!bytes.Equal(got,want){t.Fatal("game data altered",p)}}
}
