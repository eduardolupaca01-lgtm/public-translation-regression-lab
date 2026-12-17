package main

import (
    "encoding/json"
    "os"
    "testing"
)

func TestSoftpalPackagedAssets(t *testing.T){
    file:=os.Getenv("IA_SOFTPAL_PACKAGE")
    if file==""{t.Skip("requires the packaged full Servidor.exe")}
    pkg,e:=readPackage(file)
    if e!=nil{t.Fatal(e)}
    defer pkg.Close()
    launcher:=pkg.files["softpal/SoftPAL IA.exe"]
    if launcher==nil{t.Fatal("missing SoftPAL launcher")}
    raw,e:=bgiReadPackageAsset(pkg,"softpal/SoftPAL IA.exe",32<<20)
    if e!=nil||!softpalX64PE(raw){t.Fatalf("invalid SoftPAL launcher: %v",e)}
    for _,name:=range bgiModelAssets {
        if pkg.files[name]==nil {t.Fatalf("missing OPUS engine asset: %s",name)}
    }
}
func TestSoftpalBatchResultRejectedWithoutMatchingSource(t *testing.T){
    orig,script,text,_:=softpalPatchFixture()
    plan,e:=softpalPlanRelocation(orig,script,text)
    if e!=nil{t.Fatal(e)}
    request,e:=softpalBuildRequest(plan,script,text)
    if e!=nil{t.Fatal(e)}
    t.Run("only valid source hash accepted",func(t *testing.T){
        tmp:=t.TempDir()
        path:=tmp+"/results.json"
        makeResult:=func(sha string){
            result:=softpalBatchOutput{
                Schema:"ia-softpal-results-v1",RequestSHA:sha,
                ScriptSHA:softpalHash(script),TextSHA:softpalHash(text),
                Translated:1,Skipped:2,
            }
            result.Translations=append(result.Translations,struct{
                Index int `json:"index"`
                Text string `json:"translated"`
            }{Index:0,Text:"Buenas noches."})
            data,_:=json.Marshal(result)
            os.WriteFile(path,data,0600)
        }
        makeResult("0")
        if _,_,_,e:=softpalReadResults(path,request,script,text,3);e==nil{
            t.Fatal("unverified result accepted")
        }
        makeResult(softpalHash(request))
        results,n,_,e:=softpalReadResults(path,request,script,text,3)
        if e!=nil||n!=1||results[0]!="Buenas noches."{t.Fatalf("valid result rejected: %v",e)}
    })
}
