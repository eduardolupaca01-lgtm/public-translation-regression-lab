package unityra
import ("strings";"testing")
func TestUnity422Scope(t *testing.T){
 prior:=ProfilePin{mono21,"2020.3.17f1","Mono","x64","bepinex5-mono",strings.Repeat("a",64),""}
 next:=prior;next.ID=mono22;next.ArchiveSHA256=strings.Repeat("b",64)
 r:=Report{Version:next.Version,Backend:next.Backend,Architecture:"x64",Family:"modern",State:"candidate-detected"}
 if match22(r,next){t.Fatal("untargeted game")}; r.Specialized18="dangan"
 if !match22(r,next)||!upgradePair22(prior,next){t.Fatal("R21.1 migration failed")}
 if p,ok:=preferred22(r,[]ProfilePin{prior,next});!ok||p.ID!=mono22{t.Fatal("wrong profile")}
 r.Specialized18="overlord";r.Version="2019.4.31f1";r.Backend="IL2CPP"
 same:=ProfilePin{il2cpp21,r.Version,"IL2CPP","x64","bepinex6-il2cpp",strings.Repeat("c",64),""}
 if match22(r,next)||upgradePair22(same,next)||!match21(r,same){t.Fatal("IL2CPP must stay on R21.1")}
}
