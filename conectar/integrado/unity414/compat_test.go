package unityra

import (
 "testing"
 "strings"
)
func TestUnity414VersionSelection(t *testing.T){
 h:=strings.Repeat("a",64)
 old:=ProfilePin{"ra08-mono-x86","2019.4.40f1","Mono","x86","bepinex5-mono",h,""}
 oldLegacy:=ProfilePin{"ra08-mono-x86-legacy","2017.2.0f3","Mono","x86","bepinex5-mono",h,""}
 legacy:=ProfilePin{legacy14,"2017.2.0f3","Mono","x86","bepinex5-mono",h,""}
 stripped:=ProfilePin{corlib14,"2021.3.45f1","Mono","x86","bepinex5-mono",h,""}
 pins:=[]ProfilePin{old,oldLegacy,legacy,stripped}
 if !validPin(legacy)||!validPin(stripped)||!validPin(oldLegacy){t.Fatal("invalid revision pin")}
 r:=Report{State:"candidate-detected",Family:"modern",Version:"2021.3.45f1",Backend:"Mono",Architecture:"x86"}
 if _,ok:=preferred14(r,pins);ok{t.Fatal("unverified stripping accepted")}
 r.MonoStripped=true
 if p,ok:=preferred14(r,pins);!ok||p!=stripped{t.Fatal("stripped profile missing")}
 r.Architecture="x64";if _,ok:=preferred14(r,pins);ok{t.Fatal("wrong architecture")}
 r.Architecture="x86";r.Family="transitional";r.Version="2017.2.0f3";r.TransitionalMono35=true
 if p,ok:=preferred14(r,pins);!ok||p!=legacy{t.Fatal("CLR2 profile missing")}
 if !matchesPin(r,oldLegacy){t.Fatal("old profile not retained for restore")}
 r.TransitionalMono35=false
 if _,ok:=preferred14(r,pins);ok{t.Fatal("unverified CLR2")}
 if !allowedCorlib("BepInEx/unstripped_corlib/System.dll",stripped)||
    allowedCorlib("BepInEx/unstripped_corlib/System.dll",old)||
    allowedCorlib("BepInEx/unstripped_corlib/UnityEngine.dll",stripped)||
    allowedCorlib("BepInEx/unstripped_corlib/../UnityEngine.dll",stripped){t.Fatal("unsafe corlib scope")}
}
