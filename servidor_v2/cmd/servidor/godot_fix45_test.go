package main

import (
 "bytes"
 "encoding/binary"
 "errors"
 "fmt"
 "os"
 "path/filepath"
 "reflect"
 "sort"
 "testing"
 "time"
)

func TestGodotFix45StoryINI(t *testing.T){
 raw:=[]byte("[Line1]\nText=\"[b][i]Next scene\"\nNarration=\"Continue please.\"\nImage=\"Internal art name\"\n[Line2]\nText=\"Open the gate.\"\n")
 got:=[]string{}
 if !godotPrepareExtract("Storyfiles/Chapter1EN.ini",raw,func(s string){got=append(got,godotPrepareParts(s)...)} )||!reflect.DeepEqual(got,[]string{"Next scene","Continue please.","Open the gate."}){t.Fatal(got)}
 for _,name:=range []string{"Storyfiles/Chapter1RU.ini","settingsEN.ini","Storyfiles/private.ini"}{
  if godotPrepareExtract(name,raw,func(s string){t.Fatal("foreign or private configuration accepted",name)}){t.Fatal(name)}
 }
 for _,source:=range []string{"[b]Next scene","[b][i]Next scene","[color=purple]Next scene"}{
  if got:=godotPrepareParts(source);!reflect.DeepEqual(got,[]string{"Next scene"}){t.Fatal(source,got)}
 }
 for _,source:=range []string{"[center]Next scene","[b]Next scene[/i]","[url=x]Next scene","[b]Hello %s"}{
  if got:=godotPrepareParts(source);len(got)>0{t.Fatal("unsafe format",source,got)}
 }
}

func TestGodotFix45VirtualPathsAndINIAllNineteen(t *testing.T){
 families:=0
 for major:=uint32(1);major<=4;major++{
  max:=uint32(1);if major==3{max=6};if major==4{max=7}
  for minor:=uint32(0);minor<=max;minor++{
   families++
   format:=uint32(0);if major==3{format=1};if major==4{format=2;if minor>=5{format=3};if minor==7{format=4}}
   t.Run(fmt.Sprintf("%d.%d",major,minor),func(t *testing.T){
    for _,off:=range []int64{0,4096}{
     entries:=[]fix41Resource{fix41Main(major),{"Storyfiles//./Chapter1EN.ini",[]byte("[1]\nText=\"[b][i]Next scene\"\n")},{"dialogues\\intro.txt",[]byte("Continue please.")}}
     p:=filepath.Join(t.TempDir(),"Game.pck");raw:=fix41Pack(major,minor,format,off,entries)
     if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
     d:=godotDetection{PackPath:p,PackOffset:off,PackFormat:format,Version:fmt.Sprintf("%d.%d.0",major,minor)}
     plan,e:=godotPrepareScan(d,hash(raw));if e!=nil{t.Fatal(e)}
     sort.Strings(plan.Sources);if !reflect.DeepEqual(plan.Sources,[]string{"Continue please.","Next scene"}){t.Fatal(plan)}
     if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,raw){t.Fatal("original modified",e)}
     for _,name:=range []string{"dialogues/intro.txt","dialogues/../outside.txt","./IA_GODOT_BRIDGE/bridge.gd","./Override.CFG","C:\\outside.txt","../outside.txt"}{
      bad:=append(append([]fix41Resource{},entries...),fix41Resource{name,[]byte("fixture")})
      if e=os.WriteFile(p,fix41Pack(major,minor,format,off,bad),0600);e!=nil{t.Fatal(e)}
      if e=godotPackContract(p,off);e==nil{t.Fatal("unsafe or normalized duplicate accepted",name)}
     }
    }
   })
  }
 }
 if families!=19{t.Fatal(families)}
}

