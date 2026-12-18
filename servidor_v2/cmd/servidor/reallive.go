package main

import(
 "bytes"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "path/filepath"
 "strings"
)
const realliveGameSHA="92cd33cdca4cac6958548a84368e6bb5706ad21f5ffa934ddd7edfbe1033fee4"
const realliveSeenSHA="cd5cfc47d3010076f0ca4dbcc78f3b7ef5c7176758564b1bb428fbc0445fb59a"
const realliveReceiptName=".ia-reallive-install-v1"
const realliveSide="IA Traductora/.local/RealLive"
const realliveLauncher="REALLIVE IA.exe"
const realliveAsset="reallive/REALLIVE IA.exe"
const realliveProfile="reallive-quoted-slot-v1"
type realliveDetection struct{Root,Executable,SHA string;Entries int;Verified bool}
func(p realliveDetection)summary()string{return fmt.Sprintf("REALLIVE | Seen.txt=%d escenas | EXE x86 | perfil=%s | edicion inglesa verificada=%t",p.Entries,realliveProfile,p.Verified)}
func realliveSceneCount(b []byte)(int,bool){
 if len(b)<80000{return 0,false}
 n:=0
 type span struct{a,z uint64};var ranges []span
 for i:=0;i<80000;i+=8{
  off:=uint64(binary.LittleEndian.Uint32(b[i:]));size:=uint64(binary.LittleEndian.Uint32(b[i+4:]))
  if off==0&&size==0{continue}
  if off<80000||size<0x1d0||off+size>uint64(len(b))||binary.LittleEndian.Uint32(b[off:])!=0x1d0||binary.LittleEndian.Uint32(b[off+4:])!=10002{return 0,false}
  for _,r:=range ranges{if off<r.z&&r.a<off+size{return 0,false}}
  ranges=append(ranges,span{off,off+size});n++
 }
 return n,n>0
}
func detectREALLIVE(exe string)(realliveDetection,error){
 var p realliveDetection
 abs,e:=filepath.Abs(exe);if e!=nil{return p,e};root:=filepath.Dir(abs)
 if !strings.EqualFold(filepath.Base(abs),"SiglusEngine_Steam.exe"){return p,errors.New("IA_REALLIVE_MOTOR_NO_RECONOCIDO")}
 abs=filepath.Join(root,"SiglusEngine_Steam.exe")
 raw,e:=visualNovelRegularNoLink(abs,16<<20)
 if e!=nil||!bgiX86PE(raw){return p,errors.New("IA_REALLIVE_MOTOR_NO_RECONOCIDO")}
 seen,e:=visualNovelRegularNoLink(filepath.Join(root,"Seen.txt"),32<<20);n,ok:=realliveSceneCount(seen)
 if e!=nil||!ok{return p,errors.New("IA_REALLIVE_SEEN_INVALIDO")}
 dll,e:=visualNovelRegularNoLink(filepath.Join(root,"RealLiveSteam.dll"),8<<20)
 d3d,e2:=visualNovelRegularNoLink(filepath.Join(root,"rl_d3d.dll"),8<<20)
 cfg,e3:=visualNovelRegularNoLink(filepath.Join(root,"Gameexe.ini"),1<<20)
 sha:=hash(raw)
 verified:=sha==realliveGameSHA&&n==235&&hash(seen)==realliveSeenSHA&&e==nil&&hash(dll)=="5ab725d0c1024f8a82b56577a5947ce7fbba3e346affd1d78136c15e59363ab1"&&e2==nil&&hash(d3d)=="9b0924357874a8ca7ed163db460455da080eeae17493a64d6ed1cac9d64d9c9c"&&e3==nil&&bytes.Contains(cfg,[]byte("CLANNAD_ENHD"))&&bytes.Contains(cfg,[]byte("1.01e_steam"))
 return realliveDetection{Root:root,Executable:abs,SHA:sha,Entries:n,Verified:verified},nil
}
type realliveReceipt struct{Schema string `json:"schema"`;Profile string `json:"profile"`;GameEXE string `json:"game_exe"`;GameSHA string `json:"game_sha256"`;LauncherSHA string `json:"launcher_sha256"`;EngineFiles map[string]string `json:"engine_files"`}
func realliveReadReceipt(root string)(realliveReceipt,error){
 var rc realliveReceipt
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,realliveReceiptName),64<<10)
 if e!=nil||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-reallive-install-v1"||rc.Profile!=realliveProfile||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!=realliveGameSHA||len(rc.EngineFiles)!=len(bgiModelAssets){return rc,errors.New("IA_REALLIVE_NO_INSTALADO")}
 return rc,nil
}
func realliveVerifyInstall(root string)(realliveReceipt,error){
 rc,e:=realliveReadReceipt(root);if e!=nil{return rc,e}
 p,e:=detectREALLIVE(filepath.Join(root,rc.GameEXE))
 if e!=nil||!p.Verified{return rc,errors.New("IA_REALLIVE_JUEGO_CAMBIADO")}
 var raw []byte
 raw,e=visualNovelRegularNoLink(filepath.Join(root,realliveLauncher),32<<20)
 if e!=nil||hash(raw)!=rc.LauncherSHA{return rc,errors.New("IA_REALLIVE_LANZADOR_CAMBIADO")}
 return rc,nil
}
func realliveClosed(p realliveDetection)error{
 // Use the common Windows closed-process verifier.
 if e:=catRequireClosed(p.Executable);e!=nil{return errors.New("IA_REALLIVE_JUEGO_ABIERTO")}
 if e:=catRequireClosed(filepath.Join(p.Root,realliveLauncher));e!=nil{return errors.New("IA_REALLIVE_JUEGO_ABIERTO")}
 return nil
}
func realliveInstallPackage(game string,pkg *packageReader)error{
 p,e:=detectREALLIVE(game);if e!=nil{return e};if !p.Verified{return errors.New("IA_REALLIVE_PERFIL_NO_VERIFICADO")}
 if e=realliveClosed(p);e!=nil{return e}
 root:=p.Root
 if old,e:=realliveVerifyInstall(root);e==nil{return realliveUpgrade(root,pkg,old)}
 for _,name:=range []string{realliveReceiptName,realliveLauncher,realliveSide+"/engine"}{if _,e:=os.Lstat(filepath.Join(root,filepath.FromSlash(name)));!os.IsNotExist(e){return errors.New("IA_REALLIVE_ARCHIVO_PREVIO")}}
 launcher,e:=bgiReadPackageAsset(pkg,realliveAsset,32<<20);if e!=nil||!softpalX64PE(launcher){return errors.New("IA_REALLIVE_LANZADOR_NO_EMPAQUETADO")}
 dirs:=[]string{};created:=[]string{};success:=false
 defer func(){if !success{for i:=len(created)-1;i>=0;i--{_ =os.Remove(created[i])};for i:=len(dirs)-1;i>=0;i--{_ =os.Remove(dirs[i])}}}()
 for _,dir:=range []string{"IA Traductora","IA Traductora/.local",realliveSide,realliveSide+"/engine",realliveSide+"/engine/models",realliveSide+"/engine/models/opus_en_es",realliveSide+"/engine/models/opus_ja_es"}{if _,e=bgiEnsureDirectory(root,dir,&dirs);e!=nil{return e}}
 rc:=realliveReceipt{Schema:"ia-reallive-install-v1",Profile:realliveProfile,GameEXE:filepath.Base(p.Executable),GameSHA:p.SHA,LauncherSHA:hash(launcher),EngineFiles:map[string]string{}}
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e};path,e:=visualNovelResolveUnderRoot(root,filepath.FromSlash(realliveSide+"/engine/"+name));if e!=nil{return e}
  if e=bgiWriteExclusive(path,raw,0600);e!=nil{return e};created=append(created,path);rc.EngineFiles[name]=hash(raw)
 }
 lp:=filepath.Join(root,realliveLauncher);if e=bgiWriteExclusive(lp,launcher,0700);e!=nil{return e};created=append(created,lp)
 raw,e:=json.Marshal(rc);if e!=nil{return e};if e=bgiWriteExclusive(filepath.Join(root,realliveReceiptName),raw,0600);e!=nil{return e}
 success=true;return nil
}
func realliveDiagnostic(root string)string{
 rc,e:=realliveVerifyInstall(root);if e!=nil{return "["+e.Error()+"]"}
 lines:=[]string{fmt.Sprintf("[IA_REALLIVE_INSTALADO] perfil=%s | juego=%s | copia=%s | archivos originales intactos",rc.Profile,rc.GameEXE,rc.GameSHA[:12])}
 for _,item:=range []struct{file,tag,schema string}{{"live.json","LIVE","ia-reallive-live-v1"},{"opus.json","OPUS","ia-reallive-opus-v1"},{"worker.json","WORKER","ia-traductora-startup-v1"},{"session.json","SESION","ia-reallive-session-v1"}}{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(realliveSide),item.file),64<<10);if e!=nil{continue}
  var v map[string]interface{};if json.Unmarshal(raw,&v)!=nil||v["schema"]!=item.schema{continue}
  ok:=true;for k,val:=range v{if len(k)>45{ok=false;break};switch x:=val.(type){case string:if len(x)>128||strings.ContainsAny(x,"\r\n"){ok=false};case float64,bool:default:ok=false}}
  if ok{lines=append(lines,"[IA_REALLIVE_"+item.tag+"] "+string(raw))}
 }
 return strings.Join(lines,"\r\n")
}

