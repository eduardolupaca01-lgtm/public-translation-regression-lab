package main

import(
 "bytes"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "strings"
)
const qlieGameSHA="aec925897646253f1e03d8dd90158735559afcf6bd05b5a18cb6d10b0c132a6f"
const qliePackSHA="9c9d8b358833972adf055f88c905aab1e3bf73e4778cb836311de0b335277225"
const qlieReceiptName=".ia-qlie-install-v1"
const qlieSide="IA Traductora/.local/QLIE"
const qlieLauncher="QLIE IA.exe"
const qlieAsset="qlie/QLIE IA.exe"
const qlieProfile="qlie-ansi-draw-v1"
type qlieDetection struct{Root,Executable,SHA string;Archives,Entries int;Verified bool}
func(p qlieDetection)summary()string{return fmt.Sprintf("QLIE | PACK=%d | entradas ingles=%d | EXE x86 | perfil=%s | edición verificada=%t",p.Archives,p.Entries,qlieProfile,p.Verified)}
func qlieFooter(path string)(string,int,error){
 st,e:=os.Lstat(path);if e!=nil||!st.Mode().IsRegular()||st.Size()<28{return "",0,errors.New("IA_QLIE_PACK_INVALIDO")}
 f,e:=os.Open(path);if e!=nil{return "",0,e};defer f.Close()
 var b [28]byte
 if _,e=f.Seek(-28,io.SeekEnd);e!=nil{return "",0,e};if _,e=io.ReadFull(f,b[:]);e!=nil{return "",0,e}
 ver:=string(bytes.TrimRight(b[:16],"\x00"));n:=int(binary.LittleEndian.Uint32(b[16:]));off:=binary.LittleEndian.Uint64(b[20:])
 if (ver!="FilePackVer1.0"&&ver!="FilePackVer2.0"&&ver!="FilePackVer3.0"&&ver!="FilePackVer3.1")||n<1||n>100000||off>=uint64(st.Size()-28){return "",0,errors.New("IA_QLIE_PACK_INDICE")}
 return ver,n,nil
}
func detectQLIE(exe string)(qlieDetection,error){
 var p qlieDetection
 abs,e:=filepath.Abs(exe);if e!=nil{return p,e};root:=filepath.Dir(abs)
 raw,e:=visualNovelRegularNoLink(abs,64<<20)
 if e!=nil||!bgiX86PE(raw)||!bytes.Contains(raw,[]byte("filepackver3.0"))||!bytes.Contains(raw,[]byte("TImoScript")){return p,errors.New("IA_QLIE_MOTOR_NO_RECONOCIDO")}
 gd:=filepath.Join(root,"GameData");base,_,e:=qlieFooter(filepath.Join(gd,"data0.pack"));if e!=nil||base!="FilePackVer3.0"{return p,errors.New("IA_QLIE_PACK_BASE_AUSENTE")}
 all,e:=os.ReadDir(gd);if e!=nil{return p,e};archives:=0
 for _,entry:=range all{if strings.HasPrefix(strings.ToLower(entry.Name()),"data")&&strings.HasSuffix(strings.ToLower(entry.Name()),".pack"){if _,_,e=qlieFooter(filepath.Join(gd,entry.Name()));e!=nil{return p,e};archives++}}
 version,n,_:=qlieFooter(filepath.Join(gd,"data10.pack"))
 src,e:=visualNovelRegularNoLink(filepath.Join(gd,"data10.pack"),32<<20);sha:=hash(raw)
 return qlieDetection{Root:root,Executable:abs,SHA:sha,Archives:archives,Entries:n,Verified:sha==qlieGameSHA&&e==nil&&version=="FilePackVer1.0"&&n==500&&hash(src)==qliePackSHA},nil
}
type qlieReceipt struct{Schema string `json:"schema"`;Profile string `json:"profile"`;GameEXE string `json:"game_exe"`;GameSHA string `json:"game_sha256"`;LauncherSHA string `json:"launcher_sha256"`;EngineFiles map[string]string `json:"engine_files"`}
func qlieReadReceipt(root string)(qlieReceipt,error){
 var rc qlieReceipt
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,qlieReceiptName),64<<10)
 if e!=nil||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-qlie-install-v1"||rc.Profile!=qlieProfile||filepath.Base(rc.GameEXE)!=rc.GameEXE||rc.GameSHA!=qlieGameSHA||len(rc.EngineFiles)!=len(bgiModelAssets){return rc,errors.New("IA_QLIE_NO_INSTALADO")}
 return rc,nil
}
func qlieVerifyInstall(root string)(qlieReceipt,error){
 rc,e:=qlieReadReceipt(root);if e!=nil{return rc,e}
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,rc.GameEXE),64<<20)
 if e!=nil||hash(raw)!=rc.GameSHA{return rc,errors.New("IA_QLIE_JUEGO_CAMBIADO")}
 raw,e=visualNovelRegularNoLink(filepath.Join(root,qlieLauncher),32<<20)
 if e!=nil||hash(raw)!=rc.LauncherSHA{return rc,errors.New("IA_QLIE_LANZADOR_CAMBIADO")}
 return rc,nil
}
func qlieClosed(p qlieDetection)error{
 // Use the common Windows closed-process verifier.
 if e:=catRequireClosed(p.Executable);e!=nil{return errors.New("IA_QLIE_JUEGO_ABIERTO")}
 if e:=catRequireClosed(filepath.Join(p.Root,qlieLauncher));e!=nil{return errors.New("IA_QLIE_JUEGO_ABIERTO")}
 return nil
}
func qlieInstallPackage(game string,pkg *packageReader)error{
 p,e:=detectQLIE(game);if e!=nil{return e};if !p.Verified{return errors.New("IA_QLIE_PERFIL_NO_VERIFICADO")}
 if e=qlieClosed(p);e!=nil{return e}
 root:=p.Root
 if old,e:=qlieVerifyInstall(root);e==nil{return qlieUpgrade(root,pkg,old)}
 for _,name:=range []string{qlieReceiptName,qlieLauncher,qlieSide+"/engine"}{if _,e:=os.Lstat(filepath.Join(root,filepath.FromSlash(name)));!os.IsNotExist(e){return errors.New("IA_QLIE_ARCHIVO_PREVIO")}}
 launcher,e:=bgiReadPackageAsset(pkg,qlieAsset,32<<20);if e!=nil||!softpalX64PE(launcher){return errors.New("IA_QLIE_LANZADOR_NO_EMPAQUETADO")}
 dirs:=[]string{};created:=[]string{};success:=false
 defer func(){if !success{for i:=len(created)-1;i>=0;i--{_ =os.Remove(created[i])};for i:=len(dirs)-1;i>=0;i--{_ =os.Remove(dirs[i])}}}()
 for _,dir:=range []string{"IA Traductora","IA Traductora/.local",qlieSide,qlieSide+"/engine",qlieSide+"/engine/models",qlieSide+"/engine/models/opus_en_es",qlieSide+"/engine/models/opus_ja_es"}{if _,e=bgiEnsureDirectory(root,dir,&dirs);e!=nil{return e}}
 rc:=qlieReceipt{Schema:"ia-qlie-install-v1",Profile:qlieProfile,GameEXE:filepath.Base(p.Executable),GameSHA:p.SHA,LauncherSHA:hash(launcher),EngineFiles:map[string]string{}}
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e};path,e:=visualNovelResolveUnderRoot(root,filepath.FromSlash(qlieSide+"/engine/"+name));if e!=nil{return e}
  if e=bgiWriteExclusive(path,raw,0600);e!=nil{return e};created=append(created,path);rc.EngineFiles[name]=hash(raw)
 }
 lp:=filepath.Join(root,qlieLauncher);if e=bgiWriteExclusive(lp,launcher,0700);e!=nil{return e};created=append(created,lp)
 raw,e:=json.Marshal(rc);if e!=nil{return e};if e=bgiWriteExclusive(filepath.Join(root,qlieReceiptName),raw,0600);e!=nil{return e}
 success=true;return nil
}
func qlieDiagnostic(root string)string{
 rc,e:=qlieVerifyInstall(root);if e!=nil{return "["+e.Error()+"]"}
 lines:=[]string{fmt.Sprintf("[IA_QLIE_INSTALADO] perfil=%s | juego=%s | copia=%s | archivos originales intactos",rc.Profile,rc.GameEXE,rc.GameSHA[:12])}
 for _,item:=range []struct{file,tag,schema string}{{"live.json","LIVE","ia-qlie-live-v1"},{"opus.json","OPUS","ia-qlie-opus-v1"},{"worker.json","WORKER","ia-traductora-startup-v1"},{"session.json","SESION","ia-qlie-session-v1"}}{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(qlieSide),item.file),64<<10);if e!=nil{continue}
  var v map[string]interface{};if json.Unmarshal(raw,&v)!=nil||v["schema"]!=item.schema{continue}
  ok:=true;for k,val:=range v{if len(k)>45{ok=false;break};switch x:=val.(type){case string:if len(x)>128||strings.ContainsAny(x,"\r\n"){ok=false};case float64,bool:default:ok=false}}
  if ok{lines=append(lines,"[IA_QLIE_"+item.tag+"] "+string(raw))}
 }
 return strings.Join(lines,"\r\n")
}

