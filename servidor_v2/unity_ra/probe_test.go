package unityra

import (
 "encoding/binary"
 "os"
 "path/filepath"
 "strings"
 "testing"
)

func put(t *testing.T,p string,b []byte){t.Helper();if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{t.Fatal(e)};if e:=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}}
func peFixture(x64 bool) []byte {
 b:=make([]byte,512);copy(b,"MZ");binary.LittleEndian.PutUint32(b[60:],64);copy(b[64:],"PE\x00\x00")
 machine,optionalSize,magic:=uint16(0x14c),uint16(224),uint16(0x10b)
 if x64 {machine,optionalSize,magic=0x8664,240,0x20b}
 binary.LittleEndian.PutUint16(b[68:],machine);binary.LittleEndian.PutUint16(b[70:],1);binary.LittleEndian.PutUint16(b[84:],optionalSize);binary.LittleEndian.PutUint16(b[88:],magic)
 // A section table exists; this fixture is a header only, not a runnable EXE.
 if x64 {binary.LittleEndian.PutUint32(b[88+108:],16)}else{binary.LittleEndian.PutUint32(b[88+92:],16)}
 copy(b[88+int(optionalSize):],".text")
 return b
}
func versionFixture(v string,off int) []byte {b:=make([]byte,128);copy(b[off:],v);return b}
func game(t *testing.T,x64 bool,v string,il bool) (string,string) {
 t.Helper();root:=filepath.Join(t.TempDir(),"日本語 copia");exe:=filepath.Join(root,"Game.exe");data:=filepath.Join(root,"Game_Data")
 put(t,exe,peFixture(x64));put(t,filepath.Join(data,"globalgamemanagers"),versionFixture(v,20))
 if il {put(t,filepath.Join(root,"GameAssembly.dll"),peFixture(x64));b:=make([]byte,8);binary.LittleEndian.PutUint32(b,0xfab11baf);binary.LittleEndian.PutUint32(b[4:],29);put(t,filepath.Join(data,"il2cpp_data","Metadata","global-metadata.dat"),b)}else{
  put(t,filepath.Join(data,"Managed","UnityEngine.dll"),[]byte("synthetic marker"))
  put(t,filepath.Join(data,"Mono","mono.dll"),[]byte("synthetic marker"))
 };return exe,data
}
func TestUnityRAVersionMatrix(t *testing.T) {
 for _,c:=range []struct{version,family,backend,arch string; x64,il bool}{
  {"3.5.7f6","legacy","Mono","x86",false,false},{"4.7.2f1","legacy","Mono","x86",false,false},
  {"5.6.7f1","legacy","Mono","x64",true,false},{"2017.4.40f1","transitional","Mono","x64",true,false},
  {"2018.4.36f1","transitional","IL2CPP","x64",true,true},{"2019.4.40f1","modern","Mono","x64",true,false},
  {"2021.3.45f1","modern","IL2CPP","x64",true,true},{"2022.3.62f1","modern","IL2CPP","x86",false,true},
  {"6000.0.58f2","unity-6-and-later","IL2CPP","x64",true,true},{"6000.3.0b1","unity-6-and-later","Mono","x64",true,false},
 } {t.Run(c.version,func(t *testing.T){p,_:=game(t,c.x64,c.version,c.il);r:=Inspect(p);if r.State!="candidate-detected"||r.Version!=c.version||r.Family!=c.family||r.Backend!=c.backend||r.Architecture!=c.arch||r.Installable {t.Fatalf("%+v",r)}})}
}
func TestUnityRAIncompleteAndConflicts(t *testing.T) {
 t.Run("missing version",func(t *testing.T){p,_:=game(t,true,"",false);r:=Inspect(p);if r.Code!="VERSION_UNKNOWN"||r.Installable{t.Fatalf("%+v",r)}})
 t.Run("conflicting versions",func(t *testing.T){p,d:=game(t,true,"2021.3.1f1",false);put(t,filepath.Join(d,"mainData"),versionFixture("2022.3.1f1",20));if r:=Inspect(p);r.Code!="VERSION_CONFLICT"{t.Fatalf("%+v",r)}})
 t.Run("missing metadata",func(t *testing.T){p,d:=game(t,true,"2021.3.1f1",true);if e:=os.Remove(filepath.Join(d,"il2cpp_data","Metadata","global-metadata.dat"));e!=nil{t.Fatal(e)};if r:=Inspect(p);r.Code!="IL2CPP_METADATA_INCOMPLETE"{t.Fatalf("%+v",r)}})
 t.Run("mixed backends",func(t *testing.T){p,d:=game(t,true,"2021.3.1f1",true);put(t,filepath.Join(d,"Mono","mono.dll"),[]byte("marker"));if r:=Inspect(p);r.Code!="BACKEND_CONFLICT"{t.Fatalf("%+v",r)}})
 t.Run("invalid exe",func(t *testing.T){p:=filepath.Join(t.TempDir(),"Game.exe");put(t,p,[]byte("not PE"));if r:=Inspect(p);r.Code!="PE_INVALID_OR_UNSUPPORTED"{t.Fatalf("%+v",r)}})
 t.Run("wrong arch",func(t *testing.T){p,_:=game(t,true,"2021.3.1f1",true);put(t,filepath.Join(filepath.Dir(p),"GameAssembly.dll"),peFixture(false));if r:=Inspect(p);r.Code!="IL2CPP_ARCH_MISMATCH"{t.Fatalf("%+v",r)}})
 t.Run("mono evidence",func(t *testing.T){p,d:=game(t,true,"2021.3.1f1",false);if e:=os.Remove(filepath.Join(d,"Mono","mono.dll"));e!=nil{t.Fatal(e)};if r:=Inspect(p);r.Code!="MONO_EVIDENCE_INCOMPLETE"{t.Fatalf("%+v",r)}})
 t.Run("private paths absent",func(t *testing.T){p,_:=game(t,true,"2021.3.1f1",false);if s:=Inspect(p).Summary();strings.Contains(s,filepath.Dir(p)){t.Fatalf("private path leaked: %s",s)}})
 t.Run("non-unity",func(t *testing.T){p:=filepath.Join(t.TempDir(),"Game.exe");put(t,p,peFixture(true));if r:=Inspect(p);r.Code!="DATA_DIRECTORY_MISSING_OR_UNSAFE"{t.Fatalf("%+v",r)}})
}
