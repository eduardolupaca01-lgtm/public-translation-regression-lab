package main
import("testing";"reflect";"os";"debug/pe")

func TestGodotFix51DialogueParts(t *testing.T){
 for _,tc:=range []struct{raw string; want []string}{
  {"[GUIDE]\r\nFollow the road.",[]string{"Follow the road."}},
  {"<<[i]Take it easy.[/i] We can do this.>>",[]string{"Take it easy.","We can do this."}},
  {"Wow!! This is surprising!",[]string{"Wow!! This is surprising!"}},
  {"Go to [url=https://example.org]this page[/url]",nil},
  {"[INTERNAL_ID]\nThis is an ID.",nil},
  {"<<broken <code>>",nil},
 }{if got:=godotPrepareParts(tc.raw);!reflect.DeepEqual(got,tc.want){t.Fatalf("%q: %#v, want %#v",tc.raw,got,tc.want)}}
}
func TestGodotFix51PE32RealOptional(t *testing.T){
 path:=os.Getenv("GODOT51_TEST_PE32")
 if path=="" {t.Skip("optional private local test")}
 f,e:=os.Open(path);if e!=nil{t.Fatal(e)};defer f.Close()
 p,e:=pe.NewFile(f);if e!=nil{t.Fatal(e)};defer p.Close()
 d,found,e:=godotEmbedded(f);if e!=nil||!found{t.Fatal(d,found,e)}
 d.Kind="embedded-pck"
 if !godotModernPE32(d,f,p){t.Fatal("verified PE32 rejected")}
 d.PackOffset+=4096
 if godotModernPE32(d,f,p){t.Fatal("mismatched pack accepted")}
}

func TestGodotFix51PE32Structure(t *testing.T){
 f,e:=os.CreateTemp(t.TempDir(),"pe32");if e!=nil{t.Fatal(e)};defer f.Close()
 if e=f.Truncate(0x200000);e!=nil{t.Fatal(e)}
 h:=&pe.OptionalHeader32{Magic:0x10b,AddressOfEntryPoint:0x1010,SizeOfImage:0x4000,SizeOfHeaders:0x400,SectionAlignment:0x1000,FileAlignment:0x200,Subsystem:pe.IMAGE_SUBSYSTEM_WINDOWS_GUI}
 p:=&pe.File{FileHeader:pe.FileHeader{Machine:pe.IMAGE_FILE_MACHINE_I386,Characteristics:pe.IMAGE_FILE_EXECUTABLE_IMAGE},OptionalHeader:h,
 Sections:[]*pe.Section{
  {SectionHeader:pe.SectionHeader{Name:".text",VirtualAddress:0x1000,VirtualSize:0x700,Offset:0x400,Size:0x800,Characteristics:0x60000020}},
  {SectionHeader:pe.SectionHeader{Name:"pck",VirtualAddress:0x3000,VirtualSize:8,Offset:0x1000,Size:0x1ff000,Characteristics:0x40000040}},
 }}
 d:=godotDetection{Kind:"embedded-pck",Version:"4.3.0",PackFormat:2,PackOffset:0x1000}
 if !godotModernPE32(d,f,p){t.Fatal("valid x86 export rejected")}
 d.PackOffset++;if !godotModernPE32(d,f,p){t.Fatal("valid aligned section offset rejected")}
 d.PackOffset=0x1010;if godotModernPE32(d,f,p){t.Fatal("unrelated PCK accepted")}
 d.PackOffset=0x1000;p.Sections[1].Characteristics|=0x20000000;if godotModernPE32(d,f,p){t.Fatal("executable pack accepted")}
 p.Sections[1].Characteristics=0x40000040
 p.Characteristics|=pe.IMAGE_FILE_DLL;if godotModernPE32(d,f,p){t.Fatal("DLL accepted")}
 p.Characteristics=pe.IMAGE_FILE_EXECUTABLE_IMAGE
 p.Sections[1].Size+=1;if godotModernPE32(d,f,p){t.Fatal("truncated raw section accepted")}
}

func TestGodotFix51TypedGameFormats(t *testing.T){
 var got []string
 add:=func(s string){got=append(got,s)}
 timeline:="[signal arg=\"not prose\"]\n# comment\nGuide (neutral): Please follow me.[pause=0.5]\n- Go to town [if {flag}]\ndo x = 1\n"
 if !godot51Timeline("res://Dialogic/timelines/neutral.dtl",[]byte(timeline),add)||!reflect.DeepEqual(got,[]string{"Please follow me.[pause=0.5]","Go to town"}){t.Fatal(got)}
 got=nil
 script:="var dialogos = [\n\"[GUIDE]\nWelcome to the village.\",\n\"Go to town.\",\n]\nfunc show():\n  box.bbcode_text = dialogos_atual[0]\n"
 if !godot51ScriptDialogue("res://scene.gd",[]byte(script),add)||!reflect.DeepEqual(got,[]string{"[GUIDE]\nWelcome to the village.","Go to town."}){t.Fatal(got)}
 got=nil
 if godot51ScriptDialogue("res://unrelated.gd",[]byte("var dialogos = [\"no presentation proof\"]\n"),add)||len(got)!=0{t.Fatal("unbound array accepted")}
 parts:=godotPrepareParts("Wait here.[speed=0.2] [wave amp=25 freq=5]Follow me![/wave]")
 if !reflect.DeepEqual(parts,[]string{"Wait here.","Follow me!"}){t.Fatal(parts)}
 if godotPrepareParts("Read [wave unknown=1]this[/wave]")==nil{}else{t.Fatal("unrecognized effect accepted")}
}
