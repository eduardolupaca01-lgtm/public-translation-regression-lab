package main

import (
 "bytes"
 "fmt"
 "os"
 "path/filepath"
 "reflect"
 "strings"
 "testing"
)

func TestGodotFix47SteamAndSpine(t *testing.T){
 root:=t.TempDir();p:=filepath.Join(root,"Game.pck")
 steamName:="addons/godotsteam/godotsteam.gdextension"
 spineName:="addons/spine/spine_godot_extension.gdextension"
 steam:=[]byte("[configuration]\nentry_symbol=\"godotsteam_init\"\ncompatibility_minimum=\"4.4\"\n[libraries]\nwindows.release.x86_64=\"res://addons/godotsteam/win64/"+godotSteamDLL+"\"\n[dependencies]\nwindows.x86_64 = {\n\"res://addons/godotsteam/win64/steam_api64.dll\": \"\"\n}\n")
 spine:=fix46Descriptor("spine_godot_library_init",godotSpineDLL)
 for _,v:=range []string{"4.4.1","4.5.0","4.6.0","4.7.0"}{
  dll,symbol,ok:=godotNativeDescriptor(steamName,steam,v)
  if !ok||dll!=godotSteamDLL||symbol!="godotsteam_init"{t.Fatal(v,dll,symbol,ok)}
 }
 if _,_,ok:=godotNativeDescriptor(steamName,steam,"4.3.0");ok{t.Fatal("incompatible version admitted")}
 for _,v:=range []struct{file,symbol string}{{godotSteamDLL,"godotsteam_init"},{godotSteamAPIDLL,godotSteamAPIEntry},{godotSpineDLL,"spine_godot_library_init"}}{
  if e:=os.WriteFile(filepath.Join(root,v.file),fix46DLL(v.symbol),0600);e!=nil{t.Fatal(e)}
 }
 for _,v:=range [][2]uint32{{4,2},{5,3},{6,3},{7,4}}{
  raw:=fix41Pack(4,v[0],v[1],0,[]fix41Resource{fix41Main(4),{steamName,steam},{spineName,spine},{".godot/extension_list.cfg",[]byte("res://"+steamName+"\nres://"+spineName+"\n")}})
  if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
  found:=map[string]string{}
  if e:=godotPackInventoryNativeVisit(p,0,true,nil,found);e!=nil{t.Fatal(v,e)}
  if !reflect.DeepEqual(found,map[string]string{godotSteamDLL:"godotsteam_init",godotSteamAPIDLL:godotSteamAPIEntry,godotSpineDLL:"spine_godot_library_init"}){t.Fatal(found)}
  if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,raw){t.Fatal("pack modified",e)}
 }
 for _,bad:=range []string{
  strings.Replace(string(steam),"steam_api64.dll","unknown.dll",1),
  strings.Replace(string(steam),"\"\"","\"../outside\"",1),
  strings.Replace(string(steam),"godotsteam_init","foreign_init",1),
 }{if _,_,ok:=godotNativeDescriptor(steamName,[]byte(bad),"4.7.0");ok{t.Fatal("unsupported dependency admitted")}}
 if e:=os.Remove(filepath.Join(root,godotSteamAPIDLL));e!=nil{t.Fatal(e)}
 if e:=godotPackContract(p,0);e==nil||!strings.Contains(e.Error(),"STEAM_API64"){t.Fatal("missing dependency not detected",e)}
}

func TestGodotFix47VirtualPathDiagnostic(t *testing.T){
 good,e:=godotVirtualPath([]byte("res://Chapter: 1/choice.json"))
 if e!=nil||good!="Chapter: 1/choice.json"{t.Fatal(good,e)}
 for _,s:=range []string{"res://C:drive/path.txt","res://dir:evil/path.txt","res://https://host/path","res://IA_GODOT_BRIDGE: 1/bridge.gd","user://save.dat"}{
  if _,e:=godotVirtualPath([]byte(s));e==nil{t.Fatal("unsafe path admitted",s)}
 }
 e=godotPackPathDiagnostic([]byte("user://save.dat"),8,godotErr("PCK_RUTA_INVALIDA_ESQUEMA"))
 if !strings.Contains(e.Error(),"entrada_pck=9")||!strings.Contains(e.Error(),"user://save.dat"){t.Fatal(e)}
}

func TestGodotFix47ExpandedChoiceFieldsAllNineteen(t *testing.T){
 families:=0
 for major:=uint32(1);major<=4;major++{
  max:=uint32(1);if major==3{max=6};if major==4{max=7}
  for minor:=uint32(0);minor<=max;minor++{
   families++
   format:=uint32(0);if major==3{format=1};if major==4{format=2;if minor>=5{format=3};if minor==7{format=4}}
   t.Run(fmt.Sprintf("%d.%d",major,minor),func(t *testing.T){
    raw:=fix41Pack(major,minor,format,0,[]fix41Resource{fix41Main(major),{"dialogues/choices.json",[]byte("{\"options\":[{\"option_text\":\"SURVIVOR\",\"id\":\"internal_id\"},{\"choice_label\":\"Builder\"}],\"reply_text\":\"Continue please.\"}")}})
    p:=filepath.Join(t.TempDir(),"Game.pck");if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
    plan,e:=godotPrepareScan(godotDetection{PackPath:p,PackFormat:format,Version:fmt.Sprintf("%d.%d.0",major,minor)},hash(raw))
    if e!=nil||!reflect.DeepEqual(plan.Sources,[]string{"SURVIVOR","Builder","Continue please."}){t.Fatal(plan,e)}
    if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,raw){t.Fatal("original modified",e)}
   })
  }
 }
 if families!=19{t.Fatal(families)}
}
