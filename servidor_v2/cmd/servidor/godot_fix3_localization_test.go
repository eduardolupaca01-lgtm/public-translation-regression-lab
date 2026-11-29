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
 return fix32Catalogue(t,4,7,6,locale,script)
}
func fix32Catalogue(t *testing.T,major,minor,format uint32,locale string,script bool)[]byte{
 t.Helper()
 var b bytes.Buffer
 u:=binary.LittleEndian
 n:=func(v uint32){binary.Write(&b,u,v)}
 s:=func(v string){n(uint32(len(v)+1));b.WriteString(v);b.WriteByte(0)}
 b.WriteString("RSRC")
 for _,v:=range []uint32{0,0,major,minor,format}{n(v)}
 class:="OptimizedTranslation"
 if major<4{class="PHashTranslation"}
 s(class);binary.Write(&b,u,uint64(0))
 if major==4{n(3);binary.Write(&b,u,uint64(1));b.Write(make([]byte,44))}else{b.Write(make([]byte,56))}
 fields:=[]string{"locale","hash_table","bucket_table","strings","script"}
 n(uint32(len(fields)));for _,v:=range fields{s(v)}
 n(0);n(1);s("local://native");binary.Write(&b,u,uint64(b.Len()+8))
 s(class)
 if locale!=""{n(5);n(0);n(5);s(locale)}else{n(4)}
 n(1);n(32);n(2);n(0);n(0xffffffff)
 first:=[]byte("Continue please.\x00")
 // SMAZ: "The", " ", "the", verbatim period, verbatim NUL.
 // Use a known compressed string and verify exact length.
 second:=[]byte{72,0,1,254,46,254,0}
 expected:=[]byte("The the.\x00")
 // Index 72 = "The" in the upstream reverse table.
 if godotSmazReverse[72]!="The"{t.Fatal("SMAZ table")}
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


func TestGodotFix32OptimizedCataloguesAllFamilies(t *testing.T){
 families:=0
 for major:=uint32(1);major<=4;major++{
  max,format:=uint32(1),uint32(0)
  if major==2{format=1};if major==3{max=6;format=3};if major==4{max=7;format=5}
  for minor:=uint32(0);minor<=max;minor++{
   families++
   for _,locale:=range []string{"en","ja"}{
    raw:=fix32Catalogue(t,major,minor,format,locale,false)
    got,ok:=godotReadOptimizedTranslation(raw)
    if !ok||!reflect.DeepEqual(got,[]string{"Continue please.","The the."}){t.Fatal(major,minor,locale,got,ok)}
    for _,bad:=range [][]byte{raw[:len(raw)-1],fix32Catalogue(t,major,minor,format,locale,true),fix32Catalogue(t,major,minor,format,"ru",false)}{
     if _,ok:=godotReadOptimizedTranslation(bad);ok{t.Fatal("invalid or foreign catalogue accepted",major,minor)}
    }
   }
  }
 }
 if families!=19{t.Fatal(families)}
}

// Actual native SDK-generated files are supplied by the per-version native
// CI jobs. No generated synthetic catalogue can substitute for that test.
func TestGodotFix32OfficialCatalogues(t *testing.T){
 root:=os.Getenv("GODOT_FIX32_CATALOGUE_DIR")
 if root==""{t.Skip("actual SDK catalogue supplied by native CI job")}
 entries,e:=os.ReadDir(root);if e!=nil||len(entries)!=3{t.Fatal("official catalogue inventory",entries,e)}
 ext:=filepath.Ext(entries[0].Name())
 if ext!=".xl"&&ext!=".translation"{t.Fatal("unsupported native extension",ext)}
 for _,tc:=range []struct{locale,expected string}{{"en","Thank you for your help."},{"ja","おはようございます。"},{"ru",""}}{
  name:="qa."+tc.locale+ext
  raw,e:=os.ReadFile(filepath.Join(root,name));if e!=nil{t.Fatal(e)}
  if len(raw)<24||string(raw[:4])!="RSRC"{t.Fatal("not an original RSRC",name)}
  major:=binary.LittleEndian.Uint32(raw[12:16])
  minor:=binary.LittleEndian.Uint32(raw[16:20])
  if major<1||major>3||(major<3)!=(ext==".xl"){t.Fatal("catalogue version/extension mismatch",major,minor,ext)}
  messages,ok:=godotReadOptimizedTranslation(raw)
  if tc.expected==""{
   if ok{t.Fatal("foreign official locale accepted",name)}
  }else if !ok||!reflect.DeepEqual(messages,[]string{tc.expected}){t.Fatal(name,messages,ok)}
  format:=uint32(0);if major==3{format=1}
  pack:=fix32OldResourcePack(t,major,minor,format,0,name,raw)
  p:=filepath.Join(t.TempDir(),"Game.pck")
  if e=os.WriteFile(p,pack,0600);e!=nil{t.Fatal(e)}
  d:=godotDetection{PackPath:p,PackFormat:format,ExportReady:true}
  plan,e:=godotPrepareScan(d,hash(pack));if e!=nil{t.Fatal(name,e)}
  if tc.expected==""{
   if plan.Resources!=0||len(plan.Sources)!=0{t.Fatal("foreign catalogue prepared",plan)}
  }else if plan.Resources!=1||!reflect.DeepEqual(plan.Sources,[]string{tc.expected}){t.Fatal("production scanner",name,plan)}
  if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,pack){t.Fatal("original pack changed",e)}
 }
 t.Log("GODOT_FIX32_ACTUAL_SDK_CATALOGUES_PASS")
}

func TestGodotFix32XLPreparation(t *testing.T){
 for _,v:=range [][3]uint32{{1,0,0},{1,1,0},{2,0,1},{2,1,1}}{
  for _,locale:=range []string{"en","ja","ru"}{
   name:="qa."+locale+".xl"
   raw:=fix32Catalogue(t,v[0],v[1],v[2],locale,false)
   pack:=fix32OldResourcePack(t,v[0],v[1],0,0,name,raw)
   p:=filepath.Join(t.TempDir(),"data.pck")
   if e:=os.WriteFile(p,pack,0600);e!=nil{t.Fatal(e)}
   plan,e:=godotPrepareScan(godotDetection{PackPath:p,PackFormat:0,ExportReady:true},hash(pack));if e!=nil{t.Fatal(e)}
   want:=[]string{"Continue please.","The the."}
   if locale=="ru"{want=[]string{}}
   sort.Strings(want);sort.Strings(plan.Sources)
   if !reflect.DeepEqual(plan.Sources,want){t.Fatal(v,locale,plan)}
   if after,e:=os.ReadFile(p);e!=nil||!bytes.Equal(after,pack){t.Fatal("original pack changed",e)}
  }
 }
}
