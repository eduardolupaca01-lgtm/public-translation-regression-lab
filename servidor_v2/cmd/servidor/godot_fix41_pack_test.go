package main

import (
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "fmt"
 "os"
 "path/filepath"
 "reflect"
 "sort"
 "testing"
)

type fix41Resource struct{name string;data []byte}
func fix41String(s string)[]byte{
 var b bytes.Buffer
 binary.Write(&b,binary.LittleEndian,uint32(4))
 binary.Write(&b,binary.LittleEndian,uint32(len(s)))
 b.WriteString(s);for b.Len()%4!=0{b.WriteByte(0)}
 return b.Bytes()
}
func fix41Primitive(kind,value uint32)[]byte{
 b:=make([]byte,8);binary.LittleEndian.PutUint32(b,kind);binary.LittleEndian.PutUint32(b[4:],value);return b
}
func fix41Config(properties ...fix41Resource)[]byte{
 var b bytes.Buffer;b.WriteString("ECFG")
 binary.Write(&b,binary.LittleEndian,uint32(len(properties)))
 for _,v:=range properties{
  binary.Write(&b,binary.LittleEndian,uint32(len(v.name)));b.WriteString(v.name)
  binary.Write(&b,binary.LittleEndian,uint32(len(v.data)));b.Write(v.data)
 }
 return b.Bytes()
}
func fix41Main(major uint32)fix41Resource{
 if major<3{return fix41Resource{"engine.cfg",[]byte("[application]\nmain_scene=\"res://main.scn\"\n")}}
 return fix41Resource{"project.binary",fix41Config(fix41Resource{"application/run/main_scene",fix41String("res://main.tscn")})}
}
func fix41Pack(major,minor,format uint32,off int64,entries []fix41Resource)[]byte{
 u:=binary.LittleEndian;headerSize:=88;if format==2{headerSize=100};if format>=3{headerSize=104}
 h:=make([]byte,headerSize);copy(h,"GDPC");u.PutUint32(h[4:],format);u.PutUint32(h[8:],major);u.PutUint32(h[12:],minor)
 var dir,data bytes.Buffer
 names:=make([][]byte,len(entries));directoryLength:=0
 for i,v:=range entries{
  n:=[]byte("res://"+v.name);for len(n)%4!=0{n=append(n,0)};names[i]=n
  directoryLength+=4+len(n)+32;if format>=2{directoryLength+=4}
 }
 for i,v:=range entries{
  n:=names[i];binary.Write(&dir,u,uint32(len(n)));dir.Write(n)
  pos:=uint64(data.Len());if format<2{pos+=uint64(off)+uint64(headerSize+directoryLength)}
  binary.Write(&dir,u,pos);binary.Write(&dir,u,uint64(len(v.data)));m:=md5.Sum(v.data);dir.Write(m[:])
  if format>=2{binary.Write(&dir,u,uint32(0))}
  data.Write(v.data)
 }
 var pack []byte
 if format<2{
  u.PutUint32(h[84:],uint32(len(entries)));pack=append(append(h,dir.Bytes()...),data.Bytes()...)
 }else if format==2{
  u.PutUint32(h[20:],2);u.PutUint64(h[24:],uint64(headerSize+dir.Len()));u.PutUint32(h[96:],uint32(len(entries)))
  pack=append(append(h,dir.Bytes()...),data.Bytes()...)
 }else{
  u.PutUint32(h[20:],2);u.PutUint64(h[24:],uint64(headerSize));u.PutUint64(h[32:],uint64(headerSize+data.Len()))
  var count [4]byte;u.PutUint32(count[:],uint32(len(entries)))
  pack=append(append(append(h,data.Bytes()...),count[:]...),dir.Bytes()...)
 }
 if off==0{return pack}
 prefix:=bytes.Repeat([]byte{0x31},int(off));tail:=make([]byte,12);u.PutUint64(tail,uint64(len(pack)));copy(tail[8:],"GDPC")
 return append(append(prefix,pack...),tail...)
}
func TestGodotFix41CaseSensitivePathsAllNineteenFamilies(t *testing.T){
 families:=0
 for major:=uint32(1);major<=4;major++{
  max:=uint32(1);if major==3{max=6};if major==4{max=7}
  for minor:=uint32(0);minor<=max;minor++{
   families++
   format:=uint32(0);if major==3{format=1};if major==4{format=2;if minor>=5{format=3};if minor==7{format=4}}
   t.Run(fmt.Sprintf("%d.%d",major,minor),func(t *testing.T){
    for _,off:=range []int64{0,4096}{
     good:=[]fix41Resource{fix41Main(major),{"Dialogue.txt",[]byte("Thank you for your help.")},{"dialogue.txt",[]byte("Continue please")}}
     p:=filepath.Join(t.TempDir(),"Game.pck")
     raw:=fix41Pack(major,minor,format,off,good)
     if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
     if e:=godotPackContract(p,off);e!=nil{t.Fatal("case-distinct resource rejected",e)}
     d:=godotDetection{PackPath:p,PackOffset:off,PackFormat:format,Version:fmt.Sprintf("%d.%d.0",major,minor)}
     plan,e:=godotPrepareScan(d,hash(raw));if e!=nil{t.Fatal(e)}
     sort.Strings(plan.Sources)
     if !reflect.DeepEqual(plan.Sources,[]string{"Continue please","Thank you for your help."}){t.Fatal(plan)}
     if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,raw){t.Fatal("original modified",e)}
     for _,name:=range []string{"Dialogue.txt","IA_GODOT_BRIDGE/bridge.gd","Override.CFG","../escape.txt","sub/../escape.txt","GodotSharp.dll","code.cs.remap"}{
      bad:=append(append([]fix41Resource{},good...),fix41Resource{name,[]byte("fixture")})
      if e=os.WriteFile(p,fix41Pack(major,minor,format,off,bad),0600);e!=nil{t.Fatal(e)}
      if e=godotPackContract(p,off);e==nil{t.Fatal("unsafe entry accepted",name)}
     }
    }
   })
  }
 }
 if families!=19{t.Fatal(families)}
}
func TestGodotFix41PassiveDotnetMetadataAndRuntimeGuards(t *testing.T){
 main:=fix41Resource{"application/run/main_scene",fix41String("res://main.tscn")}
 accepted:=[]fix41Resource{main,{"dotnet/project/assembly_name",fix41String("Authored QA Game")},{"dotnet/project/solution_directory",fix41String("")},{"dotnet/project/assembly_reload_attempts",fix41Primitive(2,3)},{"application/config/disable_project_settings_override",fix41Primitive(1,0)}}
 if e:=godotProjectBinaryContract(fix41Config(accepted...));e!=nil{t.Fatal(e)}
 for _,v:=range []fix41Resource{
  {"dotnet/runtime/custom",fix41String("unknown")},
  {"dotnet/project/assembly_name",fix41Primitive(17,0)},
  {"dotnet/project/assembly_name",fix41String("../other")},
  {"autoload/IAGodotBridge",fix41String("res://other.gd")},
  {"autoload_prepend/IAGodotBridge",fix41String("res://other.gd")},
  {"autoload/Other",fix41String("res://ia_godot_bridge/bridge.gd")},
  {"application/config/features",fix41String("C#")},
  {"_custom_features",fix41String("dotnet")},
  {"application/config/disable_project_settings_override",fix41Primitive(1,1)},
 }{
  if e:=godotProjectBinaryContract(fix41Config(main,v));e==nil{t.Fatal("unsupported configuration accepted",v.name)}
 }
 raw:=fix41Pack(4,7,4,4096,[]fix41Resource{{"project.binary",fix41Config(accepted...)},{"dialogue.txt",[]byte("Continue please")}})
 p:=filepath.Join(t.TempDir(),"Game.exe");if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 if e:=godotPackContract(p,4096);e!=nil{t.Fatal("embedded passive metadata",e)}
 plan,e:=godotPrepareScan(godotDetection{PackPath:p,PackOffset:4096},hash(raw));if e!=nil||!reflect.DeepEqual(plan.Sources,[]string{"Continue please"}){t.Fatal(plan,e)}
}
func TestGodotFix41NineteenSupplementaryPacks(t *testing.T){
 root:=t.TempDir();main:=filepath.Join(root,"Game.pck")
 raw:=fix41Pack(3,6,1,0,[]fix41Resource{fix41Main(3),{"dialogue.txt",[]byte("Continue please")}})
 if e:=os.WriteFile(main,raw,0600);e!=nil{t.Fatal(e)}
 originals:=map[string][]byte{main:raw}
 for i:=1;i<=19;i++{
  p:=filepath.Join(root,fmt.Sprintf("%d.pck",i*100))
  content:=fix41Pack(3,uint32(i%7),1,0,[]fix41Resource{{"Dialogue.txt",[]byte("Thank you for your help.")},{"dialogue.txt",[]byte("Next scene")}})
  if e:=os.WriteFile(p,content,0600);e!=nil{t.Fatal(e)}
  originals[p]=content
 }
 d:=godotDetection{Root:root,PackPath:main,PackFormat:1,Version:"3.6.2"}
 var e error;d.Extras,e=godotAdditionalPacks(d);if e!=nil||len(d.Extras)!=19{t.Fatal(len(d.Extras),e)}
 plan,e:=godotPrepareScan(d,hash(raw));if e!=nil{t.Fatal(e)}
 sort.Strings(plan.Sources)
 if !reflect.DeepEqual(plan.Sources,[]string{"Continue please","Next scene","Thank you for your help."}){t.Fatal(plan)}
 for p,want:=range originals{if got,e:=os.ReadFile(p);e!=nil||!bytes.Equal(got,want){t.Fatal("pack modified",e)}}
 bad:=filepath.Join(root,"2000.pck")
 for _,data:=range [][]byte{
  fix41Pack(4,0,2,0,[]fix41Resource{{"dialogue.txt",[]byte("Continue please")}}),
  fix41Pack(3,6,1,0,[]fix41Resource{{"IA_GODOT_BRIDGE/bridge.gd",[]byte("foreign")}}),
 }{
  if e=os.WriteFile(bad,data,0600);e!=nil{t.Fatal(e)}
  if _,e=godotAdditionalPacks(d);e==nil{t.Fatal("unsupported supplemental pack accepted")}
 }
 for _,tc:=range []struct{main,extra godotDetection;want bool}{
  {godotDetection{Version:"4.7.2",PackFormat:4},godotDetection{Version:"4.2.2",PackFormat:2},true},
  {godotDetection{Version:"4.7.2",PackFormat:4},godotDetection{Version:"4.6.3",PackFormat:3},true},
  {godotDetection{Version:"4.3.0",PackFormat:2},godotDetection{Version:"4.7.2",PackFormat:4},false},
  {godotDetection{Version:"3.2.3",PackFormat:1},godotDetection{Version:"3.6.2",PackFormat:1},false},
  {godotDetection{Version:"2.1.6",PackFormat:0},godotDetection{Version:"2.0.0",PackFormat:0},true},
  {godotDetection{Version:"2.1.6",PackFormat:0},godotDetection{Version:"1.1.0",PackFormat:0},false},
 }{if godotAdditionalCompatible(tc.main,tc.extra)!=tc.want{t.Fatal(tc)}}
}
