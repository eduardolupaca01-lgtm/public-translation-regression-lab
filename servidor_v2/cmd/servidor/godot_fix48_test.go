package main

import (
 "bytes"
 "encoding/binary"
 "os"
 "path/filepath"
 "strings"
 "testing"
)

// Authored fixture: feature selectors used by MediaVideo distribution.
// No commercial game, native code, or external resource is shipped here.
const fix48MediaName="addons/media_video/media_video.gdextension"
const fix48MediaSymbol="media_video_library_init"
func fix48MediaDescriptor() string {
 return "[configuration]\r\nentry_symbol = \""+fix48MediaSymbol+"\"\r\ncompatibility_minimum = \"4.3\"\r\nreloadable = false\r\n[libraries]\r\n"+
 "windows.x86_64 = \"res://fixture/bin/"+godotMediaVideoDLL+"\"\r\n"+
 "linux.x86_64 = \"res://fixture/bin/libmediavideo.linux.template_release.x86_64.so\"\r\n"+
 "linux.arm64 = \"res://fixture/bin/libmediavideo.linux.template_release.arm64.so\"\r\n"+
 "macos = \"res://fixture/bin/libmediavideo.macos.template_release.universal.dylib\"\r\n"+
 "android.arm64 = \"res://fixture/bin/libmediavideo.android.template_release.arm64.so\"\r\n"+
 "android.x86_64 = \"res://fixture/bin/libmediavideo.android.template_release.x86_64.so\"\r\n"+
 "ios = \"res://fixture/bin/libmediavideo.ios.template_release.arm64.dylib\"\r\n"
}

func TestGodotFix48MediaVideoSelectors(t *testing.T){
 raw:=fix48MediaDescriptor()
 for _,version:=range []string{"4.3.0","4.4.1","4.5.0","4.6.2","4.7.1","4.7.2"}{
  dll,symbol,ok:=godotNativeDescriptor(fix48MediaName,[]byte(raw),version)
  if !ok||dll!=godotMediaVideoDLL||symbol!=fix48MediaSymbol{t.Fatal(version,dll,symbol,ok)}
 }
 if _,_,ok:=godotNativeDescriptor(fix48MediaName,[]byte(raw),"4.2.2");ok{t.Fatal("incompatible runtime admitted")}
 // The former strict syntax must still work.
 old:=fix46Descriptor("mediavideo_library_init",godotMediaVideoDLL)
 if _,_,ok:=godotNativeDescriptor("addons/mediavideo/mediavideo.gdextension",old,"4.7.1");!ok{t.Fatal("old MediaVideo syntax rejected")}
 winRelease:="windows.release.x86_64 = \"res://fixture/bin/"+godotMediaVideoDLL+"\"\n"
 for name,bad:=range map[string]string{
  "bare Windows":strings.Replace(raw,"windows.x86_64","windows",1),
  "incorrect DLL":strings.Replace(raw,godotMediaVideoDLL,"foreign.dll",1),
  "unknown symbol":strings.Replace(raw,fix48MediaSymbol,"media_video_other_init",1),
  "windows ambiguity after":raw+winRelease,
  "windows ambiguity before":strings.Replace(raw,"[libraries]\r\n","[libraries]\r\n"+winRelease,1),
  "unknown platform-only binary":strings.Replace(raw,"libmediavideo.macos.template_release.universal.dylib","libmediavideo.macos.other.dylib",1),
  "bad path":strings.Replace(raw,"res://fixture/bin/","res://../outside/",1),
  "missing windows":strings.Replace(raw,"windows.x86_64","windows.arm64",1),
  "duplicate key":raw+"windows.x86_64 = \"res://fixture/bin/"+godotMediaVideoDLL+"\"\n",
 }{t.Run(name,func(t *testing.T){if _,_,ok:=godotNativeDescriptor(fix48MediaName,[]byte(bad),"4.7.1");ok{t.Fatal("unsafe descriptor admitted")}})}
 if _,_,ok:=godotNativeDescriptor("addons/foreign/foreign.gdextension",[]byte(raw),"4.7.1");ok{t.Fatal("foreign descriptor alias admitted")}
}

func TestGodotFix48MediaVideoPackAndOwnership(t *testing.T){
 root:=t.TempDir()
 p:=filepath.Join(root,"Game.pck")
 dll:=filepath.Join(root,godotMediaVideoDLL)
 fixture:=fix46DLL(fix48MediaSymbol)
 entries:=[]fix41Resource{fix41Main(4),{fix48MediaName,[]byte(fix48MediaDescriptor())},{".godot/extension_list.cfg",[]byte("res://"+fix48MediaName+"\n")}}
 raw:=fix41Pack(4,7,4,0,entries)
 binary.LittleEndian.PutUint32(raw[16:],1)
 if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
 if e:=godotPackContract(p,0);e==nil||!strings.Contains(e.Error(),"DLL_NO_VERIFICADA"){t.Fatal("missing DLL not blocked",e)}
 if e:=os.WriteFile(dll,fixture,0600);e!=nil{t.Fatal(e)}
 symbols:=map[string]string{}
 if e:=godotPackInventoryNativeVisit(p,0,true,nil,symbols);e!=nil{t.Fatal(e)}
 if len(symbols)!=1||symbols[godotMediaVideoDLL]!=fix48MediaSymbol{t.Fatal(symbols)}
 if e:=godotPackInventory(p,0,false);e==nil{t.Fatal("extension in supplementary PCK admitted")}
 if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,raw){t.Fatal("PCK changed",e)}
 if after,e:=os.ReadFile(dll);e!=nil||!bytes.Equal(after,fixture){t.Fatal("DLL changed",e)}
 exe:=filepath.Join(root,"Game.exe")
 if e:=os.WriteFile(exe,[]byte("fixture launcher identity"),0600);e!=nil{t.Fatal(e)}
 d:=godotDetection{Kind:"external-pck",Root:root,Launcher:exe,PackPath:p,ExportReady:true,Native:[]string{dll},NativeSymbols:symbols}
 first,e:=godotTargetFor(d);if e!=nil||len(first.Native)!=1{t.Fatal(first,e)}
 changed:=append([]byte{},fixture...);changed[len(changed)-1]=1
 if e=os.WriteFile(dll,changed,0600);e!=nil{t.Fatal(e)}
 second,e:=godotTargetFor(d);if e!=nil||godotSameTarget(first,second){t.Fatal("changed library identity not detected",e)}
 if e=os.WriteFile(dll,fix46DLL("foreign_init"),0600);e!=nil{t.Fatal(e)}
 if e=godotPackContract(p,0);e==nil||!strings.Contains(e.Error(),"DLL_NO_VERIFICADA"){t.Fatal("wrong export not rejected",e)}
}
