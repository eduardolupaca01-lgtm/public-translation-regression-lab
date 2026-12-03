package unityra

import (
 "bytes"
 "context"
 "encoding/json"
 "io"
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func prepUnit(resource,ctx,lang,text string)Unit{return Unit{Resource:resource,Context:ctx,Locale:lang,Text:text,SHA256:sha([]byte(resource))}}
func TestRA04PlanPriorityAndIdentity(t *testing.T){
 u:=prepUnit("StreamingAssets/story/late.txt","line:1","ja","こんにちは")
 first:=prepUnit("StreamingAssets/menu.csv","start","en","Start")
 second:=first;second.Context="another-button"
 other:=first;other.Locale="und"
 long:=first;long.Text=strings.Repeat("a",1801)
 inv:=Inventory{State:"partial",Units:[]Unit{u,first,first,second,other,long}}
 p,e:=BuildPreparationPlan(inv,strings.Repeat("a",64))
 if e!=nil||len(p.Units)!=3||p.Skipped!=3||p.StartupSeconds!=25||p.Units[0].Priority!=10||p.Units[2].Priority!=20||p.Units[0].Context==p.Units[1].Context{t.Fatalf("%+v %v",p,e)}
 b,e:=json.Marshal(p);if e!=nil||!bytes.Contains(b,[]byte("resource_sha256")){t.Fatal("schema")}
}
func fakeEngineSources()[]EngineSource{
 names:=[]string{"IATraductora.exe"}
 for _,lang:=range []string{"ja","en"}{for _,name:=range []string{"model.bin","source.spm","target.spm","config.json","shared_vocabulary.json","OPUS_LICENSE.txt"}{names=append(names,"models/opus_"+lang+"_es/"+name)}}
 var out []EngineSource
 for _,name:=range names{
  data:=[]byte("QA-only "+name)
  out=append(out,EngineSource{Name:name,SHA256:sha(data),Size:int64(len(data)),Open:func()(io.ReadCloser,error){return io.NopCloser(bytes.NewReader(data)),nil}})
 }
 return out
}
func TestRA04StageBeforeActivation(t *testing.T){
 exe,d:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true));root:=filepath.Dir(exe)
 put(t,filepath.Join(d,"StreamingAssets","localization","ui.csv"),[]byte("Key,English (en)\nstart,Start\n"))
 inv:=ScanResources(context.Background(),exe)
 var staged bool
 e:=installCore(exe,a,qaClosed,func(n string)error{if !staged{t.Fatal("loader published before plan")};return nil},func(stage,gameSHA string)error{
  if e:=stagePreparation(stage,gameSHA,a.pin.ID,inv,fakeEngineSources());e!=nil{return e}
  staged=true
  if _,e:=os.Stat(filepath.Join(root,"winhttp.dll"));!os.IsNotExist(e){t.Fatal("proxy already active")}
  return nil
 })
 if e!=nil{t.Fatal(e)}
 if !strings.Contains(PreparationSummary(exe),"cola: 1"){t.Fatal(PreparationSummary(exe))}
 if e=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
 if !isRegular(filepath.Join(stagePath(root),"preparation-v1.json")){t.Fatal("plan removed")}
}
func TestRA04CorruptEngineBlocksActivation(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true));root:=filepath.Dir(exe)
 sources:=fakeEngineSources();sources[0].SHA256=strings.Repeat("0",64)
 e:=installCore(exe,a,qaClosed,nil,func(stage,gameSHA string)error{return stagePreparation(stage,gameSHA,a.pin.ID,Inventory{State:"surveyed"},sources)})
 if e==nil{t.Fatal("corrupt worker accepted")}
 if _,e=os.Stat(filepath.Join(root,"winhttp.dll"));!os.IsNotExist(e){t.Fatal("loader activated without complete engine")}
}
func TestRA04BadEngineManifest(t *testing.T){
 good:=fakeEngineSources()
 if e:=ValidateEngineSources(good);e!=nil{t.Fatal(e)}
 for _,bad:=range [][]EngineSource{good[1:],append(append([]EngineSource(nil),good...),good[0]),{{Name:"../Game.exe",SHA256:strings.Repeat("a",64),Size:1}}}{
  if ValidateEngineSources(bad)==nil{t.Fatal("invalid engine manifest accepted")}
 }
}
