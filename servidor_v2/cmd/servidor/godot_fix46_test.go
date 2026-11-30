package main

import (
 "bytes"
 "fmt"
 "os"
 "path/filepath"
 "reflect"
 "testing"
)

func TestGodotFix46VirtualNames(t *testing.T){
 for _,tc:=range []struct{raw,want string}{
  {"res://dialogues/Chapter: 1.json","dialogues/Chapter: 1.json"},
  {"res://art/Scene.tres::17","art/Scene.tres::17"},
  {"res://Folder//./Title: Main.txt","Folder/Title: Main.txt"},
  {"local://1","local://1"},
  {"local://sub//./resource.res","local://sub/resource.res"},
 }{
  got,e:=godotVirtualPath([]byte(tc.raw));if e!=nil||got!=tc.want{t.Fatal(tc,got,e)}
 }
 for _,raw:=range []string{"user://save.txt","http://host/file.txt","res://https://host/a.txt","res://C:/other.txt","res://C:other.txt","res://dir:evil/scene.txt","res://../outside.txt","local://../outside.txt","local://override.cfg","local://IA_GODOT_BRIDGE/bridge.gd","res://override.cfg:stream","res://project.binary:stream","res://foo.gdextension:stream","res://IA_GODOT_BRIDGE:stream","res://chapter:","chapter:1.json"}{
  if got,e:=godotVirtualPath([]byte(raw));e==nil{t.Fatal("unsafe virtual name accepted",raw,got)}
 }
}

func TestGodotFix46ReadOnlyVirtualNamesAllNineteen(t *testing.T){
 families:=0
 for major:=uint32(1);major<=4;major++{
  max:=uint32(1);if major==3{max=6};if major==4{max=7}
  for minor:=uint32(0);minor<=max;minor++{
   families++
   format:=uint32(0);if major==3{format=1};if major==4{format=2;if minor>=5{format=3};if minor==7{format=4}}
   t.Run(fmt.Sprintf("%d.%d",major,minor),func(t *testing.T){
    // fix41Pack adds the res:// prefix. A literal colon is inside
    // the virtual leaf; the scanner never writes it to the filesystem.
    for _,off:=range []int64{0,4096}{
     entries:=[]fix41Resource{fix41Main(major),{"dialogues/Chapter: 1.json",[]byte("{\"dialogue\":\"Continue please.\"}")}}
     p:=filepath.Join(t.TempDir(),"Game.pck");raw:=fix41Pack(major,minor,format,off,entries)
     if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
     d:=godotDetection{PackPath:p,PackOffset:off,PackFormat:format,Version:fmt.Sprintf("%d.%d.0",major,minor)}
     plan,e:=godotPrepareScan(d,hash(raw));if e!=nil||!reflect.DeepEqual(plan.Sources,[]string{"Continue please."}){t.Fatal(plan,e)}
     if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,raw){t.Fatal("original modified",e)}
     bad:=append(append([]fix41Resource{},entries...),fix41Resource{"override.cfg:stream",[]byte("foreign")})
     if e=os.WriteFile(p,fix41Pack(major,minor,format,off,bad),0600);e!=nil{t.Fatal(e)}
     if e=godotPackContract(p,off);e==nil{t.Fatal("reserved colon alias accepted")}
    }
   })
  }
 }
 if families!=19{t.Fatal(families)}
}

