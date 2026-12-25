package unityra

import (
 "os"
 "path/filepath"
 "strings"
 "testing"
)

func TestUnity417ProfilePriority(t *testing.T){
 h:=strings.Repeat("a",64)
 old:=ProfilePin{il2cppOriginal,"6000.0.0f1","IL2CPP","x64","bepinex6-il2cpp",h,""}
 next:=ProfilePin{il2cpp17,"6000.0.0f1","IL2CPP","x64","bepinex6-il2cpp",h,""}
 r:=Report{State:"candidate-detected",Version:"2023.2.4f1",Architecture:"x64",Backend:"IL2CPP",Family:"modern"}
 if !validPin(old)||!validPin(next)||!matchesPin(r,old)||!matchesPin(r,next){t.Fatal("IL2CPP old or new profile not retained")}
 if p,ok:=preferred17(r,[]ProfilePin{old,next});!ok||p!=next{t.Fatal("new IL2CPP profile not preferred")}
 if !upgradePair(old,next)||upgradePair(next,old){t.Fatal("revision direction")}
 r.Backend="Mono";if _,ok:=preferred17(r,[]ProfilePin{next});ok{t.Fatal("changed Mono selection")}
 r.Backend="IL2CPP";r.Architecture="x86";if _,ok:=preferred17(r,[]ProfilePin{next});ok{t.Fatal("unsupported x86 IL2CPP")}
}

func TestUnity417LoaderPreflight(t *testing.T){
 root:=t.TempDir()
 put:=func(n string){p:=filepath.Join(root,filepath.FromSlash(n));if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{t.Fatal(e)};if e:=os.WriteFile(p,[]byte("neutral"),0600);e!=nil{t.Fatal(e)}}
 old:=&AdapterPackage{files:[]adapterFile{{Name:"BepInEx/core/Il2CppInterop.Runtime.dll"},{Name:"BepInEx/plugins/UnityRA/UnityRA.IL2CPP.dll"},{Name:"dotnet/coreclr.dll"}}}
 for _,n:=range []string{"BepInEx/core/Il2CppInterop.Runtime.dll","BepInEx/plugins/UnityRA/UnityRA.IL2CPP.dll","dotnet/coreclr.dll","BepInEx/interop/Assembly-CSharp.dll","BepInEx/unity-libs/UnityEngine.CoreModule.dll","BepInEx/cache/interop_hash.txt","BepInEx/ErrorLog.log","BepInEx/config/BepInEx.cfg"}{put(n)}
 if e:=inspectR17Loader(root,old);e!=nil{t.Fatal(e)}
 put("BepInEx/plugins/Other/Foreign.dll")
 if e:=inspectR17Loader(root,old);e==nil{t.Fatal("foreign plugin should block upgrade")}
 if _,e:=os.Stat(filepath.Join(root,"BepInEx","plugins","Other","Foreign.dll"));e!=nil{t.Fatal("foreign plugin modified")}
}
