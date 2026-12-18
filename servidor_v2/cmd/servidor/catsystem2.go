package main

import (
 "bytes"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "os/exec"
 "runtime"
 "path/filepath"
 "strings"
)

const catGameSHA="c638df3e1b0f27ed726e77f5c094e92d8bd54ae366b3814383a86466b2ba46dd"
const catReceiptName=".ia-catsystem2-install-v1"
const catSide="IA Traductora/.local/CatSystem2"
const catLauncher="CatSystem2 IA.exe"
const catAsset="catsystem2/CatSystem2 IA.exe"
const catProfile="kif-scene-v3"
const catSceneV2="kif-scene-v2"
const catPreviousProfile="native-string-v1"
const catLegacyProfile="kif-overlay-v1"

type catDetection struct { Root,Executable,SHA string; Archives,BaseEntries int; Verified bool }
func (p catDetection) summary() string {
 return fmt.Sprintf("CatSystem2 | KIF=%d | entradas base=%d | EXE x86 | perfil=%s | edición verificada=%t",p.Archives,p.BaseEntries,catProfile,p.Verified)
}
func catKIFHeader(path string)(int,error){
 f,e:=os.Open(path);if e!=nil{return 0,e};defer f.Close()
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular(){return 0,errors.New("IA_CATSYSTEM2_KIF_INVALIDO")}
 var b [8]byte;n,e:=f.Read(b[:]);if e!=nil||n!=8||string(b[:4])!="KIF\x00"{return 0,errors.New("IA_CATSYSTEM2_KIF_INVALIDO")}
 count:=int(binary.LittleEndian.Uint32(b[4:]));if count<1||count>100000||int64(8+count*72)>st.Size(){return 0,errors.New("IA_CATSYSTEM2_KIF_INDICE_INVALIDO")}
 return count,nil
}
func detectCatSystem2(exe string)(catDetection,error){
 var p catDetection
 abs,e:=filepath.Abs(exe);if e!=nil{return p,e};root:=filepath.Dir(abs)
 raw,e:=visualNovelRegularNoLink(abs,64<<20)
 if e!=nil||!bgiX86PE(raw)||!bytes.Contains(raw,[]byte("update??.INT"))||!bytes.Contains(raw,[]byte("CatScene")){return p,errors.New("IA_CATSYSTEM2_MOTOR_NO_RECONOCIDO")}
 dll,e:=visualNovelRegularNoLink(filepath.Join(root,"cs2conf.dll"),32<<20);if e!=nil||!bgiX86PE(dll){return p,errors.New("IA_CATSYSTEM2_CS2CONF_AUSENTE")}
 n,e:=catKIFHeader(filepath.Join(root,"scene.int"));if e!=nil{return p,errors.New("IA_CATSYSTEM2_SCENE_AUSENTE")}
 all,e:=os.ReadDir(root);if e!=nil{return p,e};num:=0
 for _,entry:=range all{
  name:=strings.ToLower(entry.Name())
  if name!="scene.int"&&!(len(name)==12&&strings.HasPrefix(name,"update")&&strings.HasSuffix(name,".int")&&name[6]>='0'&&name[6]<='9'&&name[7]>='0'&&name[7]<='9'){continue}
  if name=="update99.int"{continue}
  if _,e:=catKIFHeader(filepath.Join(root,entry.Name()));e!=nil{return p,errors.New("IA_CATSYSTEM2_KIF_INVALIDO")};num++
 }
 sha:=hash(raw)
 p=catDetection{Root:root,Executable:abs,SHA:sha,Archives:num,BaseEntries:n,Verified:sha==catGameSHA}
 return p,nil
}
type catReceipt struct {
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 GameEXE string `json:"game_exe"`
 GameSHA string `json:"game_sha256"`
 LauncherSHA string `json:"launcher_sha256"`
 EngineFiles map[string]string `json:"engine_files"`
}
func catReadReceipt(root string)(catReceipt,error){
 var rc catReceipt
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,catReceiptName),64<<10)
 if e!=nil||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-catsystem2-install-v1"||(rc.Profile!=catProfile&&rc.Profile!=catLegacyProfile&&rc.Profile!=catPreviousProfile&&rc.Profile!=catSceneV2)||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!=catGameSHA||len(rc.EngineFiles)!=len(bgiModelAssets){return rc,errors.New("IA_CATSYSTEM2_NO_INSTALADO")}
 return rc,nil
}
func catVerifyInstall(root string)(catReceipt,error){
 rc,e:=catReadReceipt(root);if e!=nil{return rc,e}
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,rc.GameEXE),64<<20)
 if e!=nil||hash(raw)!=rc.GameSHA{return rc,errors.New("IA_CATSYSTEM2_JUEGO_CAMBIADO")}
 raw,e=visualNovelRegularNoLink(filepath.Join(root,catLauncher),32<<20)
 if e!=nil||hash(raw)!=rc.LauncherSHA{return rc,errors.New("IA_CATSYSTEM2_LANZADOR_CAMBIADO")}
 return rc,nil
}
func catInstallPackage(game string,pkg *packageReader)error{
 p,e:=detectCatSystem2(game);if e!=nil{return e};if !p.Verified{return errors.New("IA_CATSYSTEM2_PERFIL_NO_VERIFICADO")}
 root:=p.Root
 if e:=catRequireClosed(p.Executable);e!=nil{return e}
 if e:=catRequireClosed(filepath.Join(root,catLauncher));e!=nil{return e}
 if old,e:=catVerifyInstall(root);e==nil{
  if old.Profile==catProfile{return errors.New("IA_CATSYSTEM2_YA_INSTALADO")}
  return catUpgrade(root,pkg,old)
 }
 for _,name:=range []string{catReceiptName,catLauncher,"update99.int",catSide+"/engine"}{
  if _,e:=os.Lstat(filepath.Join(root,filepath.FromSlash(name)));!os.IsNotExist(e){return errors.New("IA_CATSYSTEM2_ARCHIVO_PREVIO")}
 }
 launcher,e:=bgiReadPackageAsset(pkg,catAsset,32<<20);if e!=nil||!softpalX64PE(launcher){return errors.New("IA_CATSYSTEM2_LANZADOR_NO_EMPAQUETADO")}
 dirs:=[]string{};created:=[]string{}
 cleanup:=func(){for i:=len(created)-1;i>=0;i--{_ =os.Remove(created[i])};for i:=len(dirs)-1;i>=0;i--{_ =os.Remove(dirs[i])}}
 success:=false;defer func(){if !success{cleanup()}}()
 for _,dir:=range []string{"IA Traductora","IA Traductora/.local",catSide,catSide+"/engine",catSide+"/engine/models",catSide+"/engine/models/opus_en_es",catSide+"/engine/models/opus_ja_es"}{
  if _,e=bgiEnsureDirectory(root,dir,&dirs);e!=nil{return e}
 }
 rc:=catReceipt{Schema:"ia-catsystem2-install-v1",Profile:catProfile,GameEXE:filepath.Base(p.Executable),GameSHA:p.SHA,LauncherSHA:hash(launcher),EngineFiles:map[string]string{}}
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e}
  path,e:=visualNovelResolveUnderRoot(root,filepath.FromSlash(catSide+"/engine/"+name));if e!=nil{return e}
  if e=bgiWriteExclusive(path,raw,0600);e!=nil{return e}
  created=append(created,path);rc.EngineFiles[name]=hash(raw)
 }
 lp:=filepath.Join(root,catLauncher);if e=bgiWriteExclusive(lp,launcher,0700);e!=nil{return e};created=append(created,lp)
 raw,e:=json.Marshal(rc);if e!=nil{return e}
 if e=bgiWriteExclusive(filepath.Join(root,catReceiptName),raw,0600);e!=nil{return e}
 success=true;return nil
}
func catDiagnostic(root string)string{
 rc,e:=catVerifyInstall(root)
 if e!=nil{return "["+e.Error()+"]"}
 lines:=[]string{fmt.Sprintf("[IA_CATSYSTEM2_INSTALADO] perfil=%s | juego=%s | copia=%s | originales sin modificar por el instalador",rc.Profile,rc.GameEXE,rc.GameSHA[:12])}
 for _,item:=range []struct{file,tag,schema string}{
  {"auto-status.json","OPUS","ia-catsystem2-auto-status-v3"},{"live-status.json","LIVE","ia-catsystem2-scene-live-v3"},{"patch.json","PARCHE","ia-catsystem2-patch-v1"},{"worker.json","WORKER","ia-traductora-startup-v1"},{"session.json","SESION","ia-catsystem2-session-v1"},
 }{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(catSide),item.file),64<<10)
  if e!=nil{continue}
  var v map[string]interface{}
  if json.Unmarshal(raw,&v)!=nil||v["schema"]!=item.schema{continue}
  if profile,ok:=v["profile"].(string);ok&&profile!=rc.Profile{continue}
  // Only numeric counters, stable enum strings and hashes; never game dialogue.
  ok:=true
  for k,val:=range v{
   if len(k)>45{ok=false;break}
   switch x:=val.(type){case string:if len(x)>128||strings.ContainsAny(x,"\r\n"){ok=false};case float64,bool:default:ok=false}
  }
  if ok{lines=append(lines,"[IA_CATSYSTEM2_"+item.tag+"] "+string(raw))}
 }
 return strings.Join(lines,"\r\n")
}


