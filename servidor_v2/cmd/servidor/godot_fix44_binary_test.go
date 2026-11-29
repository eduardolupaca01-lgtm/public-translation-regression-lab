package main

import (
 "bytes"
 "encoding/binary"
 "fmt"
 "reflect"
 "testing"
)

func fix44U32(b *bytes.Buffer,n uint32){binary.Write(b,binary.LittleEndian,n)}
func fix44U64(b *bytes.Buffer,n uint64){binary.Write(b,binary.LittleEndian,n)}
func fix44String(b *bytes.Buffer,s string){fix44U32(b,uint32(len(s)+1));b.WriteString(s);b.WriteByte(0)}
func fix44Value(b *bytes.Buffer,s string){fix44U32(b,5);fix44String(b,s)}
func fix44Resource(major,minor,format uint32,scene bool)[]byte{
 var b bytes.Buffer;b.WriteString("RSRC")
 for _,v:=range []uint32{0,0,major,minor,format}{fix44U32(&b,v)}
 class:="Resource";names:=[]string{"dialog","script/source","description"}
 if scene{class="PackedScene";names=[]string{"_bundled"}}
 fix44String(&b,class);fix44U64(&b,0)
 if major==4{fix44U32(&b,3);fix44U64(&b,0);b.Write(make([]byte,44))}else{b.Write(make([]byte,56))}
 fix44U32(&b,uint32(len(names)));for _,name:=range names{fix44String(&b,name)}
 fix44U32(&b,0);fix44U32(&b,1);fix44String(&b,"local://1")
 offset:=b.Len()+8;fix44U64(&b,uint64(offset));fix44String(&b,class)
 if !scene{
  fix44U32(&b,3)
  fix44U32(&b,0);fix44U32(&b,30);fix44U32(&b,2);fix44Value(&b,"Open the blue gate.");fix44Value(&b,"Gain 25% more points.")
  fix44U32(&b,1);fix44Value(&b,"Do not read this script property.")
  fix44U32(&b,2);fix44Value(&b,"Press [Space] to continue.")
 }else{
  fix44U32(&b,1);fix44U32(&b,0);fix44U32(&b,26);fix44U32(&b,4)
  fix44Value(&b,"names");fix44U32(&b,34);fix44U32(&b,3);for _,name:=range []string{"Label","text","script/source"}{fix44String(&b,name)}
  fix44Value(&b,"variants");fix44U32(&b,30);fix44U32(&b,2);fix44Value(&b,"Open the blue gate.");fix44Value(&b,"Do not read this script property.")
  fix44Value(&b,"node_count");fix44U32(&b,3);fix44U32(&b,1)
  fix44Value(&b,"nodes");fix44U32(&b,32);nodes:=[]uint32{0xffffffff,0xffffffff,0,0,0xffffffff,2,1,0,2,1,0};fix44U32(&b,uint32(len(nodes)));for _,v:=range nodes{fix44U32(&b,v)}
 }
 b.WriteString("RSRC");return b.Bytes()
}
func TestGodotFix44BinaryDisplayAllNineteenFamilies(t *testing.T){
 families:=0
 for major:=uint32(1);major<=4;major++{
  max:=uint32(1);if major==3{max=6};if major==4{max=7}
  for minor:=uint32(0);minor<=max;minor++{
   families++
   format:=major-1;if major==3{format=3};if major==4{format=6}
   t.Run(fmt.Sprintf("%d.%d",major,minor),func(t *testing.T){
    for _,scene:=range []bool{false,true}{
     raw:=fix44Resource(major,minor,format,scene)
     got,ok:=godotReadBinaryDisplay(raw);want:=[]string{"Open the blue gate."}
     if !scene{want=append(want,"Gain 25% more points.","Press [Space] to continue.")}
     if !ok||!reflect.DeepEqual(got,want){t.Fatal(got,ok)}
     if partial,ok:=godotReadBinaryDisplay(raw[:len(raw)-1]);ok||len(partial)>0{t.Fatal("truncated data accepted")}
    }
   })
  }
 }
 if families!=19{t.Fatal(families)}
}
func TestGodotFix44ImportedDialogueAndFormats(t *testing.T){
 source:=[]byte("[gd_resource type=\"Resource\" script_class=\"DialogueResource\" format=3]\n[ext_resource type=\"Script\" path=\"res://addons/dialogue_manager/dialogue_resource.gd\" id=\"1\"]\n[resource]\nlines = {\n\"1\": {\n&\"id\": \"internal_identifier\",\n&\"text\": \"Open the blue gate.\",\n&\"type\": \"dialogue\"\n}\n}\n")
 got:=[]string{}
 if !godotPrepareExtract("intro.tres",source,func(s string){got=append(got,s)})||!reflect.DeepEqual(got,[]string{"Open the blue gate."}){t.Fatal(got)}
 for _,tc:=range []struct{source string;want []string}{
  {"Press [Space] to continue.",[]string{"Press","to continue."}},
  {"[color=purple]Gain 25% more points.[/color]",[]string{"Gain 25% more points."}},
  {"Complete 3/3.",[]string{"Complete 3/3."}},
 }{if got:=godotPrepareParts(tc.source);!reflect.DeepEqual(got,tc.want){t.Fatal(tc.source,got)}}
 for _,source:=range []string{"Hello %s","[url=x]Click[/url]","Open res://script.gd","50%name"}{if got:=godotPrepareParts(source);len(got)>0{t.Fatal("unsafe source",source,got)}}
}
