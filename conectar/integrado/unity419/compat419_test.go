package unityra
import("strings";"testing")
func TestUnity419Scope(t *testing.T){
 old:=ProfilePin{mono18,"2020.3.17f1","Mono","x64","bepinex5-mono",strings.Repeat("a",64),""}
 next:=old;next.ID=mono19;next.ArchiveSHA256=strings.Repeat("b",64)
 r:=Report{Version:next.Version,Backend:next.Backend,Architecture:"x64",Family:"modern",State:"candidate-detected"}
 if match19(r,next){t.Fatal("untargeted game")};r.Specialized18="dangan"
 if !match19(r,next)||!upgradePair19(old,next){t.Fatal("R18 migration failed")}
 r.Specialized18="overlord";if match19(r,next){t.Fatal("wrong target")}
}
