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
