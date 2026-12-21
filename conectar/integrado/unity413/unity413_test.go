package unityra

import (
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func TestUnity413LegacyContract(t *testing.T){
 legacy:=ProfilePin{"ra08-mono-x86-legacy","2017.2.0f3","Mono","x86","bepinex5-mono",strings.Repeat("a",64),""}
 modern:=ProfilePin{"ra08-mono-x86","2019.4.40f1","Mono","x86","bepinex5-mono",strings.Repeat("b",64),""}
 r:=Report{State:"candidate-detected",Version:"2017.2.0f3",Architecture:"x86",Backend:"Mono",Family:"transitional"}
 if matchesPin(r,legacy)||matchesPin(r,modern){t.Fatal("unverified CLR accepted")}
 r.TransitionalMono35=true
 if p,e:=resolveProfile(r,[]ProfilePin{modern,legacy});e!=nil||p!=legacy{t.Fatalf("legacy not selected: %+v %v",p,e)}
 r.TransitionalMono35=false;r.TransitionalMono4=true
 if matchesPin(r,legacy)||matchesPin(r,modern){t.Fatal("different CLR accepted")}
 r.TransitionalMono35=true;r.Version="2017.2.1f1"
 if matchesPin(r,legacy){t.Fatal("untested Unity version accepted")}
 r.Version="2021.3.45f1";r.Family="modern"
 if matchesPin(r,legacy)||!matchesPin(r,modern){t.Fatal("modern profile regression")}
}
func TestUnity413RepairPreservesMemory(t *testing.T){
 exe,_:=game(t,true,"2021.3.45f1",false)
 put(t,exe,fix11PE([]string{"winhttp.dll","version.dll"},false))
 files:=raFixtureFiles(false,true);files["winhttp.dll"]=fix11PE(nil,true)
 a:=raAdapter(t,exe,files);root:=filepath.Dir(exe)
 if e:=installCore(exe,a,qaClosed,nil,func(stage,gameSHA string)error{
  return stagePreparation(stage,gameSHA,a.pin.ID,Inventory{State:"surveyed"},fakeEngineSources())
 });e!=nil{t.Fatal(e)}
 stage:=stagePath(root);memory:=filepath.Join(stage,"memory-preservation.txt");put(t,memory,[]byte("cache"))
 if !proxyRepairCandidate(exe,a){t.Fatal("existing unbooted proxy not recognized")}
 original:=filepath.Join(root,"version.dll");put(t,original,[]byte("foreign"))
 if e:=repairProxyWithGuard(exe,a,qaClosed);e==nil{t.Fatal("foreign proxy replaced")}
 if b,_:=os.ReadFile(original);string(b)!="foreign"{t.Fatal("foreign bytes changed")}
 if e:=os.Remove(original);e!=nil{t.Fatal(e)}
 if e:=repairProxyWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
 if !isRegular(original)||isRegular(filepath.Join(root,"winhttp.dll")){t.Fatal("proxy count incorrect")}
 if b,_:=os.ReadFile(memory);string(b)!="cache"{t.Fatal("memory changed")}
 if got:=PreparationSummary(exe);strings.Contains(got,"OWNER_INVALID"){t.Fatal(got)}
 if e:=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
 if isRegular(original)||!isRegular(memory){t.Fatal("restore violated ownership")}
}
