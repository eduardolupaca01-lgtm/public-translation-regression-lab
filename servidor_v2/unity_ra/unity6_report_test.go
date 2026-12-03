package unityra

import (
 "bytes"
 "context"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "path/filepath"
 "strings"
 "testing"
)

func TestRA08Unity6ReportedVersions(t *testing.T){
 savedExperimental,savedRelease:=experimentalPins,releasePins
 t.Cleanup(func(){experimentalPins=savedExperimental;releasePins=savedRelease})
 h:=strings.Repeat("a",64)
 builds:=[]experimentalBuild{
  {"ra08-mono-x86","2019.4.40f1","Mono","x86","bepinex5-mono",h,h},
  {"ra08-mono-x64","2019.4.40f1","Mono","x64","bepinex5-mono",h,h},
 }
 raw,e:=json.Marshal(builds);if e!=nil{t.Fatal(e)}
 experimentalPins=readExperimentalPins(raw);releasePins=[]ProfilePin{}
 if len(experimentalPins)!=2{t.Fatal("fixture build pins invalid")}
 for _,version:=range []string{"6000.0.85f2","6000.3.17f1"}{
  report:=Report{State:"candidate-detected",Version:version,Architecture:"x64",Backend:"Mono",Family:"unity-6-and-later"}
  p,e:=InstallProfile(report)
  if e!=nil||p.ID!="ra08-mono-x64"||p.AcceptanceSHA256!=""{t.Fatalf("reported profile blocked: %+v %v",p,e)}
  if _,e=CertifiedProfile(report);e==nil{t.Fatal("experimental trial was certified")}
  // A version exception never authorizes another backend, ABI or state.
  for _,field:=range []string{"backend","arch","family","state"}{
   bad:=report
   switch field{case "backend":bad.Backend="IL2CPP";case "arch":bad.Architecture="x86";case "family":bad.Family="unclassified";case "state":bad.State="incomplete-detection"}
   if _,e=InstallProfile(bad);e==nil{t.Fatalf("accepted wrong %s",field)}
  }
  badPin:=p;badPin.ArchiveSHA256=""
  if matchesPin(report,badPin){t.Fatal("missing archive hash accepted")}
  if _,e=VerifyAdapter(p,[]byte("not the authorized ZIP"));e==nil{t.Fatal("unverified archive accepted")}
 }
 for _,version:=range []string{"6000.0.85f1","6000.3.18f1","6000.3.17b1","6000.4.0f1"}{
  if _,e:=InstallProfile(Report{State:"candidate-detected",Version:version,Architecture:"x64",Backend:"Mono",Family:"unity-6-and-later"});e==nil{t.Fatalf("unreported revision accepted: %s",version)}
 }
 experimentalPins=[]ProfilePin{}
 if _,e:=InstallProfile(Report{State:"candidate-detected",Version:"6000.3.17f1",Architecture:"x64",Backend:"Mono",Family:"unity-6-and-later"});e==nil||e.Error()!="PROFILE_NOT_AVAILABLE"{t.Fatal("empty catalog activated",e)}
}

func TestRA08Unity6InventoryReadsPaddedText(t *testing.T){
 exe,data:=game(t,true,"6000.3.17f1",false)
 b,_,_,_,_:=unity6BundleFixture(t,"6000.3.17f1",8,false,3,"localization/intro.csv")
 p:=filepath.Join(data,"StreamingAssets","intro.bundle");put(t,p,b)
 got:=ScanResources(context.Background(),exe)
 if got.Bundles!=1||got.Nodes!=1||len(got.Units)!=1||got.Units[0].Text!="Start the game"||got.Issues["TOTAL_INPUT_LIMIT"]!=0{t.Fatalf("%+v",got)}
 after,e:=os.ReadFile(p);if e!=nil||!bytes.Equal(b,after){t.Fatal("original bundle changed")}
}

func TestRA08InventoryChargesRequestedMetadataOnly(t *testing.T){
 exe,data:=game(t,true,"6000.0.85f2",false)
 root:=filepath.Join(data,"StreamingAssets");if e:=os.MkdirAll(root,0700);e!=nil{t.Fatal(e)}
 for n:=0;n<49;n++{
  b,_,sizeAt,flagsAt,_:=unity6BundleFixture(t,"6000.0.85f2",8,false,2,"localization/intro.csv")
  const size=int64(17<<20)
  binary.BigEndian.PutUint64(b[sizeAt:],uint64(size))
  binary.BigEndian.PutUint32(b[flagsAt:],0x440) // unsupported encryption/extension; stop at header
  f,e:=os.Create(filepath.Join(root,fmt.Sprintf("%02d.bundle",n)));if e!=nil{t.Fatal(e)}
  if _,e=f.Write(b);e==nil{e=f.Truncate(size)}
  ce:=f.Close();if e!=nil||ce!=nil{t.Fatal(e,ce)}
 }
 put(t,filepath.Join(root,"zz-locales","intro.csv"),[]byte("Key,English (en)\nhello,Hello\n"))
 got:=ScanResources(context.Background(),exe)
 if got.Bundles!=49||got.State!="partial"||got.Issues["BUNDLE_FLAGS_UNSUPPORTED"]!=49||got.Issues["BUNDLE_DIRECTORY_UNSUPPORTED_OR_INVALID"]!=49||got.Issues["TOTAL_INPUT_LIMIT"]!=0||got.readBytes>1<<20||len(got.Units)!=1{t.Fatalf("incorrect read budget: %+v",got)}
 if strings.Contains(got.Summary(),root){t.Fatal("private path leaked")}
}

func TestRA08InventoryBudgetAndDiagnosticSafety(t *testing.T){
 inv:=Inventory{Issues:map[string]int{},readBytes:maxScanInput-1}
 reader:=budgetReader{r:bytes.NewReader(make([]byte,512)),spend:inv.spend}
 if _,e:=ReadUnityFSDirectory(reader,512);e==nil||e.Error()!="SCAN_BUDGET_EXHAUSTED"{t.Fatal("global budget ignored",e)}
 if inv.readBytes!=maxScanInput-1||inv.Issues["TOTAL_INPUT_LIMIT"]!=1{t.Fatal("budget mutated on rejection")}
 if bundleDirectoryIssue(errors.New("C:/private/game.bundle"))!="BUNDLE_DIRECTORY_REASON_OTHER"{t.Fatal("unsafe reason exposed")}
 if bundleDirectoryIssue(errors.New("BUNDLE_INFO_COMPRESSION_UNSUPPORTED"))!="BUNDLE_INFO_COMPRESSION_UNSUPPORTED"{t.Fatal("known category lost")}
}
