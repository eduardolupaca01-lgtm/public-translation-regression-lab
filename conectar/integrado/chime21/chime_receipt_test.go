package main
import("encoding/json";"os";"path/filepath";"testing")
func TestChimeV06ReceiptMigration(t *testing.T){
 v:=chimeVariantSet{SourceSHA:chimeSHA([]byte("synthetic catalogue"))}
 newSHA:=chimeSHA([]byte("synthetic new launcher"))
 old:=chimePriorReceipt(v,chimeV06LauncherSHA)
 if !chimeReceiptAllowed(old,v,chimeV06LauncherSHA,newSHA){t.Fatal("verified previous receipt refused")}
 bad:=old;bad.CatalogSHA=chimeSHA([]byte("other catalogue"))
 if chimeReceiptAllowed(bad,v,chimeV06LauncherSHA,newSHA){t.Fatal("foreign receipt accepted")}
 root:=t.TempDir();p:=filepath.Join(root,chimeReceiptName)
 b,e:=json.Marshal(old);if e!=nil{t.Fatal(e)}
 if e=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
 if e=chimePublishReceipt(root,v,newSHA,chimeV06LauncherSHA);e!=nil{t.Fatal(e)}
 if e=chimeVerifyReceipt(root,v,newSHA);e!=nil{t.Fatal(e)}
}

func TestChimeV07ReceiptMigration(t *testing.T){
 v:=chimeVariantSet{SourceSHA:chimeSHA([]byte("neutral synthetic catalogue"))}
 newSHA:=chimeSHA([]byte("new launcher"))
 old:=chimeMakeReceipt(v,chimeV07LauncherSHA);old.Revision="native-opus-v0.7"
 if !chimeReceiptAllowed(old,v,chimeV07LauncherSHA,newSHA){t.Fatal("V07 receipt refused")}
 bad:=old;bad.LauncherSHA=chimeSHA([]byte("foreign launcher"))
 if chimeReceiptAllowed(bad,v,chimeV07LauncherSHA,newSHA){t.Fatal("foreign receipt accepted")}
 root:=t.TempDir();p:=filepath.Join(root,chimeReceiptName)
 b,e:=json.Marshal(old);if e!=nil{t.Fatal(e)}
 if e=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
 if e=chimePublishReceipt(root,v,newSHA,chimeV07LauncherSHA);e!=nil{t.Fatal(e)}
 if e=chimeVerifyReceipt(root,v,newSHA);e!=nil{t.Fatal(e)}
}

func TestChimeV08ReceiptMigration(t *testing.T){
 v:=chimeVariantSet{SourceSHA:chimeSHA([]byte("neutral synthetic catalogue"))}
 newSHA:=chimeSHA([]byte("new launcher"))
 old:=chimeMakeReceipt(v,chimeV08LauncherSHA);old.Revision="native-opus-v0.8"
 if !chimeReceiptAllowed(old,v,chimeV08LauncherSHA,newSHA){t.Fatal("V08 receipt refused")}
 bad:=old;bad.LauncherSHA=chimeSHA([]byte("foreign launcher"))
 if chimeReceiptAllowed(bad,v,chimeV08LauncherSHA,newSHA){t.Fatal("foreign receipt accepted")}
 root:=t.TempDir();p:=filepath.Join(root,chimeReceiptName)
 b,e:=json.Marshal(old);if e!=nil{t.Fatal(e)}
 if e=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
 if e=chimePublishReceipt(root,v,newSHA,chimeV08LauncherSHA);e!=nil{t.Fatal(e)}
 if e=chimeVerifyReceipt(root,v,newSHA);e!=nil{t.Fatal(e)}
}

func TestChimeV09ReceiptMigration(t *testing.T){
 v:=chimeVariantSet{SourceSHA:chimeSHA([]byte("neutral synthetic catalogue"))}
 newSHA:=chimeSHA([]byte("new launcher"))
 old:=chimeMakeReceipt(v,chimeV09LauncherSHA);old.Revision="native-opus-v0.9"
 if !chimeReceiptAllowed(old,v,chimeV09LauncherSHA,newSHA){t.Fatal("V09 receipt refused")}
 bad:=old;bad.LauncherSHA=chimeSHA([]byte("foreign launcher"))
 if chimeReceiptAllowed(bad,v,chimeV09LauncherSHA,newSHA){t.Fatal("foreign receipt accepted")}
 root:=t.TempDir();p:=filepath.Join(root,chimeReceiptName)
 b,e:=json.Marshal(old);if e!=nil{t.Fatal(e)}
 if e=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
 if e=chimePublishReceipt(root,v,newSHA,chimeV09LauncherSHA);e!=nil{t.Fatal(e)}
 if e=chimeVerifyReceipt(root,v,newSHA);e!=nil{t.Fatal(e)}
}

func TestChimeV11ReceiptMigration(t *testing.T){
 v:=chimeVariantSet{SourceSHA:chimeSHA([]byte("neutral synthetic catalogue"))}
 newSHA:=chimeSHA([]byte("new launcher"))
 old:=chimeMakeReceipt(v,chimeV11LauncherSHA);old.Revision="native-opus-v0.11"
 if !chimeReceiptAllowed(old,v,chimeV11LauncherSHA,newSHA){t.Fatal("V11 receipt refused")}
 bad:=old;bad.LauncherSHA=chimeSHA([]byte("foreign launcher"))
 if chimeReceiptAllowed(bad,v,chimeV11LauncherSHA,newSHA){t.Fatal("foreign receipt accepted")}
 root:=t.TempDir();p:=filepath.Join(root,chimeReceiptName)
 b,e:=json.Marshal(old);if e!=nil{t.Fatal(e)}
 if e=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
 if e=chimePublishReceipt(root,v,newSHA,chimeV11LauncherSHA);e!=nil{t.Fatal(e)}
 if e=chimeVerifyReceipt(root,v,newSHA);e!=nil{t.Fatal(e)}
}
