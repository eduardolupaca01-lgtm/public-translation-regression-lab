package unityra

import("bytes";"fmt";"strings";"testing")

func TestRA08Fix7ExperimentalFamilies(t *testing.T){
 for _,version:=range []string{"6000.3.10f1","6000.4.0b2","6000.1.1f1","6000.9.123p2"}{
  r:=Report{State:"candidate-detected",Family:"unity-6-and-later",Version:version,Backend:"Mono",Architecture:"x64"}
  if !experimentalReportVersion(r){t.Fatalf("experimental family denied: %s",version)}
  r.Backend="IL2CPP";if experimentalReportVersion(r){t.Fatal("Mono loader accepted IL2CPP")}
  r.Backend="Mono";r.Architecture="x86";if experimentalReportVersion(r){t.Fatal("unbuilt Unity6 ABI accepted")}
 }
 for _,version:=range []string{"2019.4.40f1","2020.1.1f1","2021.3.45f2","2022.2.1b2","2023.2.20f1"}{
  for _,arch:=range []string{"x86","x64"}{
   if !experimentalReportVersion(Report{Family:"modern",Version:version,Backend:"Mono",Architecture:arch}){t.Fatalf("modern family rejected: %s %s",version,arch)}
  }
 }
 for _,version:=range []string{"6000.4.0a2","7000.1.0f1","6000.4.0b2/escape","6000.4.0b2\n"}{
  if experimentalReportVersion(Report{Family:"unity-6-and-later",Version:version,Backend:"Mono",Architecture:"x64"}){t.Fatal("unknown/unsafe revision accepted")}
 }
 if p,e:=CertifiedProfiles();e!=nil||len(p)!=0{t.Fatal("experimental families must not become certificates")}
}

func TestRA08Fix7PaddedModernBundles(t *testing.T){
 for _,version:=range []string{"2020.3.48f1","2021.3.45f2","2022.3.50f1","2023.2.20f1","6000.4.0b2"}{
  for _,format:=range []uint32{7,8}{for _,end:=range []bool{false,true}{for _,mode:=range []uint32{0,2,3}{
   t.Run(fmt.Sprintf("%s/%d/%t/%d",version,format,end,mode),func(t *testing.T){
    b,want,_,_,_:=unity6BundleFixture(t,version,format,end,mode,"localization/example.csv")
    input:=bytes.NewReader(b);dir,e:=ReadUnityFSDirectory(input,int64(len(b)))
    if e!=nil||len(dir.Nodes)!=1{t.Fatalf("padded directory: %v",e)}
    got,e:=dir.ReadNode(input,int64(len(b)),dir.Nodes[0],1024)
    if e!=nil||!bytes.Equal(got,want){t.Fatalf("cross-block text: %v",e)}
   })
  }}}
 }
}

func TestRA08Fix7RejectionVocabulary(t *testing.T){
 for _,key:=range []string{"source_structure","model_error","model_shape","quality","output_structure","incomplete","surface","initialization","controls","model"}{
  got:=rejectionDetails(map[string]int{key:3})
  if strings.Contains(got,"INVALID")||!strings.Contains(got,key+": 3"){t.Fatalf("valid worker category rejected: %s",key)}
 }
 for _,counts:=range []map[string]int{{"private-path":1},{"quality":-1},{"model_error":2147483648}}{
  got:=rejectionDetails(counts)
  if !strings.Contains(got,"INVALID")||strings.Contains(got,"private-path"){t.Fatal("untrusted category leaked")}
 }
}
