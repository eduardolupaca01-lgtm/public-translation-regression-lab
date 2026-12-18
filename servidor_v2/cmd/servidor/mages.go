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
const magesOriginalLauncher="Launcher.exe"
const magesOriginalLauncherSHA="70e86ddffcc9579c9fa3ad9a97aa6c5321d82182143358338b2546657d7bb5b0"
const magesGameSHA="a1a685068d017b34b08a15c4ea702e5507ce0c2c39be95652cb3aadb9b18c4cd"
const magesPackSHA="1cc9ecf37b5dd0d6607d396336ab58370a15f57b58b7574a5e78149ee6db1ec1"
const magesReceiptName=".ia-mages-install-v1"
const magesSide="IA Traductora/.local/MAGES"
const magesLauncher="MAGES IA.exe"
const magesAsset="mages/MAGES IA.exe"
const magesProfile="mages-sc3-native-v1"
const magesCoZSHA="574d8fad95f586ae79f7bb2a010cf4b7528f442b3fa401cbfb58a5c18b7a0788"
const magesBaseSHA="c80d5e67ad8d4c899c7b39b29d67f6d8f251a9618b6af73105982559baf195a5"
type magesDetection struct{Root,Executable,SHA string;Archives,Entries int;Verified bool;LauncherVerified bool}
func(p magesDetection)summary()string{return fmt.Sprintf("MAGES | MPK=%d | SC3=%d | EXE x86 | perfil=%s | parche ingles verificado=%t | Launcher.exe verificado=%t",p.Archives,p.Entries,magesProfile,p.Verified,p.LauncherVerified)}
func magesMPKCount(b []byte)(int,bool){
 if len(b)<64||!bytes.Equal(b[:4],[]byte{'M','P','K',0})||binary.LittleEndian.Uint32(b[4:])!=0x20000{return 0,false}
 n:=int(binary.LittleEndian.Uint32(b[8:]));return n,n>0&&n<=1024&&64+n*256<=len(b)
}
func detectMAGES(exe string)(magesDetection,error){
 var p magesDetection
 abs,e:=filepath.Abs(exe);if e!=nil{return p,e};root:=filepath.Dir(abs)
 if strings.EqualFold(filepath.Base(abs),magesOriginalLauncher){abs=filepath.Join(root,"Game.exe")}
 if !strings.EqualFold(filepath.Base(abs),"Game.exe"){return p,errors.New("IA_MAGES_MOTOR_NO_RECONOCIDO")}
 abs=filepath.Join(root,"Game.exe")
 raw,e:=visualNovelRegularNoLink(abs,64<<20)
 if e!=nil||!bgiX86PE(raw){return p,errors.New("IA_MAGES_MOTOR_NO_RECONOCIDO")}
 base,e:=visualNovelRegularNoLink(filepath.Join(root,"USRDIR","script.mpk"),32<<20)
 n,ok:=magesMPKCount(base)
 if e!=nil||!ok{return p,errors.New("IA_MAGES_MPK_BASE_AUSENTE")}
 eng,e:=visualNovelRegularNoLink(filepath.Join(root,"languagebarrier","enscript.mpk"),32<<20)
 ne,valid:=magesMPKCount(eng)
 if e!=nil||!valid{return p,errors.New("IA_MAGES_PARCHE_INGLES_AUSENTE")}
 dll,e:=visualNovelRegularNoLink(filepath.Join(root,"GATE","dinput8.dll"),32<<20)
 sha:=hash(raw)
 cozOK:=e==nil&&hash(dll)==magesCoZSHA
 original,e:=visualNovelRegularNoLink(filepath.Join(root,magesOriginalLauncher),8<<20)
 launcherOK:=e==nil&&bgiX86PE(original)&&hash(original)==magesOriginalLauncherSHA
 return magesDetection{Root:root,Executable:abs,SHA:sha,Archives:2,Entries:ne,LauncherVerified:launcherOK,Verified:sha==magesGameSHA&&cozOK&&launcherOK&&n==190&&ne==190&&hash(base)==magesBaseSHA&&hash(eng)==magesPackSHA},nil
}
type magesReceipt struct{Schema string `json:"schema"`;Profile string `json:"profile"`;GameEXE string `json:"game_exe"`;GameSHA string `json:"game_sha256"`;LauncherSHA string `json:"launcher_sha256"`;EngineFiles map[string]string `json:"engine_files"`}
func magesReadReceipt(root string)(magesReceipt,error){
 var rc magesReceipt
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,magesReceiptName),64<<10)
 if e!=nil||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-mages-install-v1"||rc.Profile!=magesProfile||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!=magesGameSHA||len(rc.EngineFiles)!=len(bgiModelAssets){return rc,errors.New("IA_MAGES_NO_INSTALADO")}
 return rc,nil
}
func magesVerifyInstall(root string)(magesReceipt,error){
 rc,e:=magesReadReceipt(root);if e!=nil{return rc,e}
 p,e:=detectMAGES(filepath.Join(root,rc.GameEXE))
 if e!=nil||!p.Verified{return rc,errors.New("IA_MAGES_JUEGO_CAMBIADO")}
 var raw []byte
 raw,e=visualNovelRegularNoLink(filepath.Join(root,magesLauncher),32<<20)
 if e!=nil||hash(raw)!=rc.LauncherSHA{return rc,errors.New("IA_MAGES_LANZADOR_CAMBIADO")}
 return rc,nil
}
func magesClosed(p magesDetection)error{
 // Use the common Windows closed-process verifier.
 if e:=catRequireClosed(p.Executable);e!=nil{return errors.New("IA_MAGES_JUEGO_ABIERTO")}
 if e:=catRequireClosed(filepath.Join(p.Root,magesOriginalLauncher));e!=nil{return errors.New("IA_MAGES_LAUNCHER_ABIERTO")}
 if e:=catRequireClosed(filepath.Join(p.Root,magesLauncher));e!=nil{return errors.New("IA_MAGES_JUEGO_ABIERTO")}
 return nil
}
func magesInstallPackage(game string,pkg *packageReader)error{
 p,e:=detectMAGES(game);if e!=nil{return e};if !p.Verified{return errors.New("IA_MAGES_PERFIL_NO_VERIFICADO")}
 if e=magesClosed(p);e!=nil{return e}
 root:=p.Root
 if old,e:=magesVerifyInstall(root);e==nil{return magesUpgrade(root,pkg,old)}
 for _,name:=range []string{magesReceiptName,magesLauncher,magesSide+"/engine"}{if _,e:=os.Lstat(filepath.Join(root,filepath.FromSlash(name)));!os.IsNotExist(e){return errors.New("IA_MAGES_ARCHIVO_PREVIO")}}
 launcher,e:=bgiReadPackageAsset(pkg,magesAsset,32<<20);if e!=nil||!softpalX64PE(launcher){return errors.New("IA_MAGES_LANZADOR_NO_EMPAQUETADO")}
 dirs:=[]string{};created:=[]string{};success:=false
 defer func(){if !success{for i:=len(created)-1;i>=0;i--{_ =os.Remove(created[i])};for i:=len(dirs)-1;i>=0;i--{_ =os.Remove(dirs[i])}}}()
 for _,dir:=range []string{"IA Traductora","IA Traductora/.local",magesSide,magesSide+"/engine",magesSide+"/engine/models",magesSide+"/engine/models/opus_en_es",magesSide+"/engine/models/opus_ja_es"}{if _,e=bgiEnsureDirectory(root,dir,&dirs);e!=nil{return e}}
 rc:=magesReceipt{Schema:"ia-mages-install-v1",Profile:magesProfile,GameEXE:filepath.Base(p.Executable),GameSHA:p.SHA,LauncherSHA:hash(launcher),EngineFiles:map[string]string{}}
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e};path,e:=visualNovelResolveUnderRoot(root,filepath.FromSlash(magesSide+"/engine/"+name));if e!=nil{return e}
  if e=bgiWriteExclusive(path,raw,0600);e!=nil{return e};created=append(created,path);rc.EngineFiles[name]=hash(raw)
 }
 lp:=filepath.Join(root,magesLauncher);if e=bgiWriteExclusive(lp,launcher,0700);e!=nil{return e};created=append(created,lp)
 raw,e:=json.Marshal(rc);if e!=nil{return e};if e=bgiWriteExclusive(filepath.Join(root,magesReceiptName),raw,0600);e!=nil{return e}
 success=true;return nil
}
func magesDiagnostic(root string)string{
 rc,e:=magesVerifyInstall(root);if e!=nil{return "["+e.Error()+"]"}
 lines:=[]string{fmt.Sprintf("[IA_MAGES_INSTALADO] perfil=%s | juego=%s | copia=%s | inicio=Launcher.exe | archivos originales intactos",rc.Profile,rc.GameEXE,rc.GameSHA[:12])}
 for _,item:=range []struct{file,tag,schema string}{{"live.json","LIVE","ia-mages-live-v1"},{"opus.json","OPUS","ia-mages-opus-v1"},{"worker.json","WORKER","ia-traductora-startup-v1"},{"session.json","SESION","ia-mages-session-v1"}}{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(magesSide),item.file),64<<10);if e!=nil{continue}
  var v map[string]interface{};if json.Unmarshal(raw,&v)!=nil||v["schema"]!=item.schema{continue}
  ok:=true;for k,val:=range v{if len(k)>45{ok=false;break};switch x:=val.(type){case string:if len(x)>128||strings.ContainsAny(x,"\r\n"){ok=false};case float64,bool:default:ok=false}}
  if ok{lines=append(lines,"[IA_MAGES_"+item.tag+"] "+string(raw))}
 }
 return strings.Join(lines,"\r\n")
}

