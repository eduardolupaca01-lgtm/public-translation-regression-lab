package unityra

import (
 "encoding/json"
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func TestRA05PresentationSummary(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true))
 if e:=installCore(exe,a,qaClosed,nil,func(stage,gameSHA string)error{return stagePreparation(stage,gameSHA,a.pin.ID,Inventory{State:"surveyed"},fakeEngineSources())});e!=nil{t.Fatal(e)}
 stage:=stagePath(filepath.Dir(exe))
 raw,e:=os.ReadFile(filepath.Join(stage,"translation-owner-v1.json"));if e!=nil{t.Fatal(e)}
 var owner preparationOwner;if e=json.Unmarshal(raw,&owner);e!=nil{t.Fatal(e)}
 status:=map[string]any{"schema":"unity-ra-status-v1","game_sha256":owner.GameSHA,"plan_sha256":owner.PlanSHA,"state":"idle","prepared":5,"cache_hits":2,"rejected":0,"pending":0}
 report:=map[string]any{"backend":"Mono","observed":6,"applied":3,"excluded":4,"font_rejected":1,"errors":0,"startup_released":true}
 status["presentation"]=report
 data,_:=json.Marshal(status);put(t,filepath.Join(stage,"translation-status-v1.json"),data)
 s:=PreparationSummary(exe)
 if !strings.Contains(s,"UNITY_RA_PRESENTATION_LAST_REPORT")||!strings.Contains(s,"aplicados: 3"){t.Fatal(s)}
 report["applied"]=-1;data,_=json.Marshal(status);put(t,filepath.Join(stage,"translation-status-v1.json"),data)
 if !strings.Contains(PreparationSummary(exe),"UNITY_RA_PRESENTATION_REPORT_INVALID"){t.Fatal("bad counters accepted")}
}