func fix45DLL()[]byte{
 // Structurally valid authored PE metadata, not executable test code.
 b:=make([]byte,0x400);u:=binary.LittleEndian
 copy(b,"MZ");u.PutUint32(b[0x3c:],0x80);copy(b[0x80:],"PE\x00\x00")
 u.PutUint16(b[0x84:],0x8664);u.PutUint16(b[0x86:],1);u.PutUint16(b[0x94:],0xf0);u.PutUint16(b[0x96:],0x2002)
 o:=b[0x98:];u.PutUint16(o,0x20b);u.PutUint64(o[24:],0x180000000);u.PutUint32(o[32:],0x1000);u.PutUint32(o[36:],0x200)
 u.PutUint32(o[56:],0x2000);u.PutUint32(o[60:],0x200);u.PutUint32(o[108:],16);u.PutUint32(o[112:],0x1000);u.PutUint32(o[116:],0x100)
 sec:=b[0x188:];copy(sec,".rdata");u.PutUint32(sec[8:],0x200);u.PutUint32(sec[12:],0x1000);u.PutUint32(sec[16:],0x200);u.PutUint32(sec[20:],0x200)
 d:=b[0x200:];u.PutUint32(d[20:],1);u.PutUint32(d[24:],1);u.PutUint32(d[28:],0x1040);u.PutUint32(d[32:],0x1044);u.PutUint32(d[36:],0x1048);u.PutUint32(d[0x40:],0x1100);u.PutUint32(d[0x44:],0x1060);copy(d[0x60:],"gozen_library_init\x00")
 return b
}
func TestGodotFix45GoZenOriginalExtensionContract(t *testing.T){
 root:=t.TempDir();p:=filepath.Join(root,"Game.pck");dll:=filepath.Join(root,godotGoZenDLL)
 descriptor:=[]byte("[configuration]\nentry_symbol=\"gozen_library_init\"\ncompatibility_minimum=\"4.3\"\n[libraries]\nwindows.release.x86_64=\"res://addons/gde_gozen/bin/"+godotGoZenDLL+"\"\n")
 if !godotGoZenDescriptor(descriptor){t.Fatal("valid descriptor rejected")}
 good:=[]fix41Resource{fix41Main(4),{godotGoZenPath,descriptor},{".godot/extension_list.cfg",[]byte("res://"+godotGoZenPath+"\n")}}
 raw:=fix41Pack(4,6,3,0,good)
 if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 if e:=godotPackContract(p,0);e==nil{t.Fatal("missing library accepted")}
 binaryFixture:=fix45DLL()
 if e:=os.WriteFile(dll,binaryFixture,0600);e!=nil{t.Fatal(e)}
 if !godotGoZenLibrary(dll){t.Fatal("structural x64 export fixture rejected")}
 if e:=godotPackContract(p,0);e!=nil{t.Fatal(e)}
 for _,bad:=range [][]fix41Resource{
  {fix41Main(4),{godotGoZenPath,[]byte("[configuration]\nentry_symbol=\"foreign\"")},{".godot/extension_list.cfg",[]byte("res://"+godotGoZenPath+"\n")}},
  {fix41Main(4),{godotGoZenPath,descriptor},{".godot/extension_list.cfg",[]byte("res://"+godotGoZenPath+"\nres://foreign.gdextension\n")}},
  append(append([]fix41Resource{},good...),fix41Resource{"foreign.gdextension",descriptor}),
 }{
  if e:=os.WriteFile(p,fix41Pack(4,6,3,0,bad),0600);e!=nil{t.Fatal(e)}
  if e:=godotPackContract(p,0);e==nil{t.Fatal("unverified extension accepted")}
 }
 if after,e:=os.ReadFile(dll);e!=nil||!bytes.Equal(after,binaryFixture){t.Fatal("DLL modified",e)}
}
func TestGodotFix45PublishRetry(t *testing.T){
 root:=t.TempDir();src:=filepath.Join(root,"stage");dst:=filepath.Join(root,"published")
 if e:=os.Mkdir(src,0700);e!=nil{t.Fatal(e)}
 attempts,pauses:=0,0;transient:=errors.New("simulated Windows sharing violation")
 if e:=godotPublishRenameWith(src,dst,func(a,b string)error{attempts++;if attempts<3{return transient};return os.Rename(a,b)},func(e error)bool{return e==transient},func(time.Duration){pauses++});e!=nil||attempts!=3||pauses!=2{t.Fatal(e,attempts,pauses)}
 if e:=godotPublishRenameWith(src,dst,func(a,b string)error{t.Fatal("existing destination touched");return nil},func(error)bool{return true},func(time.Duration){});e==nil{t.Fatal("existing destination accepted")}
}
