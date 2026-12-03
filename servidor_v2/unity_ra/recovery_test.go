package unityra

import (
 "bytes"
 "context"
 "encoding/json"
 "errors"
 "os"
 "path/filepath"
 "strings"
 "testing"
)

func journalOnly(t *testing.T,exe string,a *AdapterPackage)string{
 t.Helper();stage:=stagePath(filepath.Dir(exe))
 if e:=os.Mkdir(stage,0700);e!=nil{t.Fatal(e)}
 h,e:=checkGame(exe,a.pin);if e!=nil{t.Fatal(e)}
 raw,e:=json.Marshal(deploymentReceipt{"unity-ra-deployment-v1",a.pin.ID,a.pin.ArchiveSHA256,filepath.Base(exe),h,a.files});if e!=nil{t.Fatal(e)}
 if e=publishBytes(filepath.Join(stage,receiptName),raw);e!=nil{t.Fatal(e)}
 return stage
}
func TestRA06ResumeEarlyStageAndReinstall(t *testing.T){
 for _,il:=range []bool{false,true}{t.Run(map[bool]string{false:"Mono",true:"IL2CPP"}[il],func(t *testing.T){
  exe,d:=game(t,true,"2021.3.1f1",il);a:=raAdapter(t,exe,raFixtureFiles(il,true));root:=filepath.Dir(exe)
  stage:=journalOnly(t,exe,a)
  if s:=InspectDeployment(exe,a);s.State!="staging-incomplete"{t.Fatalf("%+v",s)}
  if e:=checkInstallRoot(exe,a);e!=nil{t.Fatal(e)}
  put(t,filepath.Join(d,"StreamingAssets","localization","ui.csv"),[]byte("Key,English (en)\nstart,Start\n"))
  inv:=ScanResources(context.Background(),exe);sources:=fakeEngineSources()
  before:=func(stage,gameSHA string)error{return stagePreparation(stage,gameSHA,a.pin.ID,inv,sources)}
  n:=0
  e:=installCore(exe,a,qaClosed,func(string)error{n++;if n==2{return errors.New("INTERRUPTED")};return nil},before)
  if e==nil||InspectDeployment(exe,a).State!="interrupted"{t.Fatal("expected interrupted publication",e)}
  var remaining []string
  if e=installCore(exe,a,qaClosed,func(name string)error{remaining=append(remaining,name);return nil},before);e!=nil{t.Fatal(e)}
  if len(remaining)!=len(a.files)-2||remaining[len(remaining)-1]!="winhttp.dll"{t.Fatalf("%v",remaining)}
  memory:=filepath.Join(stage,"translation-memory-v1.sqlite3");put(t,memory,[]byte("fixture cache, never deleted"))
  save:=filepath.Join(d,"saves","slot");put(t,save,[]byte("save"))
  log:=filepath.Join(root,"BepInEx","LogOutput.txt");put(t,log,[]byte("log"))
  if e=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
  if e=installCore(exe,a,qaClosed,nil,before);e!=nil{t.Fatal(e)}
  if s:=InspectDeployment(exe,a);s.State!="files-installed"{t.Fatalf("%+v",s)}
  for file,want:=range map[string]string{memory:"fixture cache, never deleted",save:"save",log:"log"}{
   raw,e:=os.ReadFile(file);if e!=nil||string(raw)!=want{t.Fatal("preservation failed",e)}
  }
 })}
}
func TestRA06InterruptedEnginePublication(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true))
 stage:=stagePath(filepath.Dir(exe));src:=fakeEngineSources()
 bad:=append([]EngineSource(nil),src...);bad[0].SHA256=strings.Repeat("0",64)
 inv:=Inventory{State:"surveyed"}
 prep:=func(sources []EngineSource)func(string,string)error{return func(stage,gameSHA string)error{return stagePreparation(stage,gameSHA,a.pin.ID,inv,sources)}}
 if e:=installCore(exe,a,qaClosed,nil,prep(bad));e==nil{t.Fatal("bad engine accepted")}
 if _,e:=os.Lstat(filepath.Join(stage,"engine","IATraductora.exe"));!os.IsNotExist(e){t.Fatal("partial engine published")}
 if e:=installCore(exe,a,qaClosed,nil,prep(src));e!=nil{t.Fatal(e)}
}
func TestRA06ForeignFilesAndChangedPlanBlocked(t *testing.T){
 exe,d:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true));root:=filepath.Dir(exe)
 inv:=Inventory{State:"surveyed"};src:=fakeEngineSources()
 before:=func(stage,h string)error{return stagePreparation(stage,h,a.pin.ID,inv,src)}
 if e:=installCore(exe,a,qaClosed,nil,before);e!=nil{t.Fatal(e)}
 if e:=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
 foreign:=filepath.Join(root,"BepInEx","plugins","Other.dll");put(t,foreign,[]byte("foreign"))
 if e:=installCore(exe,a,qaClosed,nil,before);e==nil{t.Fatal("foreign mod accepted")}
 if b,e:=os.ReadFile(foreign);e!=nil||string(b)!="foreign"{t.Fatal("foreign mod changed")}
 if e:=os.Remove(foreign);e!=nil{t.Fatal(e)}
 // A changed plan is not silently overwritten. Reinstall requires a
 // verified migration instead of applying stale translations.
 inv.Units=[]Unit{{Resource:"StreamingAssets/locale/ui.csv",Context:"start",Locale:"en",Text:"Start",SHA256:sha([]byte("resource"))}}
 if e:=installCore(exe,a,qaClosed,nil,before);e==nil||!strings.Contains(e.Error(),"PREPARATION_REVISION_CHANGED"){t.Fatal(e)}
 if _,e:=os.Stat(filepath.Join(root,"winhttp.dll"));!os.IsNotExist(e){t.Fatal("active despite changed plan")}
 _=d
}
func TestRA06AtomicPublication(t *testing.T){
 dir:=t.TempDir();file:=filepath.Join(dir,"payload")
 if e:=publishVerified(file,bytes.NewReader([]byte("bad")),4,sha([]byte("good")));e==nil{t.Fatal("bad hash accepted")}
 if _,e:=os.Stat(file);!os.IsNotExist(e){t.Fatal("partial file")}
 if e:=publishBytes(file,[]byte("good"));e!=nil{t.Fatal(e)}
 if e:=publishBytes(file,[]byte("evil"));e==nil{t.Fatal("overwrite accepted")}
 raw,e:=os.ReadFile(file);if e!=nil||string(raw)!="good"{t.Fatal("content changed")}
}
func TestRA06MissingStagingNeverGuessesOwnership(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true));root:=filepath.Dir(exe)
 if e:=installWithGuard(exe,a,qaClosed,nil);e!=nil{t.Fatal(e)}
 if e:=os.Remove(stagedFile(stagePath(root),0));e!=nil{t.Fatal(e)}
 if s:=InspectDeployment(exe,a);s.Code!="DESTINATION_OWNERSHIP_UNKNOWN"{t.Fatalf("%+v",s)}
 if e:=restoreWithGuard(exe,a,qaClosed);e==nil{t.Fatal("ambiguous destination removed")}
 if !isRegular(filepath.Join(root,"winhttp.dll")){t.Fatal("activation changed")}
}