func fix46DLL(symbol string)[]byte{
 b:=fix45DLL()
 for i:=0x260;i<0x290;i++{b[i]=0}
 copy(b[0x260:],symbol+"\x00")
 return b
}
func fix46Descriptor(symbol,dll string)[]byte{
 return []byte("[configuration]\nentry_symbol = \""+symbol+"\"\ncompatibility_minimum = \"4.1\"\nreloadable = false\n[libraries]\nwindows.release.x86_64 = \"./windows/"+dll+"\"\n")
}
func TestGodotFix46SpineAndMediaVideoDescriptors(t *testing.T){
 // These are authored structural fixtures, not actual third-party DLLs.
 root:=t.TempDir();p:=filepath.Join(root,"Game.pck")
 spineName:="addons/spine/spine_godot_extension.gdextension"
 mediaName:="addons/mediavideo/mediavideo.gdextension"
 spine:=fix46Descriptor("spine_godot_library_init",godotSpineDLL)
 media:=fix46Descriptor("mediavideo_library_init",godotMediaVideoDLL)
 descriptors:=[]fix41Resource{{spineName,spine},{mediaName,media},{".godot/extension_list.cfg",[]byte("res://"+spineName+"\nres://"+mediaName+"\n")}}
 for _,version:=range []string{"4.1.4","4.2.2","4.3.0","4.4.1","4.5.1","4.6.2","4.7.2"}{
  if dll,entry,ok:=godotNativeDescriptor(spineName,spine,version);!ok||dll!=godotSpineDLL||entry!="spine_godot_library_init"{t.Fatal(version,dll,entry,ok)}
  if dll,entry,ok:=godotNativeDescriptor(mediaName,media,version);!ok||dll!=godotMediaVideoDLL||entry!="mediavideo_library_init"{t.Fatal(version,dll,entry,ok)}
 }
 if _,_,ok:=godotNativeDescriptor(spineName,spine,"4.0.4");ok{t.Fatal("incompatible runtime accepted")}
 for _,tc:=range []struct{dll,symbol string}{{godotSpineDLL,"spine_godot_library_init"},{godotMediaVideoDLL,"mediavideo_library_init"}}{
  if e:=os.WriteFile(filepath.Join(root,tc.dll),fix46DLL(tc.symbol),0600);e!=nil{t.Fatal(e)}
 }
 for _,tc:=range [][2]uint32{{1,2},{2,2},{3,2},{4,2},{5,3},{6,3},{7,4}}{
  minor,format:=tc[0],tc[1]
  entries:=append([]fix41Resource{fix41Main(4)},descriptors...)
  raw:=fix41Pack(4,minor,format,0,entries)
  if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
  native:=map[string]string{}
  if e:=godotPackInventoryNativeVisit(p,0,true,nil,native);e!=nil{t.Fatal(minor,e)}
  if !reflect.DeepEqual(native,map[string]string{godotSpineDLL:"spine_godot_library_init",godotMediaVideoDLL:"mediavideo_library_init"}){t.Fatal(native)}
  if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,raw){t.Fatal("original pack modified",e)}
  if e:=godotPackInventory(p,0,false);e==nil{t.Fatal("native extension in supplementary pack accepted")}
 }
 for _,bad:=range [][]fix41Resource{
  {{spineName,spine},{".godot/extension_list.cfg",[]byte("res://foreign.gdextension\n")}},
  {{spineName,bytes.Replace(spine,[]byte("spine_godot_library_init"),[]byte("unknown_init"),1)},{".godot/extension_list.cfg",[]byte("res://"+spineName+"\n")}},
  {{spineName,bytes.Replace(spine,[]byte("./windows/"),[]byte("../"),1)},{".godot/extension_list.cfg",[]byte("res://"+spineName+"\n")}},
  {{spineName,append(append([]byte{},spine...),[]byte("windows.release = \"./"+godotSpineDLL+"\"\n")...)},{".godot/extension_list.cfg",[]byte("res://"+spineName+"\n")}},
 }{
  if e:=os.WriteFile(p,fix41Pack(4,6,3,0,append([]fix41Resource{fix41Main(4)},bad...)),0600);e!=nil{t.Fatal(e)}
  if e:=godotPackContract(p,0);e==nil{t.Fatal("unsafe native descriptor/list accepted")}
 }
 // Verify the ownership receipt binds the exact original DLL bytes.
 raw:=fix41Pack(4,6,3,0,append([]fix41Resource{fix41Main(4)},descriptors...))
 if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 exe:=filepath.Join(root,"Game.exe");if e:=os.WriteFile(exe,[]byte("authored launcher identity"),0600);e!=nil{t.Fatal(e)}
 symbols:=map[string]string{}
 if e:=godotPackInventoryNativeVisit(p,0,true,nil,symbols);e!=nil{t.Fatal(e)}
 d:=godotDetection{Kind:"external-pck",Root:root,Launcher:exe,PackPath:p,ExportReady:true,Native:[]string{filepath.Join(root,godotSpineDLL),filepath.Join(root,godotMediaVideoDLL)},NativeSymbols:symbols}
 first,e:=godotTargetFor(d);if e!=nil||len(first.Native)!=2{t.Fatal(first,e)}
 changed:=fix46DLL("mediavideo_library_init");changed[len(changed)-1]=1
 if e=os.WriteFile(filepath.Join(root,godotMediaVideoDLL),changed,0600);e!=nil{t.Fatal(e)}
 second,e:=godotTargetFor(d);if e!=nil||godotSameTarget(first,second){t.Fatal("changed original library identity not detected",e)}
 if e=os.WriteFile(filepath.Join(root,godotMediaVideoDLL),fix46DLL("different_init"),0600);e!=nil{t.Fatal(e)}
 if e=godotPackContract(p,0);e==nil{t.Fatal("mismatched exported entry symbol accepted")}
 if e=os.Remove(filepath.Join(root,godotMediaVideoDLL));e!=nil{t.Fatal(e)}
 if e=godotPackContract(p,0);e==nil{t.Fatal("missing DLL accepted")}
}
