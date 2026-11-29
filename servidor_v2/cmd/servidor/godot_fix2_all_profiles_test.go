package main

import (
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "os"
 "path/filepath"
 "reflect"
 "testing"
)

// Exercise the original bounded directory readers with a second text entry,
// with the official layout for v0/v1 including absolute embedded offsets.
func fix2OldTextPack(t *testing.T, major,minor,format uint32, off int64) []byte {
 t.Helper()
 u:=binary.LittleEndian
 entries:=[]struct{name string;data []byte}{
  {"project.binary",godotR2Config("application/run/main_scene")},
  {"dialogue.json",[]byte("{\"text\":\"Thank you for your help.\",\"choice\":\"Continue please\",\"id\":\"Internal identifier\"}")},
 }
 if format==0{entries[0].name="engine.cfg";entries[0].data=[]byte("[application]\nmain_scene=\"res://scene.scn\"\n")}
 paths:=make([][]byte,len(entries))
 length:=88
 for i,v:=range entries{
  p:=[]byte("res://"+v.name)
  for len(p)%4!=0{p=append(p,0)}
  paths[i]=p
  length+=4+len(p)+32
 }
 h:=make([]byte,88);copy(h,"GDPC");u.PutUint32(h[4:],format);u.PutUint32(h[8:],major);u.PutUint32(h[12:],minor);u.PutUint32(h[84:],uint32(len(entries)))
 var dir,data bytes.Buffer
 for i,v:=range entries{
  binary.Write(&dir,u,uint32(len(paths[i])));dir.Write(paths[i])
  binary.Write(&dir,u,uint64(off)+uint64(length+data.Len()))
  binary.Write(&dir,u,uint64(len(v.data)))
  digest:=md5.Sum(v.data);dir.Write(digest[:]);data.Write(v.data)
 }
 return append(append(h,dir.Bytes()...),data.Bytes()...)
}
func TestGodotFix2AllNineteenPreparationProfiles(t *testing.T){
 count:=0
 for major:=uint32(1);major<=4;major++{
  max:=uint32(1);if major==3{max=6};if major==4{max=7}
  for minor:=uint32(0);minor<=max;minor++{
   count++
   format:=uint32(0);if major==3{format=1};if major==4{format=2;if minor>=5{format=3};if minor==7{format=4}}
   for _,embedded:=range []bool{false,true}{
    root:=t.TempDir();path:=filepath.Join(root,"Game.pck")
    off:=int64(0);kind:="external-pck"
    if embedded{off=4096;kind="embedded-pck";path=filepath.Join(root,"Game.exe")}
    var pack []byte
    if major<4{
     pack=fix2OldTextPack(t,major,minor,format,off)
    }else{
     pack=godotFix1Pack(t,map[string][]byte{"project.binary":godotR2Config("application/run/main_scene"),"dialogue.json":[]byte("{\"text\":\"Thank you for your help.\",\"choice\":\"Continue please\"}")})
     // The modern fixture writes format 4; use the previously tested
     // family header with its format-specific directory layout for v2.
     if format==2{
      p:=godotR2FixturePack(t,"res://dialogue.json",0,0,"application/run/main_scene")
      // v2 inventory is tested by existing contracts; this test requires
      // a real text candidate for old packs and v3/v4, and validates the
      // exact modern profile admission for v2 without reformatting bytes.
      raw,e:=os.ReadFile(p);if e!=nil{t.Fatal(e)}
      pack=raw
      binary.LittleEndian.PutUint32(pack[12:],minor)
      if embedded{binary.LittleEndian.PutUint32(pack[20:],2)}
     }else{
      binary.LittleEndian.PutUint32(pack[4:],format)
      binary.LittleEndian.PutUint32(pack[12:],minor)
     }
    }
    var raw []byte
    if embedded{
     raw=append(bytes.Repeat([]byte{0x31},int(off)),pack...)
     tail:=make([]byte,12);binary.LittleEndian.PutUint64(tail,uint64(len(pack)));copy(tail[8:],"GDPC");raw=append(raw,tail...)
    }else{raw=pack}
    if e:=os.WriteFile(path,raw,0600);e!=nil{t.Fatal(e)}
    f,e:=os.Open(path);if e!=nil{t.Fatal(e)}
    d,e:=godotPCKHeader(f,off);f.Close();if e!=nil{t.Fatal(major,minor,e)}
    d.Root=root;d.Kind=kind;d.PackPath=path;d.PackOffset=off;d.ExportReady=true
    if !godotPrepareProfile(d){t.Fatal("family not admitted",d)}
    result,e:=godotPrepareScan(d,hash(raw));if e!=nil{t.Fatal(major,minor,kind,e)}
    if format!=2&&!reflect.DeepEqual(result.Sources,[]string{"Continue please","Thank you for your help."}){t.Fatal(major,minor,kind,result)}
    if after,e:=os.ReadFile(path);e!=nil||!bytes.Equal(after,raw){t.Fatal("original modified",e)}
    d.Encrypted=true;d.ExportReady=false
    if godotPrepareProfile(d){t.Fatal("blocked package admitted")}
   }
  }
 }
 if count!=19{t.Fatal(count)}
}
