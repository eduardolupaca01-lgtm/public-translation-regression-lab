package main
import(
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "os"
 "path/filepath"
 "testing"
)
func godotR4Pack(t *testing.T,minor,format uint32,project bool,name string,entryFlags uint32)string{
 t.Helper()
 u:=binary.LittleEndian
 data:=[]byte("fixture")
 if project{data=godotR2Config("application/run/main_scene")}
 rawName:=[]byte("res://"+name);for len(rawName)%4!=0{rawName=append(rawName,0)}
 var dir bytes.Buffer
 binary.Write(&dir,u,uint32(len(rawName)));dir.Write(rawName)
 binary.Write(&dir,u,uint64(0));binary.Write(&dir,u,uint64(len(data)))
 digest:=md5.Sum(data);dir.Write(digest[:]);binary.Write(&dir,u,entryFlags)
 h:=make([]byte,104);copy(h,"GDPC");u.PutUint32(h[4:],format);u.PutUint32(h[8:],4);u.PutUint32(h[12:],minor)
 var out []byte
 if format==2{
  h=h[:100];u.PutUint64(h[24:],uint64(len(h)+dir.Len()));u.PutUint32(h[96:],1)
  out=append(append(h,dir.Bytes()...),data...)
 }else{
  u.PutUint32(h[20:],2);u.PutUint64(h[24:],104);u.PutUint64(h[32:],uint64(104+len(data)))
  var count [4]byte;u.PutUint32(count[:],1)
  out=append(append(append(h,data...),count[:]...),dir.Bytes()...)
 }
 p:=filepath.Join(t.TempDir(),"Fixture.pck")
 if e:=os.WriteFile(p,out,0600);e!=nil{t.Fatal(e)}
 return p
}
func TestGodotR4AllModernPackFamilies(t *testing.T){
 for minor:=uint32(0);minor<=7;minor++{
  format:=uint32(2);if minor>=5{format=3};if minor==7{format=4}
  p:=godotR4Pack(t,minor,format,true,"project.binary",0)
  if e:=godotPackContract(p,0);e!=nil{t.Fatal(minor,format,e)}
  extra:=godotR4Pack(t,minor,format,false,"extra_dialogue.txt",0)
  if e:=godotPackInventory(extra,0,false);e!=nil{t.Fatal(minor,e)}
  if e:=godotPackContract(extra,0);e==nil{t.Fatal("accepted extra as primary")}
  for _,name:=range []string{"override.cfg","ia_godot_bridge/bridge.gd","../bad","x.gdextension"}{
   if e:=godotPackInventory(godotR4Pack(t,minor,format,false,name,0),0,false);e==nil{t.Fatal("unsafe extra",name)}
  }
  if e:=godotPackInventory(godotR4Pack(t,minor,format,false,"extra_dialogue.txt",1),0,false);e==nil{t.Fatal("encrypted file accepted")}
 }
}
func TestGodotR4LegacyHeaderRecognitionOnly(t *testing.T){
 for _,major:=range []uint32{1,2,3}{
  h:=make([]byte,88);copy(h,"GDPC")
  if major==3{binary.LittleEndian.PutUint32(h[4:],1)}
  binary.LittleEndian.PutUint32(h[8:],major);binary.LittleEndian.PutUint32(h[84:],1)
  p:=filepath.Join(t.TempDir(),"Fixture.pck")
  if e:=os.WriteFile(p,h,0600);e!=nil{t.Fatal(e)}
  d,e:=detectGodot(p);if e!=nil||d.installable(){t.Fatal(d,e)}
 }
}
func TestGodotR4AdditionalPackIdentity(t *testing.T){
 root:=t.TempDir()
 exe:=filepath.Join(root,"Game.exe");if e:=os.WriteFile(exe,[]byte("test"),0600);e!=nil{t.Fatal(e)}
 main:=filepath.Join(root,"Game.pck");raw,e:=os.ReadFile(godotR4Pack(t,6,3,true,"project.binary",0));if e!=nil{t.Fatal(e)};if e=os.WriteFile(main,raw,0600);e!=nil{t.Fatal(e)}
 extra:=filepath.Join(root,"Dialogues.pck");raw,e=os.ReadFile(godotR4Pack(t,6,3,false,"extra_dialogue.txt",0));if e!=nil{t.Fatal(e)};if e=os.WriteFile(extra,raw,0600);e!=nil{t.Fatal(e)}
 d:=godotDetection{Root:root,Kind:"external-pck",Version:"4.6.0",PackFormat:3,PackPath:main,Launcher:exe,ExportReady:true}
 d.Extras,e=godotAdditionalPacks(d);if e!=nil||len(d.Extras)!=1{t.Fatal(d.Extras,e)}
 before,e:=godotTargetFor(d);if e!=nil{t.Fatal(e)}
 raw[len(raw)-1]^=1;if e=os.WriteFile(extra,raw,0600);e!=nil{t.Fatal(e)}
 after,e:=godotTargetFor(d);if e!=nil||godotSameTarget(before,after){t.Fatal("changed extra did not change identity",e)}
 if e=os.WriteFile(extra,[]byte("broken"),0600);e!=nil{t.Fatal(e)}
 if _,e=godotAdditionalPacks(d);e==nil{t.Fatal("malformed supplemental pack accepted")}
}
