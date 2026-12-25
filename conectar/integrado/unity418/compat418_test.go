package unityra
import (
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func TestUnity418Scope(t *testing.T){
 root:=t.TempDir()
 mk:=func(n string,b []byte){p:=filepath.Join(root,filepath.FromSlash(n));if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{t.Fatal(e)};if e:=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}}
 p:=ProfilePin{mono18,"2020.3.17f1","Mono","x64","bepinex5-mono",strings.Repeat("a",64),""}
 r:=Report{Version:p.Version,Backend:p.Backend,Architecture:"x64",Family:"modern",State:"candidate-detected"}
 if match18(r,p){t.Fatal("generic game selected")}
 mk("StreamingAssets/Initialpack/common-data.tp",[]byte{'T','P',1})
 mk("StreamingAssets/Data/neutral.dat",[]byte("synthetic"))
 inspect18(root,&r)
 if !match18(r,p){t.Fatalf("expected targeted marker: %+v",r)}
 old:=ProfilePin{"ra08-mono-x64","2019.4.40f1","Mono","x64","bepinex5-mono",strings.Repeat("b",64),""}
 if !upgradePair18(old,p){t.Fatal("migration")}
 r.Version="2020.3.18f1";if match18(r,p){t.Fatal("wrong version")}
}
