package unityra

import (
 "archive/zip"
 "bytes"
 "errors"
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func raArchive(t *testing.T,files map[string][]byte)[]byte{
 t.Helper();var b bytes.Buffer;z:=zip.NewWriter(&b)
 for n,data:=range files{w,e:=z.Create(n);if e!=nil{t.Fatal(e)};if _,e=w.Write(data);e!=nil{t.Fatal(e)}}
 if e:=z.Close();e!=nil{t.Fatal(e)};return b.Bytes()
}
func raFixtureFiles(il,x64 bool)map[string][]byte{
 f:=map[string][]byte{"winhttp.dll":peFixture(x64),"doorstop_config.ini":[]byte("[UnityDoorstop]\nenabled=true\n")}
 if il{f["BepInEx/core/BepInEx.Unity.IL2CPP.dll"]=peFixture(x64);f["BepInEx/plugins/UnityRA/UnityRA.IL2CPP.dll"]=peFixture(x64);f["dotnet/runtime.txt"]=[]byte("fixture")}else{f["BepInEx/core/BepInEx.dll"]=peFixture(x64);f["BepInEx/plugins/UnityRA/UnityRA.Mono.dll"]=peFixture(x64)}
 return f
}
func raPin(r Report,raw []byte)ProfilePin{return ProfilePin{"qa-fixture",r.Version,r.Backend,r.Architecture,CandidateLoader(r),sha(raw),strings.Repeat("a",64)}}
func raAdapter(t *testing.T,exe string,files map[string][]byte)*AdapterPackage{
 t.Helper();raw:=raArchive(t,files);a,e:=VerifyAdapter(raPin(Inspect(exe),raw),raw);if e!=nil{t.Fatal(e)};return a
}
func qaClosed(string)error{return nil}
func TestRA03ExactProfiles(t *testing.T){
 for _,c:=range []struct{v string;il,x64 bool;loader string}{
  {"4.7.2f1",false,false,"mono-legacy-review"},{"2021.3.1f1",false,true,"bepinex5-mono"},{"2018.4.1f1",true,false,"bepinex6-il2cpp"},{"6000.0.1f1",true,true,"bepinex6-il2cpp"},
 }{
  exe,_:=game(t,c.x64,c.v,c.il);r:=Inspect(exe);a:=raAdapter(t,exe,raFixtureFiles(c.il,c.x64))
  if CandidateLoader(r)!=c.loader{t.Fatalf("%+v",r)}
  if _,e:=CertifiedProfile(r);e==nil{t.Fatal("synthetic profile certified")}
  if p,e:=resolveProfile(r,[]ProfilePin{a.pin});e!=nil||p!=a.pin{t.Fatalf("%+v %v",p,e)}
  wrong:=a.pin;wrong.Version="2022.3.1f1";if _,e:=resolveProfile(r,[]ProfilePin{wrong});e==nil{t.Fatal("wrong version accepted")}
  if _,e:=resolveProfile(r,[]ProfilePin{a.pin,a.pin});e==nil{t.Fatal("ambiguous approval accepted")}
 }
}
func TestRA03ArchiveRejections(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false)
 for _,name:=range []string{"../outside","BepInEx/core/CON.dll","BepInEx/core/AUX.txt","BepInEx/core/file. ","BepInEx/core/bepinex.dll","Game.exe","dotnet/foreign.dll","BepInEx/plugins/Other.dll"}{
  f:=raFixtureFiles(false,true);f[name]=[]byte("bad");raw:=raArchive(t,f);if _,e:=VerifyAdapter(raPin(Inspect(exe),raw),raw);e==nil{t.Fatalf("accepted %s",name)}
 }
 f:=raFixtureFiles(false,true);f["winhttp.dll"]=peFixture(false);raw:=raArchive(t,f);if _,e:=VerifyAdapter(raPin(Inspect(exe),raw),raw);e==nil{t.Fatal("wrong proxy ABI")}
 f=raFixtureFiles(false,true);delete(f,"BepInEx/core/BepInEx.dll");raw=raArchive(t,f);if _,e:=VerifyAdapter(raPin(Inspect(exe),raw),raw);e==nil{t.Fatal("incomplete package accepted")}
 raw=raArchive(t,raFixtureFiles(false,true));pin:=raPin(Inspect(exe),raw);pin.ArchiveSHA256=strings.Repeat("0",64);if _,e:=VerifyAdapter(pin,raw);e==nil{t.Fatal("invalid pin accepted")}
}
func TestRA03InstallRestoreMonoAndIL2CPP(t *testing.T){
 for _,c:=range []struct{il,x64 bool}{{false,false},{false,true},{true,false},{true,true}}{
  exe,d:=game(t,c.x64,"2021.3.1f1",c.il);root:=filepath.Dir(exe);save:=filepath.Join(d,"saves","one");put(t,save,[]byte("untouched"))
  a:=raAdapter(t,exe,raFixtureFiles(c.il,c.x64));var activated []string
  if e:=installWithGuard(exe,a,qaClosed,func(n string)error{activated=append(activated,n);return nil});e!=nil{t.Fatal(e)}
  if activated[len(activated)-1]!="winhttp.dll"||InspectDeployment(exe,a).State!="files-installed"{t.Fatal("activation order or state")}
  // Runtime/user data is not managed by the receipt.
  log:=filepath.Join(root,"BepInEx","LogOutput.txt");put(t,log,[]byte("preserve"))
  if e:=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
  if s:=InspectDeployment(exe,a);s.State!="restored-or-staged"||s.Present!=0{t.Fatalf("%+v",s)}
  for _,file:=range []string{save,log,exe}{if !isRegular(file){t.Fatalf("lost %s",file)}}
  if e:=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal("idempotent restore",e)}
 }
}
func TestRA03InterruptedRecovery(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true));n:=0
 e:=installWithGuard(exe,a,qaClosed,func(string)error{n++;if n==2{return errors.New("SIMULATED_INTERRUPTION")};return nil})
 if e==nil||InspectDeployment(exe,a).State!="interrupted"{t.Fatal("missing interruption receipt")}
 if _,e=os.Stat(filepath.Join(filepath.Dir(exe),"winhttp.dll"));!os.IsNotExist(e){t.Fatal("premature activation")}
 if e=restoreWithGuard(exe,a,qaClosed);e!=nil{t.Fatal(e)}
 if InspectDeployment(exe,a).Present!=0{t.Fatal("incomplete rollback")}
}
func TestRA03ForeignAndRunningBlocked(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true));root:=filepath.Dir(exe)
 if e:=installWithGuard(exe,a,func(string)error{return errors.New("GAME_PROCESS_RUNNING")},nil);e==nil{t.Fatal("running game accepted")}
 if _,e:=os.Stat(stagePath(root));!os.IsNotExist(e){t.Fatal("wrote while running")}
 put(t,filepath.Join(root,"WINHTTP.DLL"),[]byte("foreign"))
 if e:=installWithGuard(exe,a,qaClosed,nil);e==nil{t.Fatal("foreign proxy overwritten")}
 b,e:=os.ReadFile(filepath.Join(root,"WINHTTP.DLL"));if e!=nil||string(b)!="foreign"{t.Fatal("foreign proxy changed")}
}
func TestRA03RestoreRejectsReplacementAndTampering(t *testing.T){
 for _,kind:=range []string{"same-bytes-different-file","modified-stage","receipt","game"}{t.Run(kind,func(t *testing.T){
  exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true));root:=filepath.Dir(exe)
  if e:=installWithGuard(exe,a,qaClosed,nil);e!=nil{t.Fatal(e)}
  proxy:=filepath.Join(root,"winhttp.dll")
  switch kind{
  case "same-bytes-different-file":
   b,e:=os.ReadFile(proxy);if e!=nil{t.Fatal(e)};if e=os.Remove(proxy);e!=nil{t.Fatal(e)};put(t,proxy,b)
  case "modified-stage":put(t,stagedFile(stagePath(root),0),[]byte("changed"))
  case "receipt":put(t,filepath.Join(stagePath(root),receiptName),[]byte("{}"))
  case "game":put(t,exe,[]byte("different"))
  }
  if e:=restoreWithGuard(exe,a,qaClosed);e==nil{t.Fatal("unsafe restore accepted")}
  if !isRegular(proxy){t.Fatal("partial destructive restoration")}
 })}
}

func TestRA03ReleaseCatalogAndPublicGuard(t *testing.T){
 exe,_:=game(t,true,"2021.3.1f1",false);a:=raAdapter(t,exe,raFixtureFiles(false,true))
 if e:=InstallVerified(exe,a);e==nil{t.Fatal("public entry accepted uncertified package")}
 if e:=RestoreVerified(exe,a);e==nil{t.Fatal("public restore accepted uncertified package")}
 if _,e:=os.Stat(stagePath(filepath.Dir(exe)));!os.IsNotExist(e){t.Fatal("uncertified stage created")}
 for _,raw:=range []string{"null","{}","[] {}","[{}]","[{\"ID\":\"qa\",\"unknown\":true}]"}{if readReleasePins([]byte(raw))!=nil{t.Fatalf("accepted %s",raw)}}
 if p:=readReleasePins([]byte("[]"));p==nil||len(p)!=0{t.Fatal("invalid empty release catalog")}
}
