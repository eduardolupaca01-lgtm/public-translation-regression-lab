package main

import (
 "archive/zip"
 "bytes"
 "crypto/sha256"
 "encoding/binary"
 "encoding/json"
 "os"
 "path/filepath"
 "testing"

 flashra "servidor-v2/flash_ra"
 "servidor-v2/unity_ra"
)

// Build a structurally complete synthetic package through the same reader,
// including the footer and manifest. No game or model binaries are needed.
func flashRA02Fixture(t *testing.T, kind string) string {
 t.Helper()
 p, err := readPackage(ra07Fixture(t, ""))
 if err != nil { t.Fatal(err) }
 entries := map[string][]byte{}
 for _, item := range p.archive.File {
  if item.Name == "manifest.json" { continue }
  b, e := readZip(item, maxArchive)
  if e != nil { p.Close(); t.Fatal(e) }
  entries[item.Name] = b
 }
 p.Close()
 for _, name := range []string{"ruffle.exe","LICENSE.md","adapter.swf","adapter-avm1.swf","launcher.exe"} {
  entries["flash-ra/"+name] = []byte("synthetic-"+name)
 }
 switch kind {
 case "ra01": delete(entries,"flash-ra/adapter-avm1.swf")
 case "missing-avm2": delete(entries,"flash-ra/adapter.swf")
 case "extra": entries["flash-ra/extra.swf"] = []byte("unexpected")
 case "wrong-case":
  delete(entries,"flash-ra/adapter-avm1.swf")
  entries["FLASH-RA/adapter-avm1.swf"] = []byte("wrong case")
 case "empty": entries["flash-ra/adapter-avm1.swf"] = []byte{}
 }
 var archive bytes.Buffer
 z := zip.NewWriter(&archive)
 checks := map[string]string{}
 for n,b := range entries {
  header := &zip.FileHeader{Name:n,Method:zip.Deflate}
  header.SetMode(0600)
  if kind=="symlink" && n=="flash-ra/adapter-avm1.swf" { header.SetMode(os.ModeSymlink|0600) }
  w,e := z.CreateHeader(header)
  if e != nil { t.Fatal(e) }
  if _,e=w.Write(b);e!=nil { t.Fatal(e) }
  checks[n]=hash(b)
 }
 w,e := z.Create("manifest.json")
 if e!=nil { t.Fatal(e) }
 raw,e := json.Marshal(packageManifest{Schema:packageSchema,Files:checks})
 if e!=nil { t.Fatal(e) }
 if _,e=w.Write(raw);e!=nil { t.Fatal(e) }
 if e=z.Close();e!=nil { t.Fatal(e) }
 footer := make([]byte,56)
 binary.LittleEndian.PutUint64(footer,uint64(archive.Len()))
 sum:=sha256.Sum256(archive.Bytes())
 copy(footer[8:40],sum[:])
 copy(footer[40:],packageMagic)
 name:=filepath.Join(t.TempDir(),"Servidor-flash-ra02-fixture.exe")
 if e=os.WriteFile(name,append(append([]byte("MZ synthetic"),archive.Bytes()...),footer...),0600);e!=nil { t.Fatal(e) }
 return name
}

// TestRA07 prefix includes this regression in the existing Windows/Linux
// contracts step, before downloading models or compiling the final EXE.
func TestRA07FlashRA02PackageSet(t *testing.T) {
 p,e:=readPackage(flashRA02Fixture(t,"complete"))
 if e!=nil { t.Fatalf("complete AVM1 + AVM2 package rejected: %v",e) }
 p.Close()
 for _,kind:=range []string{"ra01","missing-avm2","extra","wrong-case","empty","symlink"} {
  t.Run(kind,func(t *testing.T){
   p,e:=readPackage(flashRA02Fixture(t,kind))
   if e==nil { p.Close(); t.Fatal("invalid Flash set accepted") }
  })
 }
 p,e=readPackage(ra07Fixture(t,""))
 if e!=nil { t.Fatalf("package without Flash rejected: %v",e) }
 p.Close()
}

// Exercise the actual sealed package and surface the reader's precise,
// safe error code instead of hiding it behind the generic Unity audit.
func TestFlashRA02PackagedAdapterGate(t *testing.T) {
 path:=os.Getenv("FLASH_RA02_PACKAGE")
 if path=="" { t.Skip("only for the sealed Windows experimental package") }
 pins,err:=unityra.InstallProfiles()
 if err!=nil { t.Fatalf("compiled profiles: %v",err) }
 expected:=map[string]bool{"ra08-mono-x86":true,"ra08-mono-x64":true,"ra08-il2cpp-x64":true}
 if len(pins)!=len(expected) { t.Fatalf("compiled profiles count: %d",len(pins)) }
 for _,pin:=range pins {
  if !expected[pin.ID]||!unityra.IsExperimentalPin(pin) { t.Fatal("unexpected or non-experimental Unity profile") }
  delete(expected,pin.ID)
 }
 pkg,err:=readPackage(path)
 if err!=nil { t.Fatalf("full package reader: %v",err) }
 defer pkg.Close()
 for _,pin:=range pins {
  name:=unityra.ArchiveName(pin)
  if pkg.files[name]==nil||pkg.manifest.Files[name]!=pin.ArchiveSHA256 { t.Fatal("Unity profile archive missing or changed") }
 }
 if len(flashra.BuiltPins)!=4 { t.Fatalf("Flash compiled pins count: %d",len(flashra.BuiltPins)) }
 for _,name:=range []string{"ruffle.exe","LICENSE.md","adapter.swf","adapter-avm1.swf"} {
  h:=flashra.BuiltPins[name]
  if len(h)!=64||pkg.manifest.Files["flash-ra/"+name]!=h { t.Fatal("Flash runtime/adapter pin mismatch") }
 }
 a,err:=raAuditPackage(pkg,false)
 if err!=nil { t.Fatalf("package audit: %v",err) }
 if a.ExperimentalProfiles!=3||a.MonoProfiles!=0||a.IL2CPPProfiles!=0||!a.UnityEnabled { t.Fatalf("unexpected audit counts: %+v",a) }
 if _,err=raAuditPackage(pkg,true);err==nil||err.Error()!="AUDIT_UNITY_CERTIFICATION_INCOMPLETE" { t.Fatalf("strict release gate: %v",err) }
 t.Log("FLASH_RA02_COMPILED_POLICY_AND_PACKAGE_PASS")
}
