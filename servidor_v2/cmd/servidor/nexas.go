package main

import (
 "bytes"
 "encoding/binary"
 "encoding/json"
 "errors"
 "os"
 "path/filepath"
 "strings"
 "runtime"
)

const nexasEXESHA="5cbc0f205cb66ae09df2d2249e1e22b8d497c44026f91fa662d262cdbed4f35d"
const nexasScriptSHA="8b78dc894b271991a16f32e64d22c9f3d613a351dd922f4c3a4b0d81aa80a5f8"
const nexasConfigSHA="254fc008e0ac88196a0d342077039b84a27172ff318e12fc6b0d4bea9c94778e"
const nexasProfile="nexas-1.05-pac3-bin-v1"
const nexasSide="IA Traductora/.local/NeXAS"
const nexasReceiptName=".ia-nexas-install-v1"
const nexasLauncher="NeXAS IA.exe"
const nexasAsset="nexas/NeXAS IA.exe"

type nexasReceipt struct{
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 GameEXE string `json:"game_exe"`
 GameSHA string `json:"game_sha256"`
 LauncherSHA string `json:"launcher_sha256"`
 EngineFiles map[string]string `json:"engine_files"`
}
func nexasPACHeader(raw []byte, count uint32)bool{
 if len(raw)<16||!bytes.Equal(raw[:4],[]byte{'P','A','C',0})||binary.LittleEndian.Uint32(raw[4:])!=count||binary.LittleEndian.Uint32(raw[8:])!=3{return false}
 size:=binary.LittleEndian.Uint32(raw[len(raw)-4:])
 return size>0&&uint64(size)<=uint64(len(raw)-16)
}
func nexasDetect(exe string)(string,error){
 abs,e:=filepath.Abs(exe);if e!=nil{return "",e}
 root:=filepath.Dir(abs)
 real,e:=filepath.EvalSymlinks(root);if e!=nil||(filepath.Clean(real)!=filepath.Clean(root)&&!(runtime.GOOS=="windows"&&strings.EqualFold(filepath.Clean(real),filepath.Clean(root)))){return "",errors.New("IA_NEXAS_RUTA_NO_SEGURA")}
 raw,e:=visualNovelRegularNoLink(abs,16<<20)
 if e!=nil||!(bgiX86PE(raw)||softpalX64PE(raw))||!bytes.Contains(raw,[]byte("NeXAS Ver.1.05"))||hash(raw)!=nexasEXESHA{return "",errors.New("IA_NEXAS_PERFIL_NO_VERIFICADO")}
 for _,v:=range []struct{name,sha string;count uint32}{{"Script.pac",nexasScriptSHA,27},{"Config.pac",nexasConfigSHA,19}}{
  raw,e=visualNovelRegularNoLink(filepath.Join(root,v.name),64<<20)
  if e!=nil||!nexasPACHeader(raw,v.count)||hash(raw)!=v.sha{return "",errors.New("IA_NEXAS_PAC_NO_VERIFICADO")}
 }
 return abs,nil
}
func nexasVerifyInstall(root string)(nexasReceipt,error){
 var rc nexasReceipt
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,nexasReceiptName),64<<10)
 if e!=nil||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-nexas-install-v1"||rc.Profile!=nexasProfile||rc.GameSHA!=nexasEXESHA||filepath.Base(rc.GameEXE)!=rc.GameEXE||len(rc.EngineFiles)!=len(bgiModelAssets){return rc,errors.New("IA_NEXAS_NO_INSTALADO")}
 if _,e=nexasDetect(filepath.Join(root,rc.GameEXE));e!=nil{return rc,e}
 raw,e=visualNovelRegularNoLink(filepath.Join(root,nexasLauncher),32<<20)
 if e!=nil||hash(raw)!=rc.LauncherSHA{return rc,errors.New("IA_NEXAS_LANZADOR_CAMBIADO")}
 for _,name:=range bgiModelAssets{
  path,e:=visualNovelResolveUnderRoot(root,filepath.FromSlash(nexasSide+"/engine/"+name));if e!=nil{return rc,e}
  raw,e:=visualNovelRegularNoLink(path,512<<20)
  if e!=nil||hash(raw)!=rc.EngineFiles[name]{return rc,errors.New("IA_NEXAS_ASSET_CAMBIADO")}
 }
 return rc,nil
}
func nexasInstall(game string,pkg *packageReader)(string,error){
 game,e:=nexasDetect(game);if e!=nil{return "",e}
 root:=filepath.Dir(game);lp:=filepath.Join(root,nexasLauncher)
 if e=catRequireClosed(game);e!=nil{return "",e}
 if e=catRequireClosed(lp);e!=nil{return "",e}
 if _,e=nexasVerifyInstall(root);e==nil{return lp,nil}
 for _,name:=range []string{nexasReceiptName,nexasLauncher,nexasSide}{
  if _,e=os.Lstat(filepath.Join(root,filepath.FromSlash(name)));!os.IsNotExist(e){return "",errors.New("IA_NEXAS_ARCHIVO_PREVIO")}
 }
 launcher,e:=bgiReadPackageAsset(pkg,nexasAsset,32<<20)
 if e!=nil||!softpalX64PE(launcher){return "",errors.New("IA_NEXAS_LANZADOR_NO_EMPAQUETADO")}
 dirs:=[]string{};created:=[]string{};success:=false
 defer func(){if !success{for i:=len(created)-1;i>=0;i--{_ =os.Remove(created[i])};for i:=len(dirs)-1;i>=0;i--{_ =os.Remove(dirs[i])}}}()
 for _,dir:=range []string{"IA Traductora","IA Traductora/.local",nexasSide,nexasSide+"/engine",nexasSide+"/engine/models",nexasSide+"/engine/models/opus_en_es",nexasSide+"/engine/models/opus_ja_es"}{
  if _,e=bgiEnsureDirectory(root,dir,&dirs);e!=nil{return "",e}
 }
 rc:=nexasReceipt{Schema:"ia-nexas-install-v1",Profile:nexasProfile,GameEXE:filepath.Base(game),GameSHA:nexasEXESHA,LauncherSHA:hash(launcher),EngineFiles:map[string]string{}}
 for _,name:=range bgiModelAssets{
  raw,e:=bgiReadPackageAsset(pkg,name,512<<20);if e!=nil{return "",e}
  path,e:=visualNovelResolveUnderRoot(root,filepath.FromSlash(nexasSide+"/engine/"+name));if e!=nil{return "",e}
  if e=bgiWriteExclusive(path,raw,0600);e!=nil{return "",e}
  created=append(created,path);rc.EngineFiles[name]=hash(raw)
 }
 if e=bgiWriteExclusive(lp,launcher,0700);e!=nil{return "",e};created=append(created,lp)
 raw,e:=json.Marshal(rc);if e!=nil{return "",e}
 if e=bgiWriteExclusive(filepath.Join(root,nexasReceiptName),raw,0600);e!=nil{return "",e}
 success=true;return lp,nil
}
func nexasDiagnostic(root string)string{
 rc,e:=nexasVerifyInstall(root);if e!=nil{return "["+e.Error()+"]"}
 out:="[IA_NEXAS_INSTALADO] "+rc.Profile+"\r\nPiloto de preparación; originales verificados."
 raw,e:=visualNovelRegularNoLink(filepath.Join(root,filepath.FromSlash(nexasSide),"diagnostic.json"),64<<10)
 if e==nil&&json.Valid(raw){out+="\r\n"+string(raw)}
 return out
}
