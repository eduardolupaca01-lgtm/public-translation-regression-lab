package unityra

import (
 "bytes"
 "encoding/binary"
 "strings"
 "testing"
)

func TestRA10TypedDialogueFields(t *testing.T){
 nodes:=[]textTreeNode{
  {typ:"MonoBehaviour",name:"Base",level:0,size:-1,end:4},
  {typ:"string",name:"storyText",level:1,size:-1,end:2},
  {typ:"string",name:"assetPath",level:1,size:-1,end:3},
  {typ:"int",name:"command",level:1,size:4,end:4},
 }
 for _,order:=range []binary.ByteOrder{binary.LittleEndian,binary.BigEndian}{
  raw:=new(bytes.Buffer)
  for _,s:=range []string{"The ship is ready.","assets/scene.asset"}{
   binary.Write(raw,order,uint32(len(s)));raw.WriteString(s);for raw.Len()%4!=0{raw.WriteByte(0)}
  };binary.Write(raw,order,uint32(3))
  units,e:=readTreeText(raw.Bytes(),nodes,order,"data/@object/5")
  if e!=nil||len(units)!=1||units[0].Text!="The ship is ready."{t.Fatalf("%+v %v",units,e)}
  if !strings.Contains(units[0].Context,"storyText"){t.Fatal("field identity lost")}
  for n:=0;n<raw.Len();n++{
   if _,e:=readTreeText(raw.Bytes()[:n],nodes,order,"data/@object/5");e==nil{t.Fatalf("truncation accepted %d",n)}
  }
  private:=append([]textTreeNode(nil),nodes...);private[2].name="playerName"
  units,e=readTreeText(raw.Bytes(),private,order,"data/@object/5")
  if e!=nil||len(units)!=0{t.Fatal("input-like schema captured")}
 }
}
func TestRA10DialogueGraph(t *testing.T){
 raw:=[]byte(`{"name":"scene","parts":[{"id":1,"type":0,"passage":{"content":"The ship is ready.","character":"Hero"},"asset":"secret/path"},{"id":2,"type":2,"answersFork":{"answers":[{"id":3,"content":"Take the train.","link":8}]}}]}`)
 units,ok,e:=graphCandidates("unknown-name",raw)
 if e!=nil||!ok||len(units)!=2{t.Fatalf("%+v %v %v",units,ok,e)}
 if units[0].Text!="The ship is ready."||units[1].Text!="Take the train."||units[0].Context==units[1].Context{t.Fatal("graph identity")}
 units,ok,e=graphCandidates("config",[]byte(`{"password":"ignored","parts":"not a graph"}`))
 if e!=nil||ok||len(units)!=0{t.Fatal("unrelated JSON extracted")}
}
func TestRA10IL2CPPProfileIsSeparate(t *testing.T){
 p:=ProfilePin{"ra08-il2cpp-x64","6000.0.0f1","IL2CPP","x64","bepinex6-il2cpp",strings.Repeat("a",64),""}
 for _,version:=range []string{"2020.2.2f1","2023.2.10f1","6000.0.77f1","6000.2.12f1","6000.4.0b2"}{
  r:=Report{State:"candidate-detected",Version:version,Backend:"IL2CPP",Architecture:"x64",Family:family(version)}
  if !matchesPin(r,p){t.Fatal("eligible trial rejected",version)}
  r.State="incomplete-detection";if matchesPin(r,p){t.Fatal("incomplete metadata authorized")}
  r.State="candidate-detected";r.Backend="Mono";if matchesPin(r,p){t.Fatal("Mono and IL2CPP mixed")}
 }
}
