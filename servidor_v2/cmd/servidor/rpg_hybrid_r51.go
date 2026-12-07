package main

// Independent NW.js/Phaser-MV adapter. Only an explicitly recognized
// local entry point is patched. No game scripts, database or saves edited.
import (
 "bytes"
 _ "embed"
 "encoding/json"
 "errors"
 "os"
 "path/filepath"
 "regexp"
 "strings"
)

const hybridKind="Phaser/MV híbrido experimental"
const hybridBuild="RPG-HYBRID-R51-FIX6-20261207"
const hybridLegacyBuild="RPG-HYBRID-R51-20261206"
const hybridFix4Build="RPG-HYBRID-R51-FIX4-20261206"
const hybridFix5Build="RPG-HYBRID-R51-FIX5-20261206"
const hybridFix5Tag="<script src=\"js/ia-hybrid-r51.js?v=51.5\"></script>\n"
const hybridFix4Tag="<script src=\"js/ia-hybrid-r51.js?v=51.4\"></script>\n"
const hybridPending="IA_RPG_HIBRIDO_PHASER_MV_ADAPTADOR_PENDIENTE"
const hybridTag="<script src=\"js/ia-hybrid-r51.js?v=51.6\"></script>\n"
const hybridLegacyTag="<script src=\"js/ia-hybrid-r51.js\"></script>\n"
//go:embed hybrid_adapter.js
var hybridAdapter []byte
var hybridBoot=regexp.MustCompile(`(?i)<script\s+src=["']js/boot\.js(?:\?v=[0-9.]+)?["']\s*>\s*</script>`)
var hybridUI=regexp.MustCompile(`(?i)<div\s+id=["']uiLayer["']`)
type hybridReceipt struct{
 Schema string `json:"schema"`
 Build string `json:"build"`
 Before string `json:"before_sha256"`
 After string `json:"after_sha256"`
 Adapter string `json:"adapter_sha256"`
 Worker string `json:"worker_sha256"`
}
func hybridErr(s string)error{return errors.New("IA_RPG_HIBRIDO_"+s)}
func hybridRead(p string,limit int64)([]byte,error){
 if !ordinary(p)||!vxaceCloneOrdinaryPath(p){return nil,hybridErr("RUTA_NO_VERIFICADA")}
 st,e:=os.Stat(p);if e!=nil||st.Size()<=0||st.Size()>limit{return nil,hybridErr("RECURSO_INVALIDO")}
 b,e:=os.ReadFile(p);if e!=nil||int64(len(b))>limit{return nil,hybridErr("RECURSO_INVALIDO")};return b,nil
}
func hybridTarget(exe string)(string,error){
 abs,e:=filepath.Abs(exe);if e!=nil||!ordinary(abs)||!vxaceCloneOrdinaryPath(abs){return "",hybridErr("EXE_INVALIDO")}
 root:=filepath.Dir(abs)
 name:=strings.TrimSuffix(filepath.Base(abs),filepath.Ext(abs))
 if !strings.EqualFold(filepath.Ext(abs),".exe")||(!strings.EqualFold(name,filepath.Base(root))&&!strings.EqualFold(name,"Game")&&!strings.EqualFold(name,"nw")){return "",hybridErr("SELECCIONA_EXE_PRINCIPAL")}
 if !r48HybridRPG(root)||engineAt(root)!=""||engineAt(filepath.Join(root,"www"))!=""{return "",hybridErr("PERFIL_NO_ADMITIDO")}
 for _,p:=range []string{"nw.dll","www/js/core/ui.js","www/js/core/storage.js","www/js/boot.js"}{
  f:=filepath.Join(root,filepath.FromSlash(p))
  st,e:=os.Stat(f);if e!=nil||st.Size()<=0||!ordinary(f)||!vxaceCloneOrdinaryPath(f){return "",hybridErr("RECURSOS_INCOMPLETOS")}
 }
 b,e:=hybridRead(filepath.Join(root,"www","index.html"),1<<20)
 if e!=nil||len(hybridBoot.FindAllIndex(b,-1))!=1||!hybridUI.Match(b){return "",hybridErr("ARRANQUE_NO_ADMITIDO")}
 return root,nil
}
func hybridPatchIndex(b []byte)([]byte,error){return hybridPatchFor(b,hybridBuild)}
func hybridPatchFor(b []byte,build string)([]byte,error){
 tag:=hybridTag;if build==hybridLegacyBuild{tag=hybridLegacyTag}else if build==hybridFix4Build{tag=hybridFix4Tag}else if build==hybridFix5Build{tag=hybridFix5Tag}else if build!=hybridBuild{return nil,hybridErr("VERSION_NO_VERIFICADA")}
 if bytes.Contains(bytes.ToLower(b),[]byte("ia-hybrid-r51.js"))||len(hybridBoot.FindAllIndex(b,-1))!=1{return nil,hybridErr("ARRANQUE_AJENO")}
 at:=hybridBoot.FindIndex(b)[0]
 return bytes.Join([][]byte{b[:at],[]byte(tag),b[at:]},nil),nil
}
func hybridPaths(root string)(string,string,string,string){
 return filepath.Join(root,"www","index.html"),filepath.Join(root,"www","js","ia-hybrid-r51.js"),
 filepath.Join(root,brandFolder,"install","hybrid","index.original.html"),
 filepath.Join(root,brandFolder,"install","hybrid","receipt.json")
}
func hybridState(root string)(hybridReceipt,[]byte,[]byte,error){
 index,adapter,backup,receipt:=hybridPaths(root);var r hybridReceipt
 raw,e:=hybridRead(receipt,4096);if e!=nil||json.Unmarshal(raw,&r)!=nil||!hybridReceiptValid(r){return r,nil,nil,hybridErr("RECIBO_INVALIDO")}
 before,e:=hybridRead(backup,1<<20);if e!=nil||hash(before)!=r.Before{return r,nil,nil,hybridErr("RESPALDO_CAMBIADO")}
 after,e:=hybridPatchFor(before,r.Build);if e!=nil||hash(after)!=r.After{return r,nil,nil,hybridErr("RECIBO_INVALIDO")}
 source,e:=hybridRead(adapter,512<<10);if e!=nil||hash(source)!=r.Adapter{return r,nil,nil,hybridErr("ADAPTADOR_CAMBIADO")}
 current,e:=hybridRead(index,1<<20);if e!=nil||(hash(current)!=r.Before&&hash(current)!=r.After){return r,nil,nil,hybridErr("INDEX_CAMBIADO")}
 owner,e:=iaReadOwner(filepath.Join(root,brandFolder,"owner-v1.json"))
 if e!=nil||owner.Product!="SERVIDOR-IA-TRADUCTORA"||owner.WorkerSHA!=r.Worker{return r,nil,nil,hybridErr("PROPIEDAD_NO_VERIFICADA")}
 if e=hybridHash(hybridWorker(root),r.Worker);e!=nil{return r,nil,nil,e}
 return r,before,current,nil
}
func hybridLock(root string)(func(),error){
 p:=filepath.Join(root,brandFolder,"install","hybrid","operation.lock")
 if !vxaceCloneOrdinaryPath(filepath.Dir(p)){return nil,hybridErr("RUTA_NO_VERIFICADA")}
 if e:=createNew(p,[]byte("hybrid operation"));e!=nil{return nil,hybridErr("OPERACION_ACTIVA_O_PENDIENTE")}
 return func(){_ =os.Remove(p)},nil
}
func hybridInstall(exe string,pkg *packageReader)error{
 root,e:=hybridTarget(exe);if e!=nil{return e}
 index,adapter,backup,receipt:=hybridPaths(root)
 if present,e:=iaPathIsPresent(receipt);e!=nil{return e}else if present{
  unlock,e:=hybridLock(root);if e!=nil{return e};defer unlock()
  if e=hybridNoSession(root);e!=nil{return e}
  if transition,present,e:=hybridReadTransition(root);e!=nil{return e}else if present{return hybridApplyTransition(root,pkg,transition)}
  r,before,current,e:=hybridState(root);if e!=nil{return e}
  if e=hybridVerifyModels(root,pkg);e!=nil{return e}
  if r.Build!=hybridBuild||r.Worker!=pkg.manifest.Files["IATraductora.exe"]{
   return hybridStartTransition(root,pkg,r,before)
  }
  if hash(current)==r.After{return nil}
  after,e:=hybridPatchIndex(before);if e!=nil{return e}
  if e=xpReplaceBytes(filepath.Dir(receipt),index,after,r.After,r.Before);e!=nil{return e}
  if hashMustRead(index)!=r.After{return hybridErr("PUBLICACION_NO_VERIFICADA")};return nil
 }
 // Do not reuse an unknown adapter or backup, even if a previous attempt
 // was interrupted. Existing owned models/cache remain untouched.
 for _,p:=range []string{adapter,backup}{if present,e:=iaPathIsPresent(p);e!=nil||present{return hybridErr("ARCHIVO_PREEXISTENTE")}}
 before,e:=hybridRead(index,1<<20);if e!=nil{return e}
 after,e:=hybridPatchIndex(before);if e!=nil{return e}
 side,e:=prepareSidecar(root,pkg);if e!=nil{return e}
 if e=iaMakeSafeDirs(side,filepath.Join("install","hybrid"));e!=nil{return e}
 unlock,e:=hybridLock(root);if e!=nil{return e};defer unlock()
 if hashMustRead(index)!=hash(before){return hybridErr("INDEX_CAMBIADO")}
 r:=hybridReceipt{"ia-rpg-hybrid-v1",hybridBuild,hash(before),hash(after),hash(hybridAdapter),pkg.manifest.Files["IATraductora.exe"]}
 backed,wrote,committed:=false,false,false
 defer func(){
  // Only rollback newly-created, exact owned files before a receipt
  // exists. Never remove a foreign file or a completed journal.
  if !committed{
   if wrote&&hashMustRead(adapter)==r.Adapter{_ =os.Remove(adapter)}
   if backed&&hashMustRead(backup)==r.Before{_ =os.Remove(backup)}
  }
 }()
 if e=createNew(backup,before);e!=nil{return e};backed=true
 if e=createNew(adapter,hybridAdapter);e!=nil{return e};wrote=true
 raw,_:=json.MarshalIndent(r,"","  ")
 if e=createNew(receipt,raw);e!=nil{return e};committed=true
 // The durable receipt and original exist before the only game file edit.
 if hashMustRead(index)!=r.Before{return hybridErr("INDEX_CAMBIADO")}
 if e=writeAtomic(index,after);e!=nil{return e}
 if hashMustRead(index)!=r.After{return hybridErr("PUBLICACION_NO_VERIFICADA")}
 return nil
}
func hybridIdentity(exe string,pkg *packageReader)(string,error){
 root,e:=hybridTarget(exe);if e!=nil{return "",e}
 r,_,current,e:=hybridState(root);if e!=nil{return "",e}
 if _,present,e:=hybridReadTransition(root);present||e!=nil{return "",hybridErr("ACTUALIZACION_PENDIENTE")}
 if r.Build!=hybridBuild||hash(current)!=r.After||r.Worker!=pkg.manifest.Files["IATraductora.exe"]||hybridVerifyModels(root,pkg)!=nil{return "",hybridErr("VERSION_NO_VERIFICADA")}
 return hybridBuild+" SHA256="+r.Adapter,nil
}
func hybridRecover(exe string)error{
 root,e:=hybridTarget(exe);if e!=nil{return e}
 unlock,e:=hybridLock(root);if e!=nil{return e};defer unlock()
 if e=hybridNoSession(root);e!=nil{return e}
 if _,present,e:=hybridReadTransition(root);present||e!=nil{return hybridErr("ACTUALIZACION_PENDIENTE")}
 r,before,current,e:=hybridState(root);if e!=nil{return e}
 if hash(current)==r.Before{return nil}
 index,_,_,_:=hybridPaths(root)
 if e=xpReplaceBytes(filepath.Dir(hybridJournal(root)),index,before,r.Before,r.After);e!=nil{return e}
 if hashMustRead(index)!=r.Before{return hybridErr("RESTAURACION_NO_VERIFICADA")}
 return nil
}
