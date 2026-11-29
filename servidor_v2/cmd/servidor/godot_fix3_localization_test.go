package main

import (
 "bytes"
 "encoding/binary"
 "os"
 "path/filepath"
 "reflect"
 "sort"
 "testing"
)

// Authored miniature RSRC native layout. No bytes from a user's game.
func fix3Catalogue(t *testing.T,locale string,script bool)[]byte{
 t.Helper()
 var b bytes.Buffer
 u:=binary.LittleEndian
 n:=func(v uint32){binary.Write(&b,u,v)}
 s:=func(v string){n(uint32(len(v)+1));b.WriteString(v);b.WriteByte(0)}
 b.WriteString("RSRC")
 for _,v:=range []uint32{0,0,4,7,6}{n(v)}
 s("OptimizedTranslation");binary.Write(&b,u,uint64(0));n(3);binary.Write(&b,u,uint64(1));b.Write(make([]byte,44))
 fields:=[]string{"locale","hash_table","bucket_table","strings","script"}
 n(uint32(len(fields)));for _,v:=range fields{s(v)}
 n(0);n(1);s("local://native");binary.Write(&b,u,uint64(b.Len()+8))
 s("OptimizedTranslation")
 if locale!=""{n(5);n(0);n(5);s(locale)}else{n(4)}
 n(1);n(32);n(2);n(0);n(0xffffffff)
 first:=[]byte("Continue please.\x00")
 // SMAZ: "The", " ", "the", verbatim period, verbatim NUL.
 // Use a known compressed string and verify exact length.
 second:=[]byte{71,0,1,254,46,254,0}
 expected:=[]byte("The the.\x00")
 // Index 71 = "The" in the upstream reverse table.
 if godotSmazReverse[71]!="The"{t.Fatal("SMAZ table")}
 n(2);n(32);n(10)
 for _,v:=range []uint32{2,1,123,0,uint32(len(first)),uint32(len(first)),456,uint32(len(first)),uint32(len(second)),uint32(len(expected))}{n(v)}
 n(3);n(31);n(uint32(len(first)+len(second)));b.Write(first);b.Write(second)
 for (len(first)+len(second))%4!=0{ // pad the byte-array value, not the file offset.
  b.WriteByte(0);first=append(first,0)
 }
 n(4)
 if script{n(24);n(3);n(1)}else{n(1)}
 b.WriteString("RSRC")
 return b.Bytes()
}

func TestGodotFix3OptimizedNativeCatalogue(t *testing.T){
 for _,locale:=range []string{"","en","en_US","ja"}{
  raw:=fix3Catalogue(t,locale,false)
  got,ok:=godotReadOptimizedTranslation(raw)
  if !ok||!reflect.DeepEqual(got,[]string{"Continue please.","The the."}){t.Fatal(locale,got,ok)}
  for i:=0;i<len(raw);i++{if _,ok=godotReadOptimizedTranslation(raw[:i]);ok{t.Fatal("truncated accepted",i)}}
 }
 for _,raw:=range [][]byte{fix3Catalogue(t,"ru",false),fix3Catalogue(t,"es",false),fix3Catalogue(t,"en",true)}{
  if _,ok:=godotReadOptimizedTranslation(raw);ok{t.Fatal("foreign locale or script accepted")}
 }
 for _,raw:=range [][]byte{{254},{255},{255,10,1},{0,0,0,0,0}}{
  if _,ok:=godotSmazMessage(raw,4);ok{t.Fatal("invalid compressed entry accepted",raw)}
 }
}

func TestGodotFix3NativeCatalogueInOriginalPCK(t *testing.T){
 pack:=godotFix1Pack(t,map[string][]byte{
  "project.binary":godotR2Config("application/run/main_scene"),
  "Localisation.en.translation":fix3Catalogue(t,"",false),
  "Localisation.ru.translation":fix3Catalogue(t,"ru",false),
 })
 path:=filepath.Join(t.TempDir(),"Game.pck")
 if e:=os.WriteFile(path,pack,0600);e!=nil{t.Fatal(e)}
 d:=godotDetection{PackPath:path,Version:"4.7.2",PackFormat:4,ExportReady:true}
 plan,e:=godotPrepareScan(d,hash(pack))
 if e!=nil{t.Fatal(e)}
 sort.Strings(plan.Sources)
 if !reflect.DeepEqual(plan.Sources,[]string{"Continue please.","The the."})||plan.Resources!=1||plan.Ignored!=2{t.Fatal(plan)}
 after,e:=os.ReadFile(path)
 if e!=nil||!bytes.Equal(after,pack){t.Fatal("original pack changed",e)}
}
