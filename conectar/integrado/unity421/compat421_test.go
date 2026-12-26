package unityra
import("strings";"testing")
func TestUnity421Scope(t *testing.T){
 old:=ProfilePin{mono20,"2020.3.17f1","Mono","x64","bepinex5-mono",strings.Repeat("a",64),""}
 next:=old;next.ID=mono21;next.ArchiveSHA256=strings.Repeat("b",64)
 r:=Report{Version:next.Version,Backend:next.Backend,Architecture:"x64",Family:"modern",State:"candidate-detected"}
 if match21(r,next){t.Fatal("untargeted game")};r.Specialized18="dangan"
 if !match21(r,next)||!upgradePair21(old,next){t.Fatal("R20 migration failed")}
 r.Specialized18="overlord";if match21(r,next){t.Fatal("wrong target")}

 old=ProfilePin{il2cpp20,"2019.4.31f1","IL2CPP","x64","bepinex6-il2cpp",strings.Repeat("a",64),""}
 next=old;next.ID=il2cpp21;next.ArchiveSHA256=strings.Repeat("b",64)
 r.Version=next.Version;r.Backend=next.Backend
 if !match21(r,next)||!upgradePair21(old,next){t.Fatal("IL2CPP R20 migration failed")}
 if p,ok:=preferred21(r,[]ProfilePin{old,next});!ok||p.ID!=il2cpp21{t.Fatal("wrong preferred version")}
}
