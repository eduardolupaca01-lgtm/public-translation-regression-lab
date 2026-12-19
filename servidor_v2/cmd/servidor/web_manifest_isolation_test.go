package main

import (
 "fmt"
 "strings"
 "testing"
)
func TestWebManifestIsolationFromOtherMotors(t *testing.T){
 files:=map[string]string{}
 files["IATraductora.exe"]=strings.Repeat("a",64)
 for _,lang:=range []string{"opus_en_es","opus_ja_es"}{for _,name:=range []string{"model.bin","source.spm","target.spm","config.json","shared_vocabulary.json","source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt"}{files["models/"+lang+"/"+name]=strings.Repeat("a",64)}}
 for _,name:=range webHostFiles{files["webhost/"+name]=strings.Repeat("b",64)}
 files["nexas/NeXAS IA.exe"]=strings.Repeat("c",64)
 files["reallive/REALLIVE IA.exe"]=strings.Repeat("c",64)
 for i:=0;i<80;i++{files[fmt.Sprintf("other-engine/%d.bin",i)]=strings.Repeat("d",64)}
 selected,e:=webOwnEngineHashes(files);if e!=nil{t.Fatal(e)}
 if len(selected)!=17+len(webHostFiles)||len(selected)>65{t.Fatal("WEB receipt depends on other engines")}
 for n:=range selected{if strings.Contains(n," ")||strings.HasPrefix(n,"other-engine/"){t.Fatal("foreign asset",n)}}
 delete(files,"IATraductora.exe")
 if _,e:=webOwnEngineHashes(files);e==nil{t.Fatal("missing worker accepted")}
}