type magesSwap struct{path,stage,backup string; moved,published bool}
func magesUpgrade(root string,pkg *packageReader,old magesReceipt)error{
 launcher,e:=bgiReadPackageAsset(pkg,magesAsset,32<<20)
 if e!=nil||!softpalX64PE(launcher){return errors.New("IA_MAGES_LANZADOR_NO_EMPAQUETADO")}
 next:=old;next.Profile=magesProfile;next.LauncherSHA=hash(launcher);next.EngineFiles=map[string]string{}
 // A verified legacy install is the only permitted overwrite.
 for _,name:=range bgiModelAssets{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(magesSide+"/engine/"+name)),512<<20)
  if e!=nil||hash(raw)!=old.EngineFiles[name]{return errors.New("IA_MAGES_ASSET_CAMBIADO")}
 }
 swaps:=[]magesSwap{}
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
  v:=magesSwap{path:path,stage:path+".mages14-new",backup:path+".mages14-old"}
  if _,e:=os.Lstat(v.backup);!os.IsNotExist(e){return errors.New("IA_MAGES_ACTUALIZACION_PENDIENTE")}
  if e:=bgiWriteExclusive(v.stage,raw,0600);e!=nil{return e}
  swaps=append(swaps,v);return nil
 }
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e}
  next.EngineFiles[name]=hash(raw)
  if next.EngineFiles[name]!=old.EngineFiles[name]{
   if e:=stage(filepath.Join(root,filepath.FromSlash(magesSide+"/engine/"+name)),raw);e!=nil{return e}
  }
 }
 if next.LauncherSHA!=old.LauncherSHA{if e:=stage(filepath.Join(root,magesLauncher),launcher);e!=nil{return e}}
 raw,e:=json.Marshal(next);if e!=nil{return e}
 if e:=stage(filepath.Join(root,magesReceiptName),raw);e!=nil{return e}
 if e:=catRequireClosed(filepath.Join(root,old.GameEXE));e!=nil{return e}
 if e:=catRequireClosed(filepath.Join(root,magesOriginalLauncher));e!=nil{return errors.New("IA_MAGES_LAUNCHER_ABIERTO")}
 for i:=range swaps{
  v:=&swaps[i]
  if e:=os.Rename(v.path,v.backup);e!=nil{return e};v.moved=true
  if e:=os.Rename(v.stage,v.path);e!=nil{return e};v.published=true
 }
 committed=true;return nil
}