// Only closed copies may be upgraded. Reuse the verified package asset
// manifest, preserve the translation memory, and publish the receipt last.
func catRequireClosed(game string)error{
 if runtime.GOOS!="windows"{return nil}
 raw,e:=exec.Command("tasklist.exe","/FI","IMAGENAME eq "+filepath.Base(game),"/FO","CSV","/NH").Output()
 if e!=nil{return errors.New("IA_CATSYSTEM2_PROCESOS_NO_VERIFICADOS")}
 if strings.Contains(strings.ToLower(string(raw)),"\""+strings.ToLower(filepath.Base(game))+"\","){return errors.New("IA_CATSYSTEM2_JUEGO_ABIERTO")}
 return nil
}
type catSwap struct{path,stage,backup string; moved,published bool}
func catUpgrade(root string,pkg *packageReader,old catReceipt)error{
 launcher,e:=bgiReadPackageAsset(pkg,catAsset,32<<20)
 if e!=nil||!softpalX64PE(launcher){return errors.New("IA_CATSYSTEM2_LANZADOR_NO_EMPAQUETADO")}
 next:=old;next.Profile=catProfile;next.LauncherSHA=hash(launcher);next.EngineFiles=map[string]string{}
 // A verified legacy install is the only permitted overwrite.
 for _,name:=range bgiModelAssets{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(catSide+"/engine/"+name)),512<<20)
  if e!=nil||hash(raw)!=old.EngineFiles[name]{return errors.New("IA_CATSYSTEM2_ASSET_CAMBIADO")}
 }
 swaps:=[]catSwap{}
 committed:=false
 defer func(){
  for i:=len(swaps)-1;i>=0;i--{
   v:=swaps[i]
   if committed{_ =os.Remove(v.backup)}else if v.moved{
    if v.published{_ =os.Remove(v.path)}
    _ =os.Rename(v.backup,v.path) // keep backup if Windows denies rollback
   }
   _ =os.Remove(v.stage)
  }
 }()
 stage:=func(path string,raw []byte)error{
  v:=catSwap{path:path,stage:path+".cat12-new",backup:path+".cat12-old"}
  if _,e:=os.Lstat(v.backup);!os.IsNotExist(e){return errors.New("IA_CATSYSTEM2_ACTUALIZACION_PENDIENTE")}
  if e:=bgiWriteExclusive(v.stage,raw,0600);e!=nil{return e}
  swaps=append(swaps,v);return nil
 }
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e}
  next.EngineFiles[name]=hash(raw)
  if next.EngineFiles[name]!=old.EngineFiles[name]{
   if e:=stage(filepath.Join(root,filepath.FromSlash(catSide+"/engine/"+name)),raw);e!=nil{return e}
  }
 }
 if next.LauncherSHA!=old.LauncherSHA{if e:=stage(filepath.Join(root,catLauncher),launcher);e!=nil{return e}}
 raw,e:=json.Marshal(next);if e!=nil{return e}
 if e:=stage(filepath.Join(root,catReceiptName),raw);e!=nil{return e}
 if e:=catRequireClosed(filepath.Join(root,old.GameEXE));e!=nil{return e}
 for i:=range swaps{
  v:=&swaps[i]
  if e:=os.Rename(v.path,v.backup);e!=nil{return e};v.moved=true
  if e:=os.Rename(v.stage,v.path);e!=nil{return e};v.published=true
 }
 committed=true;return nil
}
