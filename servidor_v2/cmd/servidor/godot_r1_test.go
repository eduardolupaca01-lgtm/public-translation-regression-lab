package main

import("encoding/binary";"os";"path/filepath";"testing")
func TestGodotR1Detection(t *testing.T){
 r:=t.TempDir();project:=filepath.Join(r,"project.godot")
 if e:=os.WriteFile(project,[]byte("config_version=5\n[application]\nconfig/features=PackedStringArray(\"4.3\", \"GL Compatibility\")\n"),0600);e!=nil{t.Fatal(e)}
 d,e:=detectGodot(project);if e!=nil||!d.installable(){t.Fatal(d,e)}
 h:=make([]byte,100);copy(h,"GDPC");u:=binary.LittleEndian;u.PutUint32(h[4:],2);u.PutUint32(h[8:],4);u.PutUint32(h[12:],3);u.PutUint32(h[96:],1)
 pack,exe:=filepath.Join(r,"Game.pck"),filepath.Join(r,"Game.exe")
 if e=os.WriteFile(pack,h,0600);e!=nil{t.Fatal(e)};if e=os.WriteFile(exe,[]byte("MZfixture"),0600);e!=nil{t.Fatal(e)}
 d,e=detectGodot(exe);if e!=nil||d.Kind!="external-pck"||d.installable(){t.Fatal(d,e)}
 u.PutUint32(h[20:],1);if e=os.WriteFile(pack,h,0600);e!=nil{t.Fatal(e)}
 d,e=detectGodot(pack);if e!=nil||!d.Encrypted{t.Fatal(d,e)}
 footer:=make([]byte,12);u.PutUint64(footer,uint64(len(h)));copy(footer[8:],"GDPC")
 if e=os.WriteFile(exe,append(append([]byte("MZfixture"),h...),footer...),0600);e!=nil{t.Fatal(e)}
 d,e=detectGodot(exe);if e!=nil||d.Kind!="embedded-pck"{t.Fatal(d,e)}
 if e=os.WriteFile(pack,[]byte("GDPC"),0600);e!=nil{t.Fatal(e)};if _,e=detectGodot(pack);e==nil{t.Fatal("truncated PCK accepted")}
}
func TestGodotR1RecoverPreservesOriginal(t *testing.T){
 r:=t.TempDir();project:=filepath.Join(r,"project.godot")
 original:=[]byte("config_version=5\n[application]\nconfig/features=PackedStringArray(\"4.3\")\n")
 side,hook,cfg:=filepath.Join(r,godotSide),filepath.Join(r,godotHook),filepath.Join(r,"override.cfg")
 for _,p:=range []string{side,hook}{if e:=os.Mkdir(p,0700);e!=nil{t.Fatal(e)}}
 m:=[]byte("{\"schema\":\""+godotSchema+"\",\"bridge_sha256\":\""+hash(godotBridge)+"\",\"override_sha256\":\""+hash([]byte(godotOverride))+"\"}")
 for p,b:=range map[string][]byte{project:original,cfg:[]byte(godotOverride),filepath.Join(hook,"bridge.gd"):godotBridge,filepath.Join(side,"owner-v1.json"):m,filepath.Join(side,"memory-v1.sqlite3"):[]byte("sentinel")}{if e:=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}}
 lock:=filepath.Join(side,"active.lock");if e:=os.WriteFile(lock,nil,0600);e!=nil{t.Fatal(e)}
 if e:=godotRecover(project);e==nil{t.Fatal("recovered active game")};if e:=os.Remove(lock);e!=nil{t.Fatal(e)}
 if e:=godotRecover(project);e!=nil{t.Fatal(e)};if !godotAbsent(cfg)||!godotAbsent(hook){t.Fatal("hook remained")}
 if b,e:=os.ReadFile(project);e!=nil||string(b)!=string(original){t.Fatal("original changed")}
 if b,e:=os.ReadFile(filepath.Join(side,"memory-v1.sqlite3"));e!=nil||string(b)!="sentinel"{t.Fatal("memory changed")}
}
