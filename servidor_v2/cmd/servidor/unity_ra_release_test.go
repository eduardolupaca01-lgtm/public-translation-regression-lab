package main

import (
 "archive/zip"
 "bytes"
 "crypto/sha256"
 "encoding/binary"
 "encoding/json"
 "os"
 "path/filepath"
 "strings"
 "testing"
)
func ra07Fixture(t *testing.T,change string)string{
 t.Helper()
 entries:=map[string][]byte{}
 for _,n:=range []string{"IATraductora.exe","IATraductora.js","vxace-helper.exe","vxace/IATraductoraVXACE.rb",xpLauncherAsset,xpPluginAsset}{entries[n]=[]byte("test-"+n)}
 for _,n:=range webHostFiles{entries["webhost/"+n]=[]byte("test-"+n)}
 for _,n:=range mvJSONRequiredRuntime{entries[n]=[]byte("test-"+n)}
 for _,lang:=range []string{"ja","en"}{for _,n:=range []string{"model.bin","source.spm","target.spm","config.json","shared_vocabulary.json","OPUS_LICENSE.txt"}{entries["models/opus_"+lang+"_es/"+n]=[]byte("test-"+lang+n)}}
 if change=="missing"{delete(entries,"webhost/"+webHostFiles[0]);for _,n:=range webHostFiles{delete(entries,"webhost/"+n)}}
 checks:=map[string]string{}
 for n,b:=range entries{checks[n]=hash(b)}
 if change=="tamper"{checks["IATraductora.js"]=strings.Repeat("0",64)}
 if change=="unknown-profile"{entries["unity-ra/fake.zip"]=[]byte("synthetic");checks["unity-ra/fake.zip"]=hash(entries["unity-ra/fake.zip"])}
 var archive bytes.Buffer;z:=zip.NewWriter(&archive)
 for n,b:=range entries{w,e:=z.Create(n);if e!=nil{t.Fatal(e)};if _,e=w.Write(b);e!=nil{t.Fatal(e)}}
 w,e:=z.Create("manifest.json");if e!=nil{t.Fatal(e)}
 raw,e:=json.Marshal(packageManifest{Schema:packageSchema,Files:checks});if e!=nil{t.Fatal(e)}
 if _,e=w.Write(raw);e!=nil{t.Fatal(e)};if e=z.Close();e!=nil{t.Fatal(e)}
 footer:=make([]byte,56);binary.LittleEndian.PutUint64(footer,uint64(archive.Len()));sum:=sha256.Sum256(archive.Bytes());copy(footer[8:40],sum[:]);copy(footer[40:],packageMagic)
 path:=filepath.Join(t.TempDir(),"Servidor-test.exe");if e=os.WriteFile(path,append(append([]byte("MZ synthetic"),archive.Bytes()...),footer...),0600);e!=nil{t.Fatal(e)}
 return path
}
func TestRA07PackageAudit(t *testing.T){
 p,e:=readPackage(ra07Fixture(t,""));if e!=nil{t.Fatal(e)};defer p.Close()
 a,e:=raAuditPackage(p,false);if e!=nil||a.UnityEnabled||a.Mode!="integration-only"||a.VerifiedFiles<20{t.Fatalf("%+v %v",a,e)}
 if _,e=raAuditPackage(p,true);e==nil||e.Error()!="AUDIT_UNITY_CERTIFICATION_INCOMPLETE"{t.Fatalf("wrong strict gate outcome: %v",e)}
 output,e:=raCommand("unity-ra-package-audit","",ra07Fixture(t,""),true)
 if output!=""||e==nil||e.Error()!="AUDIT_UNITY_CERTIFICATION_INCOMPLETE"{t.Fatalf("wrong command gate outcome: %q %v",output,e)}
}
func TestRA07PackageAuditRejects(t *testing.T){
 for _,kind:=range []string{"tamper","missing"}{
  p,e:=readPackage(ra07Fixture(t,kind));if e!=nil{t.Fatal(e)}
  if _,e=raAuditPackage(p,false);e==nil{p.Close();t.Fatal("accepted "+kind)};p.Close()
 }
 if p,e:=readPackage(ra07Fixture(t,"unknown-profile"));e==nil{p.Close();t.Fatal("unknown Unity archive")}
}
