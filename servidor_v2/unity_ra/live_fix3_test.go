package unityra
import (
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func TestRA08Fix3PreparationLanguagesAndReasons(t *testing.T){
 h:=strings.Repeat("a",64)
 makeUnit:=func(s,l string)Unit{return Unit{Resource:"StreamingAssets/dialogue/a.txt",Context:s,Locale:l,Text:s,SHA256:h}}
 inv:=Inventory{State:"partial",Units:[]Unit{makeUnit("Start","und"),makeUnit("This is a new objective.","und"),makeUnit("こんにちは","und"),makeUnit("任務","und"),makeUnit("Alice","und"),makeUnit("Bonjour","fr")}}
 p,e:=BuildPreparationPlan(inv,h);if e!=nil{t.Fatal(e)}
 if len(p.Units)!=3||p.Skipped!=3||p.OmittedReasons["language"]!=3{t.Fatalf("%+v",p)}
 if !strings.Contains(preparationOmissions(p),"language: 3"){t.Fatal("omission explanation absent")}
}
func TestRA08Fix3DataFolderAndLegacyPreservation(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);root:=filepath.Dir(exe)
 if ExpectedDataDirectory(exe)!=filepath.Join(root,"IA Traductora"){t.Fatal("wrong user-facing folder")}
 legacy:=filepath.Join(root,"UnityRA");if e:=os.Mkdir(legacy,0700);e!=nil{t.Fatal(e)}
 put(t,filepath.Join(legacy,"translation-memory-v1.sqlite3"),[]byte("preserve"))
 if _,e:=DeploymentExists(exe);e==nil||!strings.Contains(e.Error(),"LEGACY_INSTALLATION"){t.Fatalf("legacy not blocked: %v",e)}
 b,e:=os.ReadFile(filepath.Join(legacy,"translation-memory-v1.sqlite3"));if e!=nil||string(b)!="preserve"{t.Fatal("legacy data changed")}
 if _,e=os.Stat(filepath.Join(root,"IA Traductora"));!os.IsNotExist(e){t.Fatal("created a second installation")}
}