type realliveSwap struct{path,stage,backup string; moved,published bool}
func realliveUpgrade(root string,pkg *packageReader,old realliveReceipt)error{
 launcher,e:=bgiReadPackageAsset(pkg,realliveAsset,32<<20)
 if e!=nil||!softpalX64PE(launcher){return errors.New("IA_REALLIVE_LANZADOR_NO_EMPAQUETADO")}
 next:=old;next.Profile=realliveProfile;next.LauncherSHA=hash(launcher);next.EngineFiles=map[string]string{}
 // A verified legacy install is the only permitted overwrite.
 for _,name:=range bgiModelAssets{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(realliveSide+"/engine/"+name)),512<<20)
  if e!=nil||hash(raw)!=old.EngineFiles[name]{return errors.New("IA_REALLIVE_ASSET_CAMBIADO")}
 }
 swaps:=[]realliveSwap{}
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
  v:=realliveSwap{path:path,stage:path+".reallive15-new",backup:path+".reallive15-old"}
  if _,e:=os.Lstat(v.backup);!os.IsNotExist(e){return errors.New("IA_REALLIVE_ACTUALIZACION_PENDIENTE")}
  if e:=bgiWriteExclusive(v.stage,raw,0600);e!=nil{return e}
  swaps=append(swaps,v);return nil
 }
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e}
  next.EngineFiles[name]=hash(raw)
  if next.EngineFiles[name]!=old.EngineFiles[name]{
   if e:=stage(filepath.Join(root,filepath.FromSlash(realliveSide+"/engine/"+name)),raw);e!=nil{return e}
  }
 }
 if next.LauncherSHA!=old.LauncherSHA{if e:=stage(filepath.Join(root,realliveLauncher),launcher);e!=nil{return e}}
 raw,e:=json.Marshal(next);if e!=nil{return e}
 if e:=stage(filepath.Join(root,realliveReceiptName),raw);e!=nil{return e}
 if e:=catRequireClosed(filepath.Join(root,old.GameEXE));e!=nil{return e}
 for i:=range swaps{
  v:=&swaps[i]
  if e:=os.Rename(v.path,v.backup);e!=nil{return e};v.moved=true
  if e:=os.Rename(v.stage,v.path);e!=nil{return e};v.published=true
 }
 committed=true;return nil
}
