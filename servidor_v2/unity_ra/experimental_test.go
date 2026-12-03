package unityra

import (
 "encoding/json"
 "strings"
 "testing"
)
func TestRA08ExperimentalPolicy(t *testing.T){
 h:=strings.Repeat("a",64)
 b:=experimentalBuild{"ra08-mono-x64","2019.4.40f1","Mono","x64","bepinex5-mono",h,h}
 raw,_:=json.Marshal([]experimentalBuild{b})
 pins:=readExperimentalPins(raw)
 if len(pins)!=1||!IsExperimentalPin(pins[0]){t.Fatal("valid experimental build rejected")}
 if len(readReleasePins(raw))!=0{t.Fatal("experimental record accepted as certified")}
 p:=pins[0]
 for _,version:=range []string{"2019.4.40f1","2020.3.48f1","2021.3.35f1","2022.3.62f1"}{
  r:=Report{State:"candidate-detected",Family:"modern",Version:version,Backend:"Mono",Architecture:"x64"}
  if !matchesPin(r,p){t.Fatalf("eligible experimental version rejected: %s",version)}
  r.Backend="IL2CPP";if matchesPin(r,p){t.Fatal("wrong backend accepted")}
  r.Backend="Mono";r.Architecture="x86";if matchesPin(r,p){t.Fatal("wrong ABI accepted")}
 }
 for _,version:=range []string{"2018.4.36f1","2019.3.0f1","2021.3.0b1","2023.2.0f1","6000.0.0f1"}{
  if matchesPin(Report{State:"candidate-detected",Family:"modern",Version:version,Backend:"Mono",Architecture:"x64"},p){t.Fatalf("out of range: %s",version)}
 }
 b.BuildEvidenceSHA256="";raw,_=json.Marshal([]experimentalBuild{b})
 if readExperimentalPins(raw)!=nil{t.Fatal("missing build evidence accepted")}
 if _,e:=CertifiedProfileByID(p.ID);e==nil{t.Fatal("experimental profile certified")}
}