type qlieSwap struct{path,stage,backup string; moved,published bool}
func qlieUpgrade(root string,pkg *packageReader,old qlieReceipt)error{
 launcher,e:=bgiReadPackageAsset(pkg,qlieAsset,32<<20)
 if e!=nil||!softpalX64PE(launcher){return errors.New("IA_QLIE_LANZADOR_NO_EMPAQUETADO")}
 next:=old;next.Profile=qlieProfile;next.LauncherSHA=hash(launcher);next.EngineFiles=map[string]string{}
 // A verified legacy install is the only permitted overwrite.
 for _,name:=range bgiModelAssets{
  raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(qlieSide+"/engine/"+name)),512<<20)
  if e!=nil||hash(raw)!=old.EngineFiles[name]{return errors.New("IA_QLIE_ASSET_CAMBIADO")}
 }
 swaps:=[]qlieSwap{}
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
  v:=qlieSwap{path:path,stage:path+".qlie13-new",backup:path+".qlie13-old"}
  if _,e:=os.Lstat(v.backup);!os.IsNotExist(e){return errors.New("IA_QLIE_ACTUALIZACION_PENDIENTE")}
  if e:=bgiWriteExclusive(v.stage,raw,0600);e!=nil{return e}
  swaps=append(swaps,v);return nil
 }
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return e}
  next.EngineFiles[name]=hash(raw)
  if next.EngineFiles[name]!=old.EngineFiles[name]{
   if e:=stage(filepath.Join(root,filepath.FromSlash(qlieSide+"/engine/"+name)),raw);e!=nil{return e}
  }
 }
 if next.LauncherSHA!=old.LauncherSHA{if e:=stage(filepath.Join(root,qlieLauncher),launcher);e!=nil{return e}}
 raw,e:=json.Marshal(next);if e!=nil{return e}
 if e:=stage(filepath.Join(root,qlieReceiptName),raw);e!=nil{return e}
 if e:=catRequireClosed(filepath.Join(root,old.GameEXE));e!=nil{return e}
 for i:=range swaps{
  v:=&swaps[i]
  if e:=os.Rename(v.path,v.backup);e!=nil{return e};v.moved=true
  if e:=os.Rename(v.stage,v.path);e!=nil{return e};v.published=true
 }
 committed=true;return nil
}
