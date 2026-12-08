package main

// Only the R51 hybrid installation is migrated. Preserve the original
// index backup, model files, SQLite memory, saves and unrelated assets.
import(
 "encoding/json"
 "os"
 "path/filepath"
 "regexp"
 "strings"
)
var hybridPriorAdapterAllowed=func(sum string)bool{
 return sum=="69a99d0080752d8a183cb8273145faad9197a445d882ae96a317a4996a84bcc0"||
        sum=="16f38f691cf29622d28f516d9e5da1e0021f0ad16bdafad73bc0e9e045c0f263"
}
var hybridSHA=regexp.MustCompile(`^[0-9a-f]{64}$`)
var hybridSessionFile=regexp.MustCompile(`^hybrid-[a-f0-9]{32}\.json$`)
type hybridTransition struct{
 Schema string `json:"schema"`
 From hybridReceipt `json:"from"`
 To hybridReceipt `json:"to"`
}
func hybridReceiptValid(r hybridReceipt)bool{
 if r.Schema!="ia-rpg-hybrid-v1"||!hybridSHA.MatchString(r.Before)||!hybridSHA.MatchString(r.After)||!hybridSHA.MatchString(r.Worker){return false}
 return (r.Build==hybridLegacyBuild&&hybridPriorAdapterAllowed(r.Adapter))||(r.Build==hybridFix4Build&&(r.Adapter=="1dd2334a4c229555f93d9a5a0259ec9cc6af208058c421689d7217229d0ddd66"||r.Adapter=="49f64c23741736425588fe2cfd9e45a6d4c46f3843e55328f27c31927a1e722f"))||(r.Build==hybridFix5Build&&(r.Adapter=="cf4579799a3b1ac528b75c97ee2efd6b288b59a3f621bde3fa17705b4fcc5a74"||r.Adapter=="a466a2c84ffe28f12d98b7a8cb210d5570f16b80a2171b25ab17a68a49d0dd2b"))||(r.Build==hybridBuild&&r.Adapter==hash(hybridAdapter))
}
func hybridWorker(root string)string{return filepath.Join(root,brandFolder,".local","Rpg","engine","IATraductora.exe")}
func hybridJournal(root string)string{return filepath.Join(root,brandFolder,"install","hybrid","receipt.json")}
func hybridTransitionPath(root string)string{return filepath.Join(filepath.Dir(hybridJournal(root)),"adapter-update-v2.json")}
func hybridHash(p,want string)error{
 if !ordinary(p)||!vxaceCloneOrdinaryPath(p){return hybridErr("ARCHIVO_NO_VERIFICADO")}
 for dir:=filepath.Dir(p);;dir=filepath.Dir(dir){
  if !vxaceCloneOrdinaryPath(dir){return hybridErr("RUTA_NO_VERIFICADA")}
  if filepath.Dir(dir)==dir{break}
 }
 actual,e:=digestFile(p);if e!=nil||actual!=want{return hybridErr("SHA_NO_COINCIDE")}
 return nil
}
func hybridNoSession(root string)error{
 folder:=filepath.Dir(filepath.Dir(hybridWorker(root)))
 entries,e:=os.ReadDir(folder);if e!=nil{return hybridErr("SESION_NO_VERIFICADA")}
 for _,item:=range entries{if hybridSessionFile.MatchString(item.Name()){return hybridErr("SESION_ACTIVA_O_PENDIENTE")}}
 return nil
}
func hybridVerifyModels(root string,pkg *packageReader)error{
 side:=filepath.Join(root,brandFolder)
 owner,e:=iaReadOwner(filepath.Join(side,"owner-v1.json"))
 if e!=nil||owner.Product!="SERVIDOR-IA-TRADUCTORA"||owner.PluginSHA!=pkg.manifest.Files["IATraductora.js"]{return hybridErr("PROPIEDAD_NO_VERIFICADA")}
 count:=0
 for name,want:=range pkg.manifest.Files{
  if !strings.HasPrefix(name,"models/"){continue}
  if !safeFile(name)||hybridHash(filepath.Join(filepath.Dir(hybridWorker(root)),filepath.FromSlash(name)),want)!=nil{return hybridErr("MODELO_NO_VERIFICADO")}
  count++
 }
 if count<6{return hybridErr("MODELOS_INCOMPLETOS")}
 return nil
}
func hybridReadTransition(root string)(hybridTransition,bool,error){
 var t hybridTransition
 file:=hybridTransitionPath(root);if _,e:=os.Lstat(file);os.IsNotExist(e){return t,false,nil}else if e!=nil{return t,false,e}
 b,e:=hybridRead(file,8192)
 if e!=nil||json.Unmarshal(b,&t)!=nil||t.Schema!="ia-hybrid-adapter-update-v2"||!hybridReceiptValid(t.From)||!hybridReceiptValid(t.To)||
 t.To.Build!=hybridBuild||t.From.Before!=t.To.Before||t.From==t.To{return t,true,hybridErr("ACTUALIZACION_RECIBO_INVALIDO")}
 return t,true,nil
}
func hybridBackup(root,name string,b []byte,want string)error{
 if hash(b)!=want{return hybridErr("ACTUALIZACION_RESPALDO_INVALIDO")}
 side:=filepath.Join(root,brandFolder)
 rel:=filepath.Join("install","hybrid","updates")
 if e:=iaMakeSafeDirs(side,rel);e!=nil{return e}
 p:=filepath.Join(side,rel,name)
 if ordinary(p){return hybridHash(p,want)}
 if e:=createNew(p,b);e!=nil{return e};return hybridHash(p,want)
}
func hybridStartTransition(root string,pkg *packageReader,r hybridReceipt,before []byte)error{
 index,adapter,_,_:=hybridPaths(root)
 _=index
 next,e:=hybridPatchIndex(before);if e!=nil{return e}
 t:=hybridTransition{"ia-hybrid-adapter-update-v2",r,hybridReceipt{"ia-rpg-hybrid-v1",hybridBuild,r.Before,hash(next),hash(hybridAdapter),pkg.manifest.Files["IATraductora.exe"]}}
 old,e:=hybridRead(adapter,512<<10);if e!=nil{return e}
 if e=hybridBackup(root,r.Adapter+".js",old,r.Adapter);e!=nil{return e}
 oldWorker,e:=hybridRead(hybridWorker(root),120<<20);if e!=nil{return e}
 if e=hybridBackup(root,r.Worker+".exe",oldWorker,r.Worker);e!=nil{return e}
 raw,_:=json.MarshalIndent(t,"","  ")
 if e=createNew(hybridTransitionPath(root),raw);e!=nil{return e}
 return hybridApplyTransition(root,pkg,t)
}
func hybridApplyTransition(root string,pkg *packageReader,t hybridTransition)error{
 if t.To.Worker!=pkg.manifest.Files["IATraductora.exe"]||t.To.Adapter!=hash(hybridAdapter){return hybridErr("ACTUALIZACION_VERSION_DISTINTA")}
 if e:=hybridVerifyModels(root,pkg);e!=nil{return e}
 index,adapter,backup,receipt:=hybridPaths(root)
 journal:=filepath.Dir(receipt)
 original,e:=hybridRead(backup,1<<20);if e!=nil||hash(original)!=t.From.Before{return hybridErr("RESPALDO_CAMBIADO")}
 prior,e:=hybridPatchFor(original,t.From.Build);if e!=nil||hash(prior)!=t.From.After{return hybridErr("ACTUALIZACION_ORIGEN_INVALIDO")}
 after,e:=hybridPatchIndex(original);if e!=nil||hash(after)!=t.To.After{return hybridErr("ACTUALIZACION_DESTINO_INVALIDO")}
 rraw,e:=hybridRead(receipt,4096);var r hybridReceipt
 if e!=nil||json.Unmarshal(rraw,&r)!=nil||(r!=t.From&&r!=t.To){return hybridErr("ACTUALIZACION_RECIBO_INVALIDO")}
 oldPath:=filepath.Join(journal,"updates")
 if hybridHash(filepath.Join(oldPath,t.From.Adapter+".js"),t.From.Adapter)!=nil||hybridHash(filepath.Join(oldPath,t.From.Worker+".exe"),t.From.Worker)!=nil{return hybridErr("ACTUALIZACION_RESPALDO_INVALIDO")}
 current,e:=hybridRead(index,1<<20);if e!=nil{return e}
 indexSHA:=hash(current);if indexSHA!=t.From.Before&&indexSHA!=t.From.After&&indexSHA!=t.To.After{return hybridErr("INDEX_CAMBIADO")}
 body,e:=hybridRead(adapter,512<<10);if e!=nil{return e}
 adapterSHA:=hash(body);if adapterSHA!=t.From.Adapter&&adapterSHA!=t.To.Adapter{return hybridErr("ADAPTADOR_CAMBIADO")}
 worker:=hybridWorker(root);workerSHA,e:=digestFile(worker)
 if e!=nil||(workerSHA!=t.From.Worker&&workerSHA!=t.To.Worker)||hybridHash(worker,workerSHA)!=nil{return hybridErr("MOTOR_CAMBIADO")}
 ownerFile:=filepath.Join(root,brandFolder,"owner-v1.json")
 owner,e:=iaReadOwner(ownerFile);if e!=nil||(owner.WorkerSHA!=t.From.Worker&&owner.WorkerSHA!=t.To.Worker){return hybridErr("PROPIEDAD_NO_VERIFICADA")}
 // All mutations below are exact old/new owned files. The journal is
 // durable and supports resuming after each individual replacement.
 if workerSHA!=t.To.Worker{
  b,e:=readZip(pkg.files["IATraductora.exe"],120*1024*1024);if e!=nil||hash(b)!=t.To.Worker{return hybridErr("MOTOR_PAQUETE_INVALIDO")}
  if e=xpReplaceBytes(journal,worker,b,t.To.Worker,workerSHA);e!=nil{return e}
 }
 if adapterSHA!=t.To.Adapter{if e=xpReplaceBytes(journal,adapter,hybridAdapter,t.To.Adapter,adapterSHA);e!=nil{return e}}
 if owner.WorkerSHA!=t.To.Worker{
  old,e:=hybridRead(ownerFile,4096);if e!=nil{return e}
  owner.WorkerSHA=t.To.Worker;next,_:=json.MarshalIndent(owner,"","  ")
  if e=xpReplaceBytes(journal,ownerFile,next,hash(next),hash(old));e!=nil{return e}
 }
 if r!=t.To{
  next,_:=json.MarshalIndent(t.To,"","  ")
  if e=xpReplaceBytes(journal,receipt,next,hash(next),hash(rraw));e!=nil{return e}
 }
 if indexSHA!=t.To.After{if e=xpReplaceBytes(journal,index,after,t.To.After,indexSHA);e!=nil{return e}}
 done,_,now,e:=hybridState(root);if e!=nil||done!=t.To||hash(now)!=t.To.After{return hybridErr("ACTUALIZACION_NO_VERIFICADA")}
 return os.Remove(hybridTransitionPath(root))
}
