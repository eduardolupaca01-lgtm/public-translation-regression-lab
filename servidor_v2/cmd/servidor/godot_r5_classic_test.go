package main

import (
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "encoding/json"
 "os"
 "path/filepath"
 "testing"
)
func godotR5V1(t *testing.T,minor uint32,offset int,project bool,name string)[]byte{
 t.Helper()
 data:=[]byte("original fixture")
 if project{data=godotR2Config("application/run/main_scene")}
 u:=binary.LittleEndian
 n:=[]byte("res://"+name);for len(n)%4!=0{n=append(n,0)}
 h:=make([]byte,88);copy(h,"GDPC");u.PutUint32(h[4:],1);u.PutUint32(h[8:],3);u.PutUint32(h[12:],minor);u.PutUint32(h[84:],1)
 var dir bytes.Buffer
 binary.Write(&dir,u,uint32(len(n)));dir.Write(n);binary.Write(&dir,u,uint64(offset+88+4+len(n)+32));binary.Write(&dir,u,uint64(len(data)));sum:=md5.Sum(data);dir.Write(sum[:])
 return append(append(h,dir.Bytes()...),data...)
}
func TestGodotR5ClassicSourceAndAllPCKv1(t *testing.T){
 for _,v:=range []string{"3","4"}{
  project:=filepath.Join(t.TempDir(),"project.godot")
  if e:=os.WriteFile(project,[]byte("config_version="+v+"\n[application]\nrun/main_scene=\"res://scene.tscn\"\n"),0600);e!=nil{t.Fatal(e)}
  d,e:=detectGodot(project);if e!=nil||!d.installable()||d.Version!="3.x"||!bytes.Equal(godotBridgeFor(d),godotBridgeClassic3){t.Fatal(d,e)}
 }
 for minor:=uint32(0);minor<=6;minor++{
  p:=filepath.Join(t.TempDir(),"Game.pck")
  raw:=godotR5V1(t,minor,0,true,"project.binary")
  if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
  if e:=godotPackContract(p,0);e!=nil{t.Fatal(minor,e)}
  d,e:=detectGodot(p);if e!=nil||d.installable(){t.Fatal("standalone must not install",d,e)}
  if e=os.WriteFile(p,godotR5V1(t,minor,0,false,"dialogue.txt"),0600);e!=nil{t.Fatal(e)}
  if e=godotPackInventory(p,0,false);e!=nil{t.Fatal(minor,e)}
  if e=godotPackContract(p,0);e==nil{t.Fatal("extra as main")}
  for _,name:=range []string{"override.cfg","ia_godot_bridge/bridge.gd","../bad","native.gdnlib"}{
   if e=os.WriteFile(p,godotR5V1(t,minor,0,false,name),0600);e!=nil{t.Fatal(e)}
   if e=godotPackInventory(p,0,false);e==nil{t.Fatal("accepted collision",name)}
  }
  prefix:=bytes.Repeat([]byte{0x31},4096)
  v1:=godotR5V1(t,minor,len(prefix),true,"project.binary")
  tail:=make([]byte,12);binary.LittleEndian.PutUint64(tail,uint64(len(v1)));copy(tail[8:],"GDPC")
  if e=os.WriteFile(p,append(append(prefix,v1...),tail...),0600);e!=nil{t.Fatal(e)}
  if e=godotPackContract(p,4096);e!=nil{t.Fatal("embedded",minor,e)}
 }
}
func godotR5Owned(t *testing.T)(root,exe,side,hook,cfg string){
 t.Helper();root=t.TempDir();exe=filepath.Join(root,"Game.exe");side=filepath.Join(root,godotSide);hook=filepath.Join(root,godotHook);cfg=filepath.Join(root,"override.cfg")
 for _,p:=range []string{side,hook,filepath.Join(side,"engine")}{if e:=os.Mkdir(p,0700);e!=nil{t.Fatal(e)}}
 owner:=godotOwner{Schema:godotSchema,Bridge:hash(godotBridgeClassic3),Override:hash([]byte(godotOverride)),Target:&godotTarget{Kind:"external-pck",Launcher:"Game.exe",Pack:"Game.pck"}}
 raw,e:=json.Marshal(owner);if e!=nil{t.Fatal(e)}
 for p,b:=range map[string][]byte{exe:[]byte("MZoriginal with missing pack"),cfg:[]byte(godotOverride),filepath.Join(hook,"bridge.gd"):godotBridgeClassic3,filepath.Join(side,"owner-v1.json"):raw,filepath.Join(side,"memory-v1.sqlite3"):[]byte("memory sentinel")}{if e=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}}
 return
}
func TestGodotR5RecoveryAfterMissingPackAndPartialActivation(t *testing.T){
 for _,missing:=range []string{"none","cfg","hook","both"}{
  t.Run(missing,func(t *testing.T){
   _,exe,side,hook,cfg:=godotR5Owned(t)
   if missing=="cfg"||missing=="both"{if e:=os.Remove(cfg);e!=nil{t.Fatal(e)}}
   if missing=="hook"||missing=="both"{if e:=os.RemoveAll(hook);e!=nil{t.Fatal(e)}}
   if e:=godotRecover(exe);e!=nil{t.Fatal(e)}
   if !godotAbsent(cfg)||!godotAbsent(hook){t.Fatal("activation remained")}
   if e:=godotRecover(exe);e!=nil{t.Fatal("recovery not idempotent",e)}
   if b,e:=os.ReadFile(exe);e!=nil||string(b)!="MZoriginal with missing pack"{t.Fatal("original changed",e)}
   if b,e:=os.ReadFile(filepath.Join(side,"memory-v1.sqlite3"));e!=nil||string(b)!="memory sentinel"{t.Fatal("memory changed",e)}
  })
 }
}
func TestGodotR5ForeignOrActiveRecoveryIsRefused(t *testing.T){
 root,exe,side,hook,cfg:=godotR5Owned(t)
 foreign:=[]byte("[application]\nconfig/name=\"foreign\"")
 if e:=os.WriteFile(cfg,foreign,0600);e!=nil{t.Fatal(e)}
 if e:=godotRecover(exe);e==nil{t.Fatal("foreign override moved")}
 if b,e:=os.ReadFile(cfg);e!=nil||!bytes.Equal(b,foreign){t.Fatal("foreign altered")}
 if e:=os.WriteFile(cfg,[]byte(godotOverride),0600);e!=nil{t.Fatal(e)}
 if e:=os.WriteFile(filepath.Join(side,"active.lock"),nil,0600);e!=nil{t.Fatal(e)}
 if e:=godotRecover(exe);e==nil{t.Fatal("active recovery allowed")}
 if e:=os.Remove(filepath.Join(side,"active.lock"));e!=nil{t.Fatal(e)}
 other:=filepath.Join(root,"Other.exe");if e:=os.WriteFile(other,[]byte("MZother"),0600);e!=nil{t.Fatal(e)}
 if e:=godotRecover(other);e==nil{t.Fatal("wrong game recovered")}
 if godotAbsent(hook)||godotAbsent(cfg){t.Fatal("activation disappeared")}
}
func TestGodotR5EngineRepairRetainsPreviousFilesAndMemory(t *testing.T){
 for _,missing:=range []bool{false,true}{
  root,_,side,_,_:=godotR5Owned(t)
  oldEngine:=filepath.Join(side,"engine")
  if missing{if e:=os.Remove(oldEngine);e!=nil{t.Fatal(e)}}else{if e:=os.WriteFile(filepath.Join(oldEngine,"IATraductora.exe"),[]byte("old"),0600);e!=nil{t.Fatal(e)}}
  stage:=filepath.Join(root,"test-stage")
  if e:=os.MkdirAll(filepath.Join(stage,"engine"),0700);e!=nil{t.Fatal(e)}
  if e:=os.WriteFile(filepath.Join(stage,"engine","IATraductora.exe"),[]byte("new"),0600);e!=nil{t.Fatal(e)}
  if e:=os.WriteFile(filepath.Join(stage,"owner-v1.json"),[]byte("replacement"),0600);e!=nil{t.Fatal(e)}
  if e:=godotRepairEngine(side,stage);e!=nil{t.Fatal(e)}
  if b,e:=os.ReadFile(filepath.Join(oldEngine,"IATraductora.exe"));e!=nil||string(b)!="new"{t.Fatal("new worker not installed",e)}
  if b,e:=os.ReadFile(filepath.Join(side,"memory-v1.sqlite3"));e!=nil||string(b)!="memory sentinel"{t.Fatal("cache lost",e)}
  backups,e:=filepath.Glob(filepath.Join(side,"retired-engine-*"));if e!=nil||len(backups)!=1{t.Fatal(backups,e)}
  if !missing{if b,e:=os.ReadFile(filepath.Join(backups[0],"engine","IATraductora.exe"));e!=nil||string(b)!="old"{t.Fatal("old worker lost",e)}}
 }
}
