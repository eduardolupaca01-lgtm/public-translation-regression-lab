package main
import("encoding/json";"os";"path/filepath")
const chimeReceiptName=".ia-chime-install-v2"
type chimeInstallReceipt struct{
 Schema string `json:"schema"`
 Motor int `json:"motor"`
 Revision string `json:"revision"`
 Game string `json:"game"`
 GameSHA string `json:"game_sha256"`
 CatalogSHA string `json:"catalog_sha256"`
 LauncherSHA string `json:"launcher_sha256"`
 PayloadSHA string `json:"opus_manifest_sha256"`
}
func chimeMakeReceipt(v chimeVariantSet,launcherSHA string)chimeInstallReceipt{
 return chimeInstallReceipt{chimeReceiptName[1:],21,chimeRevision3,"ReZERO-TPT.exe",chimeProbeExeSHA,v.SourceSHA,launcherSHA,chimeSHA([]byte(chimePayloadJSON))}
}
func chimeReadReceipt(root string)(chimeInstallReceipt,error){
 var x chimeInstallReceipt;p:=filepath.Join(root,chimeReceiptName)
 st,e:=os.Lstat(p);if e!=nil{return x,e};if !st.Mode().IsRegular()||st.Size()>8192{return x,chimeErr("RECEIPT_FOREIGN")}
 b,e:=os.ReadFile(p);if e!=nil{return x,e};if json.Unmarshal(b,&x)!=nil{return x,chimeErr("RECEIPT_INVALID")};return x,nil
}
func chimeVerifyReceipt(root string,v chimeVariantSet,launcherSHA string)error{
 x,e:=chimeReadReceipt(root);if e!=nil{return chimeErr("RECEIPT_MISSING_OR_INVALID")}
 if x!=chimeMakeReceipt(v,launcherSHA){return chimeErr("RECEIPT_MISMATCH")};return nil
}
func chimePriorReceipt(v chimeVariantSet,prior string)chimeInstallReceipt{
 x:=chimeMakeReceipt(v,prior);x.Revision="native-opus-v0.6";return x
}
func chimeReceiptAllowed(x chimeInstallReceipt,v chimeVariantSet,prior,newSHA string)bool{
 if prior==newSHA{return x==chimeMakeReceipt(v,newSHA)}
 if len(chimeV06LauncherSHA)==64&&prior==chimeV06LauncherSHA{return x==chimePriorReceipt(v,prior)}
 if len(chimeV07LauncherSHA)==64&&prior==chimeV07LauncherSHA{old:=chimeMakeReceipt(v,prior);old.Revision="native-opus-v0.7";return x==old}
 if len(chimeV08LauncherSHA)==64&&prior==chimeV08LauncherSHA{old:=chimeMakeReceipt(v,prior);old.Revision="native-opus-v0.8";return x==old}
 if len(chimeV09LauncherSHA)==64&&prior==chimeV09LauncherSHA{old:=chimeMakeReceipt(v,prior);old.Revision="native-opus-v0.9";return x==old}
 if len(chimeV11LauncherSHA)==64&&prior==chimeV11LauncherSHA{old:=chimeMakeReceipt(v,prior);old.Revision="native-opus-v0.11";return x==old}
 return false
}
func chimePublishReceipt(root string,v chimeVariantSet,launcherSHA,prior string)error{
 x:=chimeMakeReceipt(v,launcherSHA);b,e:=json.MarshalIndent(x,"","  ");if e!=nil{return e}
 p:=filepath.Join(root,chimeReceiptName)
 if old,e:=chimeReadReceipt(root);e==nil{if old==x{return nil};if !chimeReceiptAllowed(old,v,prior,launcherSHA){return chimeErr("RECEIPT_FOREIGN")}}else if !os.IsNotExist(e){return e}
 return chimeAtomic(p,b)
}
