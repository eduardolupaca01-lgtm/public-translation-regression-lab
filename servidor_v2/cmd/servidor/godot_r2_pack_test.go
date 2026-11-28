package main

import(
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "os"
 "path/filepath"
 "testing"
)
func godotR2Config(keys ...string)[]byte{
 var b bytes.Buffer;b.WriteString("ECFG")
 u:=binary.LittleEndian
 binary.Write(&b,u,uint32(len(keys)))
 for _,key:=range keys{
  binary.Write(&b,u,uint32(len(key)));b.WriteString(key)
  binary.Write(&b,u,uint32(4));b.Write([]byte{0,0,0,0})
 }
 return b.Bytes()
}
func godotR2FixturePack(t *testing.T,extra string,flags uint32,entryFlags uint32,keys ...string)string{
 t.Helper()
 u:=binary.LittleEndian;var dir,data bytes.Buffer
 files:=[]struct{name string;value []byte}{{"res://project.binary",godotR2Config(keys...)}}
 if extra!=""{files=append(files,struct{name string;value []byte}{extra,[]byte("fixture")})}
 for _,file:=range files{
  name:=[]byte(file.name);for len(name)%4!=0{name=append(name,0)}
  binary.Write(&dir,u,uint32(len(name)));dir.Write(name)
  binary.Write(&dir,u,uint64(data.Len()));binary.Write(&dir,u,uint64(len(file.value)))
  m:=md5.Sum(file.value);dir.Write(m[:]);binary.Write(&dir,u,entryFlags)
  data.Write(file.value)
 }
 h:=make([]byte,100);copy(h,"GDPC");u.PutUint32(h[4:],2);u.PutUint32(h[8:],4);u.PutUint32(h[12:],3)
 u.PutUint32(h[20:],flags);u.PutUint64(h[24:],uint64(100+dir.Len()));u.PutUint32(h[96:],uint32(len(files)))
 p:=filepath.Join(t.TempDir(),"Game.pck")
 if e:=os.WriteFile(p,append(append(h,dir.Bytes()...),data.Bytes()...),0600);e!=nil{t.Fatal(e)}
 return p
}
func TestGodotR2PackDirectoryContract(t *testing.T){
 good:=[]string{"application/run/main_scene","autoload/Original"}
 p:=godotR2FixturePack(t,"res://scene.gdc",0,0,good...)
 if e:=godotPackContract(p,0);e!=nil{t.Fatal(e)}
 d,e:=detectGodot(p);if e!=nil||d.installable(){t.Fatal("standalone PCK must remain inspection only",d,e)}
 for _,name:=range []string{"res://override.cfg","res://IA_GODOT_BRIDGE/bridge.gd","res://../outside","res://a.gdextension","res://Project.binary","res://project.godot"}{
  if e:=godotPackContract(godotR2FixturePack(t,name,0,0,good...),0);e==nil{t.Fatalf("accepted unsafe pack: %s",name)}
 }
 if e:=godotPackContract(godotR2FixturePack(t,"",1,0,good...),0);e==nil{t.Fatal("accepted encrypted directory")}
 if e:=godotPackContract(godotR2FixturePack(t,"",0,1,good...),0);e==nil{t.Fatal("accepted encrypted entry")}
 if e:=godotPackContract(godotR2FixturePack(t,"",0,0,"application/run/main_scene","autoload/IAGodotBridge"),0);e==nil{t.Fatal("accepted existing autoload")}
 if e:=godotPackContract(godotR2FixturePack(t,"",0,0,"autoload/Other"),0);e==nil{t.Fatal("accepted missing main scene")}
 raw,e:=os.ReadFile(p);if e!=nil{t.Fatal(e)}
 raw[len(raw)-1]^=1
 // Project binary hash is tested separately, not the last unrelated entry.
 q:=godotR2FixturePack(t,"",0,0,good...)
 raw,e=os.ReadFile(q);if e!=nil{t.Fatal(e)};raw[len(raw)-1]^=1
 if e=os.WriteFile(q,raw,0600);e!=nil{t.Fatal(e)}
 if e=godotPackContract(q,0);e==nil{t.Fatal("accepted changed project binary")}
}
func TestGodotR2EmbeddedRelativeBaseAndBoundedRead(t *testing.T){
 p:=godotR2FixturePack(t,"",0,0,"application/run/main_scene")
 raw,e:=os.ReadFile(p);if e!=nil{t.Fatal(e)}
 binary.LittleEndian.PutUint32(raw[20:],2)
 prefix:=bytes.Repeat([]byte{0x31},1536)
 all:=append(prefix,raw...)
 footer:=make([]byte,12);binary.LittleEndian.PutUint64(footer,uint64(len(raw)));copy(footer[8:],"GDPC")
 all=append(all,footer...)
 if e=os.WriteFile(p,all,0600);e!=nil{t.Fatal(e)}
 if e=godotPackContract(p,1536);e!=nil{t.Fatal(e)}
 if e=os.WriteFile(p,all[:len(all)-24],0600);e!=nil{t.Fatal(e)}
 if e=godotPackContract(p,1536);e==nil{t.Fatal("accepted truncated embedded pack")}
}
func TestGodotR2TargetIdentity(t *testing.T){
 r:=t.TempDir()
 exe,pck:=filepath.Join(r,"Game.exe"),filepath.Join(r,"Game.pck")
 if e:=os.WriteFile(exe,[]byte("synthetic executable"),0600);e!=nil{t.Fatal(e)}
 if e:=os.WriteFile(pck,[]byte("synthetic pack"),0600);e!=nil{t.Fatal(e)}
 d:=godotDetection{Root:r,Kind:"external-pck",Launcher:exe,PackPath:pck,ExportReady:true}
 first,e:=godotTargetFor(d);if e!=nil{t.Fatal(e)}
 same,e:=godotTargetFor(d);if e!=nil||!godotSameTarget(first,same){t.Fatal("identity unstable",e)}
 if e=os.WriteFile(pck,[]byte("changed original"),0600);e!=nil{t.Fatal(e)}
 next,e:=godotTargetFor(d);if e!=nil||godotSameTarget(first,next){t.Fatal("changed original not detected",e)}
 if godotSameTarget(first,nil){t.Fatal("source and export identity merged")}
}
