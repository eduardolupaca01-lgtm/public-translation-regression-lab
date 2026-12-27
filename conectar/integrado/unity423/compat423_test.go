package unityra
import("strings";"testing")
func TestUnity423ProfileScope(t *testing.T){
 h:=strings.Repeat("a",64)
 old:=ProfilePin{il2cpp17,"6000.0.0f1","IL2CPP","x64","bepinex6-il2cpp",h,""}
 p:=ProfilePin{il2cpp23,"2020.3.19f1","IL2CPP","x64","bepinex6-il2cpp",h,""}
 r:=Report{State:"candidate-detected",Version:"2020.3.19f1",Architecture:"x64",Backend:"IL2CPP",Family:"modern"}
 if !validPin(p)||!matchesPin(r,p)||!upgradePair(old,p)||upgradePair(p,old){t.Fatal("R23 scope/migration")}
 if x,ok:=preferred23(r,[]ProfilePin{old,p});!ok||x!=p{t.Fatal("profile not preferred")}
 r.Version="2020.3.44f1";if !match23(r,p){t.Fatal("2020 LTS contract")}
 r.Version="2021.3.19f1";if match23(r,p){t.Fatal("other release changed")}
 r.Version="2020.3.19f1";r.Backend="Mono";if match23(r,p){t.Fatal("Mono changed")}
 r.Backend="IL2CPP";r.Architecture="x86";if match23(r,p){t.Fatal("x86 changed")}
}
