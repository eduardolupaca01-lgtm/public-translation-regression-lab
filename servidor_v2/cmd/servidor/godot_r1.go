package main

import (
 _ "embed"
 "crypto/sha256"
 "debug/pe"
 "encoding/binary"
 "encoding/hex"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "regexp"
 "strings"
)

//go:embed godot_assets/bridge.gd
var godotBridge []byte

//go:embed godot_assets/bridge_modern.gd
var godotBridgeModern []byte

//go:embed godot_assets/bridge_modern47.gd
var godotBridgeModern47 []byte

//go:embed godot_assets/bridge_classic3.gd
var godotBridgeClassic3 []byte

//go:embed godot_assets/bridge_legacy12.gd
var godotBridgeLegacy12 []byte

// Exact delivered bridge bytes, recovery/upgrade only.
//go:embed godot_assets/bridge_r15.recovery
var godotBridgeR15 []byte
//go:embed godot_assets/bridge_modern_r15.recovery
var godotBridgeModernR15 []byte
//go:embed godot_assets/bridge_modern47_fix1.recovery
var godotBridgeModern47Fix1 []byte
//go:embed godot_assets/bridge_modern_fix21.recovery
var godotBridgeModernFix21 []byte
//go:embed godot_assets/bridge_modern_fix3.recovery
var godotBridgeModernFix3 []byte
//go:embed godot_assets/bridge_classic3_fix21.recovery
var godotBridgeClassic3Fix21 []byte
//go:embed godot_assets/bridge_legacy12_fix21.recovery
var godotBridgeLegacy12Fix21 []byte
//go:embed godot_assets/bridge_legacy12_fix32.recovery
var godotBridgeLegacy12Fix32 []byte
// Exact previously shipped bytes remain recognized for restore and upgrades.
//go:embed godot_assets/bridge_modern_fix33.recovery
var godotBridgeModernFix33 []byte
//go:embed godot_assets/bridge_classic3_fix33.recovery
var godotBridgeClassic3Fix33 []byte
//go:embed godot_assets/bridge_legacy12_fix33.recovery
var godotBridgeLegacy12Fix33 []byte
//go:embed godot_assets/bridge_modern_fix41.recovery
var godotBridgeModernFix41 []byte
//go:embed godot_assets/bridge_classic3_fix41.recovery
var godotBridgeClassic3Fix41 []byte
// Exact Fix4.2 activation bytes, retained for safe restore/upgrade.
//go:embed godot_assets/bridge_modern_fix42.recovery
var godotBridgeModernFix42 []byte
//go:embed godot_assets/bridge_classic3_fix42.recovery
var godotBridgeClassic3Fix42 []byte
//go:embed godot_assets/bridge_legacy12_fix41.recovery
var godotBridgeLegacy12Fix41 []byte
//go:embed godot_assets/bridge_modern_fix43.recovery
var godotBridgeModernFix43 []byte
//go:embed godot_assets/bridge_classic3_fix43.recovery
var godotBridgeClassic3Fix43 []byte
//go:embed godot_assets/bridge_legacy12_fix43.recovery
var godotBridgeLegacy12Fix43 []byte
//go:embed godot_assets/bridge_modern_fix44.recovery
var godotBridgeModernFix44 []byte
//go:embed godot_assets/bridge_modern_fix45.recovery
var godotBridgeModernFix45 []byte
//go:embed godot_assets/bridge_modern_fix45_qa.recovery
var godotBridgeModernFix45QA []byte
//go:embed godot_assets/bridge_modern_fix46.recovery
var godotBridgeModernFix46 []byte
//go:embed godot_assets/bridge_modern_fix47.recovery
var godotBridgeModernFix47 []byte
//go:embed godot_assets/bridge_classic3_fix46.recovery
var godotBridgeClassic3Fix46 []byte
//go:embed godot_assets/bridge_legacy12_fix46.recovery
var godotBridgeLegacy12Fix46 []byte
//go:embed godot_assets/bridge_classic3_fix44.recovery
var godotBridgeClassic3Fix44 []byte
//go:embed godot_assets/bridge_legacy12_fix44.recovery
var godotBridgeLegacy12Fix44 []byte
//go:embed godot_assets/bridge_classic3_r15.recovery
var godotBridgeClassic3R15 []byte
//go:embed godot_assets/bridge_legacy12_r15.recovery
var godotBridgeLegacy12R15 []byte

// The exact prior bridge is embedded for ownership/recovery only, never installed.
//go:embed godot_assets/bridge_legacy12_r8.recovery
var godotBridgeLegacy12R8 []byte
//go:embed godot_assets/bridge_legacy12_r12.recovery
var godotBridgeLegacy12R12 []byte
func godotLegacyHistoricalBridgeSHA(value string)bool{return value==hash(godotBridgeLegacy12R8)||value==hash(godotBridgeLegacy12R12)||value==hash(godotBridgeLegacy12R15)||value==hash(godotBridgeLegacy12Fix21)||value==hash(godotBridgeLegacy12Fix32)||value==hash(godotBridgeLegacy12Fix33)||value==hash(godotBridgeLegacy12Fix41)||value==hash(godotBridgeLegacy12Fix43)||value==hash(godotBridgeLegacy12Fix44)||value==hash(godotBridgeLegacy12Fix46)}
func godotLegacyBridgeSHA(value string)bool{return value==hash(godotBridgeLegacy12)||godotLegacyHistoricalBridgeSHA(value)}
const godotSide="IA Traductora Godot"
const godotHook="ia_godot_bridge"
const godotSchema="ia-servidor-godot-r1"
const godotOverride="[autoload]\nIAGodotBridge=\"*res://ia_godot_bridge/bridge.gd\"\n"
const godotLegacyOverride="[autoload]\nIAGodotBridge=\"res://ia_godot_bridge/bridge.gd\"\n"

type godotDetection struct{
 Root,Kind,Version string
 Encrypted bool
 Files uint32
 PackFormat,PackFlags uint32
 Launcher,PackPath string
 PackOffset int64
 ExportReady bool
 Extras []string
 Native []string
 NativeSymbols map[string]string
 Block string
}
func godotFamily(version string)string{
 parts:=strings.Split(version,".")
 if len(parts)<2{return ""}
 return parts[0]+"."+parts[1]
}
func godotModern(version string)bool{
 switch godotFamily(version){case "4.0","4.1","4.2","4.3","4.4","4.5","4.6","4.7":return true}
 return false
}
func godotClassic3(version string)bool{
 if version=="3.x"{return true}
 switch godotFamily(version){case "3.0","3.1","3.2","3.3","3.4","3.5","3.6":return true}
 return false
}
func godotSupported(version string)bool{return godotModern(version)||godotClassic3(version)}
func godotAncient(version string)bool{
 switch godotFamily(version){case "1.0","1.1","2.0","2.1":return true}
 return false
}
func godotLegacyCandidate(d godotDetection)bool{return d.ExportReady&&d.PackFormat==0&&godotAncient(d.Version)}
func godotOverrideFor(bridge []byte)string{
 if godotLegacyBridgeSHA(hash(bridge)){return godotLegacyOverride}
 return godotOverride
}
func godotBridgeFor(d godotDetection)[]byte{
 if godotFamily(d.Version)=="4.7"{return godotBridgeModern47}
 if godotFamily(d.Version)=="4.3"{return godotBridge}
 if godotModern(d.Version){return godotBridgeModern}
 if godotClassic3(d.Version){return godotBridgeClassic3}
 if godotLegacyCandidate(d){return godotBridgeLegacy12}
 return nil
}
func godotModernHistory(value string)bool{return value==hash(godotBridgeR15)||value==hash(godotBridgeModernR15)||value==hash(godotBridgeModern47Fix1)||value==hash(godotBridgeModernFix21)||value==hash(godotBridgeModernFix3)||value==hash(godotBridgeModernFix33)||value==hash(godotBridgeModernFix41)||value==hash(godotBridgeModernFix42)||value==hash(godotBridgeModernFix43)||value==hash(godotBridgeModernFix44)||value==hash(godotBridgeModernFix45)||value==hash(godotBridgeModernFix45QA)||value==hash(godotBridgeModernFix46)||value==hash(godotBridgeModernFix47)}
func godotKnownBridgeSHA(value string)bool{return value==hash(godotBridge)||value==hash(godotBridgeModern)||value==hash(godotBridgeModern47)||value==hash(godotBridgeClassic3)||value==hash(godotBridgeClassic3R15)||value==hash(godotBridgeClassic3Fix21)||value==hash(godotBridgeClassic3Fix33)||value==hash(godotBridgeClassic3Fix41)||value==hash(godotBridgeClassic3Fix42)||value==hash(godotBridgeClassic3Fix43)||value==hash(godotBridgeClassic3Fix44)||value==hash(godotBridgeClassic3Fix46)||godotModernHistory(value)||godotLegacyBridgeSHA(value)}
func godotCanUpgradeBridge(d godotDetection,old string,bridge []byte)bool{
 if old==hash(bridge)||hash(bridge)!=hash(godotBridgeFor(d)){return false}
 if godotLegacyCandidate(d){return godotLegacyHistoricalBridgeSHA(old)}
 if godotClassic3(d.Version){return old==hash(godotBridgeClassic3R15)||old==hash(godotBridgeClassic3Fix21)||old==hash(godotBridgeClassic3Fix33)||old==hash(godotBridgeClassic3Fix41)||old==hash(godotBridgeClassic3Fix42)||old==hash(godotBridgeClassic3Fix43)||old==hash(godotBridgeClassic3Fix44)||old==hash(godotBridgeClassic3Fix46)}
 if godotModern(d.Version){return godotModernHistory(old)}
 return false
}
func(d godotDetection) installable()bool{return (d.Kind=="source"&&godotSupported(d.Version))||(d.ExportReady&&!godotLegacyCandidate(d))}
func(d godotDetection) summary()string{
 return fmt.Sprintf("IA_GODOT_DETECTADO | tipo=%s | version=%s | formato_pck=%d | flags_pck=%d | entradas_pck=%d | pck_adicionales=%d | directorio_cifrado=%t | piloto_fuente=%t | piloto_exportado=%t | piloto_instalable=%t | piloto_antiguo_cli=%t | bloqueo=%s",d.Kind,d.Version,d.PackFormat,d.PackFlags,d.Files,len(d.Extras),d.Encrypted,d.Kind=="source"&&godotSupported(d.Version),d.ExportReady,d.installable(),godotLegacyCandidate(d),d.Block)
}
func godotErr(code string)error{return errors.New("IA_GODOT_"+code)}
func godotDir(p string)bool{return vxaceCloneCheckAncestors(p)==nil}
func godotFile(p string)bool{return ordinary(p)&&vxaceCloneOrdinaryPath(p)&&godotDir(filepath.Dir(p))}
func godotAbsent(p string)bool{_,e:=os.Lstat(p);return os.IsNotExist(e)}
func godotRead(p string,limit int64)([]byte,error){
 if !godotFile(p){return nil,godotErr("ARCHIVO_NO_VERIFICADO")}
 st,e:=os.Stat(p);if e!=nil||st.Size()>limit{return nil,godotErr("ARCHIVO_NO_VERIFICADO")}
 return os.ReadFile(p)
}
func godotPCKHeader(f *os.File,off int64)(godotDetection,error){
 st,e:=f.Stat();if e!=nil{return godotDetection{},godotErr("PCK_INVALIDO")}
 return godotPCKHeaderBounded(f,off,st.Size())
}
// Read only the official pack header and the directory count. Formats 3/4
// have a relative directory offset; the v2 count at +96 is not their count.
// This is detection, not permission to install or decrypt a newer pack.
func godotPCKHeaderBounded(f *os.File,off,end int64)(godotDetection,error){
 var d godotDetection
 st,e:=f.Stat()
 if e!=nil||off<0||end>st.Size()||end<off||end-off<20{return d,godotErr("PCK_INVALIDO")}
 var h [100]byte
 length:=end-off;if length>int64(len(h)){length=int64(len(h))}
 if _,e=f.ReadAt(h[:int(length)],off);e!=nil||string(h[:4])!="GDPC"{return d,godotErr("PCK_INVALIDO")}
 u:=binary.LittleEndian.Uint32
 format,major,minor,patch:=u(h[4:]),u(h[8:]),u(h[12:]),u(h[16:])
 if major<1||major>4||minor>100||patch>1000{return d,godotErr("PCK_VERSION")}
 d.Version=fmt.Sprintf("%d.%d.%d",major,minor,patch)
 d.PackFormat=format
 switch{
 case format==0&&(major==1||major==2),format==1&&major==3:
  if length<88{return d,godotErr("PCK_CABECERA_TRUNCADA")}
  d.Files=u(h[84:])
 case format==2&&major==4:
  if length<100{return d,godotErr("PCK_CABECERA_TRUNCADA")}
  d.PackFlags=u(h[20:]);d.Files=u(h[96:])
 case (format==3||format==4)&&major==4:
  if length<40{return d,godotErr("PCK_CABECERA_TRUNCADA")}
  d.PackFlags=u(h[20:])
  dir:=binary.LittleEndian.Uint64(h[32:40])
  if end-off<44||dir<40||dir>uint64(end-off-4){return d,godotErr("PCK_DIRECTORIO_OFFSET_INVALIDO")}
  var count [4]byte
  if _,e=f.ReadAt(count[:],off+int64(dir));e!=nil{return d,godotErr("PCK_DIRECTORIO_OFFSET_INVALIDO")}
  d.Files=u(count[:])
 default:return d,godotErr("PCK_FORMATO_NO_CERTIFICADO")
 }
 d.Encrypted=d.PackFlags&1!=0
 if d.Files==0||d.Files>1000000{return d,godotErr("PCK_INVENTARIO_INVALIDO")}
 return d,nil
}
// Distinguish a located but invalid header from an absent pack. The Windows
// PE section is checked first (also works with signed executables with a
// trailing certificate). No arbitrary byte scan or execution of the EXE.
func godotEmbedded(f *os.File)(godotDetection,bool,error){
 st,e:=f.Stat();if e!=nil{return godotDetection{},false,godotErr("EXE_INVALIDO")}
 if p,e:=pe.NewFile(f);e==nil{
  defer p.Close()
  for _,s:=range p.Sections{
   if s.Name!="pck"||s.Offset==0||s.Size<4{continue}
   start:=int64(s.Offset)
   end:=start+int64(s.Size)
   if end>st.Size(){end=st.Size()}
   for n:=int64(0);n<8&&start+n+4<=end;n++{
    var magic [4]byte
    if _,e=f.ReadAt(magic[:],start+n);e!=nil||string(magic[:])!="GDPC"{continue}
    d,e:=godotPCKHeaderBounded(f,start+n,end)
    d.PackOffset=start+n
    return d,true,e
   }
  }
 }
 if st.Size()<12{return godotDetection{},false,nil}
 var tail [12]byte
 if _,e=f.ReadAt(tail[:],st.Size()-12);e!=nil||string(tail[8:])!="GDPC"{return godotDetection{},false,nil}
 size:=binary.LittleEndian.Uint64(tail[:])
 if size<20||size>uint64(st.Size()-12){return godotDetection{},true,godotErr("PCK_FOOTER_INVALIDO")}
 off:=st.Size()-12-int64(size)
 d,e:=godotPCKHeaderBounded(f,off,st.Size()-12)
 d.PackOffset=off
 return d,true,e
}
var godotFeature=regexp.MustCompile("(?m)^config/features[ \t]*=[ \t]*PackedStringArray\\([ \t]*\"([0-9]+\\.[0-9]+)\"")
var godotConfig=regexp.MustCompile("(?m)^config_version[ \t]*=[ \t]*5[ \t]*\\r?$")
func detectGodot(selected string)(godotDetection,error){
 var d godotDetection
 p,e:=filepath.Abs(selected);if e!=nil||!godotFile(p){return d,godotErr("SELECCION_INVALIDA")}
 root:=filepath.Dir(p)
 if strings.EqualFold(filepath.Base(p),"engine.cfg"){
  if _,e:=godotRead(p,2<<20);e!=nil{return d,e}
  return godotDetection{Root:root,Kind:"legacy-source",Version:"1.x/2.x",Block:"ADAPTADOR_CLASICO_PENDIENTE"},nil
 }
 if strings.EqualFold(filepath.Base(p),"project.godot"){
  b,e:=godotRead(p,2<<20);if e!=nil{return d,e}
  if !godotConfig.Match(b){
   legacy:=regexp.MustCompile("(?m)^config_version[ \t]*=[ \t]*[34][ \t]*\\r?$")
   if legacy.Match(b){
    kind:="source"
    low:=strings.ToLower(string(b))
    if strings.Contains(low,"\"c#\"")||strings.Contains(low,"[mono]")||strings.Contains(low,"[dotnet]"){kind="source-dotnet"}
    return godotDetection{Root:root,Kind:kind,Version:"3.x"},nil
   }
   return d,godotErr("PROYECTO_FORMATO_NO_CERTIFICADO")
  }
  m:=godotFeature.FindSubmatch(b);if len(m)!=2{return d,godotErr("PROYECTO_VERSION_INDETERMINADA")}
  kind:="source";if strings.Contains(string(b),"\"C#\"")||strings.Contains(string(b),"[dotnet]"){kind="source-dotnet"}
  return godotDetection{Root:root,Kind:kind,Version:string(m[1])},nil
 }
 ext:=strings.ToLower(filepath.Ext(p));if ext!=".exe"&&ext!=".pck"{return d,godotErr("SELECCION_INVALIDA")}
 f,e:=os.Open(p);if e!=nil{return d,e};defer f.Close()
 if ext==".pck"{d,e=godotPCKHeader(f,0);if e!=nil{return d,e};d.Root=root;d.Kind="external-pck";d.PackPath=p;d.Block="SELECCIONA_EXE";return d,nil}
 var mz [2]byte;if _,e=f.ReadAt(mz[:],0);e!=nil||string(mz[:])!="MZ"{return d,godotErr("EXE_INVALIDO")}
 if d,found,e:=godotEmbedded(f);found||e!=nil{
  if e!=nil{return d,e}
  d.Root=root;d.Kind="embedded-pck";d.Launcher=p;d.PackPath=p
  return godotExportCandidate(d,f),nil
 }
 packs:=[]string{}
 for _,q:=range []string{strings.TrimSuffix(p,filepath.Ext(p))+".pck",p+".pck"}{
  if godotFile(q){packs=append(packs,q)}else if !godotAbsent(q){return d,godotErr("PCK_ARCHIVO_NO_VERIFICADO")}
 }
 // The original 1.x/2.x runtimes also support data.pck. Only accept
 // that fallback when its actual header proves a legacy PCK.
 oldPath:=filepath.Join(root,"data.pck")
 already:=false
 for _,q:=range packs{if strings.EqualFold(q,oldPath){already=true}}
 if !already&&!godotAbsent(oldPath){
  if !godotFile(oldPath){if len(packs)==0{return d,godotErr("PCK_ARCHIVO_NO_VERIFICADO")}}else{
   old,e:=os.Open(oldPath);if e!=nil{return d,e}
   header,e:=godotPCKHeader(old,0);old.Close()
   if e==nil&&header.PackFormat==0&&godotAncient(header.Version){packs=append(packs,oldPath)}
  }
 }
 if len(packs)==0{return d,godotErr("PCK_AUSENTE")}
 if len(packs)>1{return d,godotErr("PCK_AMBIGUO")}
 f2,e:=os.Open(packs[0]);if e!=nil{return d,e};defer f2.Close()
 d,e=godotPCKHeader(f2,0);if e!=nil{return d,e};d.Root=root;d.Kind="external-pck";d.Launcher=p;d.PackPath=packs[0]
 return godotExportCandidate(d,f),nil
}
type godotOwner struct{
 Schema string `json:"schema"`
 Bridge string `json:"bridge_sha256"`
 Override string `json:"override_sha256"`
 Engine map[string]string `json:"engine_sha256"`
 Target *godotTarget `json:"target,omitempty"`
}
func godotLock(root string)(func(),error){
 p:=filepath.Join(root,".ia-godot-install.lock")
 f,e:=os.OpenFile(p,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if e!=nil{return nil,godotErr("OPERACION_BLOQUEADA")}
 return func(){f.Close();os.Remove(p)},nil
}
func godotOwnerAt(side string)(godotOwner,error){
 var m godotOwner
 b,e:=godotRead(filepath.Join(side,"owner-v1.json"),1<<20)
 if e!=nil||json.Unmarshal(b,&m)!=nil||m.Schema!=godotSchema||!godotKnownBridgeSHA(m.Bridge){return m,godotErr("PROPIEDAD_NO_VERIFICADA")}
 expectedOverride:=godotOverride
 if godotLegacyBridgeSHA(m.Bridge){expectedOverride=godotLegacyOverride}
 if m.Override!=hash([]byte(expectedOverride)){return m,godotErr("PROPIEDAD_NO_VERIFICADA")}
 return m,nil
}
func godotIdle(side string)error{
 if !godotAbsent(filepath.Join(side,"active.lock")){return godotErr("CERRAR_JUEGO")}
 entries,e:=os.ReadDir(side);if e!=nil{return e}
 for _,n:=range entries{if (strings.HasPrefix(n.Name(),"session-")&&strings.HasSuffix(n.Name(),".json"))||strings.HasPrefix(n.Name(),"legacy-session-"){return godotErr("SESION_PRESENTE")}}
 return nil
}
func godotPayload(p *packageReader)(map[string]string,error){
 if p==nil{return nil,godotErr("PAQUETE_AUSENTE")}
 out:=map[string]string{}
 for n,h:=range p.manifest.Files{
  if n=="IATraductora.exe"||strings.HasPrefix(n,"models/opus_en_es/")||strings.HasPrefix(n,"models/opus_ja_es/"){
   if !safeFile(n)||len(h)!=64||p.files[n]==nil{return nil,godotErr("PAQUETE_INVALIDO")}
   out[n]=h
  }
 }
 if out["IATraductora.exe"]==""{return nil,godotErr("MOTOR_AUSENTE")}
 for _,lang:=range []string{"en","ja"}{for _,n:=range []string{"model.bin","source.spm","target.spm","config.json"}{if out["models/opus_"+lang+"_es/"+n]==""{return nil,godotErr("MODELO_AUSENTE")}}}
 return out,nil
}
func godotVerifyEngine(side string,m godotOwner,want map[string]string)error{
 if len(m.Engine)!=len(want){return godotErr("VERSION_DISTINTA")}
 if want["IATraductora.exe"]==""{return godotErr("MOTOR_AUSENTE")}
 for _,lang:=range []string{"en","ja"}{for _,name:=range []string{"model.bin","source.spm","target.spm","config.json"}{
  if want["models/opus_"+lang+"_es/"+name]==""{return godotErr("MODELO_AUSENTE")}
 }}
 for n,h:=range want{
  if !safeFile(n)||m.Engine[n]!=h{return godotErr("VERSION_DISTINTA")}
  p:=filepath.Join(side,"engine",filepath.FromSlash(n));if !godotFile(p){return godotErr("MOTOR_NO_VERIFICADO")}
  got,e:=digestFile(p);if e!=nil||got!=h{return godotErr("MOTOR_NO_VERIFICADO")}
 }
 return nil
}
func godotStage(side string,p *packageReader,want map[string]string,target *godotTarget,bridge []byte)error{
 if e:=os.Mkdir(side,0700);e!=nil{return godotIOPhase("PREPARAR_CARPETA",e)}
 if e:=createNew(filepath.Join(side,".gdignore"),nil);e!=nil{return godotIOPhase("PREPARAR_GDIGNORE",e)}
 for n,h:=range want{
  dst:=filepath.Join(side,"engine",filepath.FromSlash(n))
  if e:=os.MkdirAll(filepath.Dir(dst),0700);e!=nil{return godotIOPhase("MOTOR_CARPETA",e)}
  rd,e:=p.files[n].Open();if e!=nil{return godotIOPhase("MOTOR_LEER_PAQUETE",e)}
  out,e:=os.OpenFile(dst,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if e!=nil{rd.Close();return godotIOPhase("MOTOR_CREAR_ARCHIVO",e)}
  sum:=sha256.New();_,e=io.Copy(io.MultiWriter(out,sum),rd);rd.Close()
  se,ce:=out.Sync(),out.Close()
  if e!=nil{return godotIOPhase("MOTOR_COPIAR",e)}
  if se!=nil{return godotIOPhase("MOTOR_SYNC",se)}
  if ce!=nil{return godotIOPhase("MOTOR_CERRAR",ce)}
  if hex.EncodeToString(sum.Sum(nil))!=h{return godotErr("MOTOR_SHA")}
 }
 b,e:=json.Marshal(godotOwner{Schema:godotSchema,Bridge:hash(bridge),Override:hash([]byte(godotOverrideFor(bridge))),Engine:want,Target:target});if e!=nil{return e}
 return godotIOPhase("MOTOR_MANIFIESTO",createNew(filepath.Join(side,"owner-v1.json"),b))
}
func godotInstall(selected string,p *packageReader)error{return godotInstallProfile(selected,p,false)}
func godotInstallLegacy(selected string,p *packageReader)error{return godotInstallProfile(selected,p,true)}
func godotInstallProfile(selected string,p *packageReader,legacy bool)error{
 admitted:=func(d godotDetection)bool{if legacy{return godotLegacyCandidate(d)};return d.installable()}
 d,e:=detectGodot(selected);if e!=nil{return e};if !admitted(d){return godotErr("PERFIL_NO_HABILITADO")}
 release,e:=godotLock(d.Root);if e!=nil{return e};defer release()
 side,hook,cfg:=filepath.Join(d.Root,godotSide),filepath.Join(d.Root,godotHook),filepath.Join(d.Root,"override.cfg")
 if !godotAbsent(cfg)||!godotAbsent(hook){return godotErr("ARCHIVO_EXISTENTE_NO_SOBRESCRIBIR")}
 // Revalidate under the installer lock. Never extract or rewrite the original pack.
 d,e=detectGodot(selected);if e!=nil{return e};if !admitted(d){return godotErr("PERFIL_NO_HABILITADO")}
 if d.Kind=="source"{
  project,e:=godotRead(filepath.Join(d.Root,"project.godot"),2<<20);if e!=nil{return e}
  if strings.Contains(strings.ToLower(string(project)),"iagodotbridge")||strings.Contains(strings.ToLower(string(project)),godotHook){return godotErr("AUTOLOAD_OCUPADO")}
 }
 bridge:=godotBridgeFor(d);if len(bridge)==0{return godotErr("ADAPTADOR_NO_VERIFICADO")}
 target,e:=godotTargetFor(d);if e!=nil{return e}
 want,e:=godotPayload(p);if e!=nil{return e}
 stage,e:=os.MkdirTemp(d.Root,".ia-godot-stage-");if e!=nil{return godotIOPhase("INSTALAR_TEMPORAL",e)};defer os.RemoveAll(stage)
 fresh:=godotAbsent(side)
 if fresh{if e=godotStage(filepath.Join(stage,godotSide),p,want,target,bridge);e!=nil{return e}}else{
  m,e:=godotOwnerAt(side);if e!=nil{return e};if e=godotIdle(side);e!=nil{return e};if !godotSameTarget(m.Target,target){return godotErr("JUEGO_ORIGINAL_DISTINTO")}
  upgrade:=godotCanUpgradeBridge(d,m.Bridge,bridge)
  if m.Bridge!=hash(bridge)&&!upgrade{return godotErr("ADAPTADOR_VERSION_DISTINTA")}
  if e=godotVerifyEngine(side,m,want);e!=nil||upgrade{
   // Only repair a previously restored owned installation. The cache
   // and the original game remain untouched. Keep old engine bytes.
   replacement:=filepath.Join(stage,"repair-side")
   if e=godotStage(replacement,p,want,target,bridge);e!=nil{return e}
   if e=godotRepairEngine(side,replacement);e!=nil{return e}
  }
 }
 planSide:=side;if fresh{planSide=filepath.Join(stage,godotSide)}
 if e=godotStageAutoPlan(d,target,planSide);e!=nil{return e}
 sh:=filepath.Join(stage,godotHook)
 if e=os.Mkdir(sh,0700);e!=nil{return godotIOPhase("INSTALAR_PUENTE_CARPETA",e)};if e=createNew(filepath.Join(sh,"bridge.gd"),bridge);e!=nil{return godotIOPhase("INSTALAR_PUENTE_ARCHIVO",e)}
 // Stage a complete activation file; publish using hard link, which fails if cfg exists.
 sc:=filepath.Join(stage,"override.cfg");if e=createNew(sc,[]byte(godotOverrideFor(bridge)));e!=nil{return godotIOPhase("INSTALAR_CONFIG",e)}
 if fresh{if e=godotPublishRename(filepath.Join(stage,godotSide),side);e!=nil{return godotIOPhase("PUBLICAR_MOTOR",e)}}
 if e=godotPublishRename(sh,hook);e!=nil{if fresh{_ =os.Rename(side,filepath.Join(stage,godotSide))};return godotIOPhase("PUBLICAR_PUENTE",e)}
 if e=os.Link(sc,cfg);e!=nil{_ =os.Rename(hook,sh);if fresh{_ =os.Rename(side,filepath.Join(stage,godotSide))};return godotErr("ACTIVACION_NO_PUBLICADA")}
 return nil
}
func godotRecover(selected string)error{
 // Recovery is permitted even after a game update/missing PCK, since
 // only exact owned activation files can be moved. Never touch originals.
 root,_,e:=godotRecoverySelection(selected);if e!=nil{return e}
 release,e:=godotLock(root);if e!=nil{return e};defer release()
 root,m,e:=godotRecoverySelection(selected);if e!=nil{return e}
 side,hook,cfg:=filepath.Join(root,godotSide),filepath.Join(root,godotHook),filepath.Join(root,"override.cfg")
 if e=godotIdle(side);e!=nil{return e}
 hasCfg,hasHook:=!godotAbsent(cfg),!godotAbsent(hook)
 if !hasCfg&&!hasHook{return nil}
 if hasCfg{
  b,e:=godotRead(cfg,4096);if e!=nil||hash(b)!=m.Override{return godotErr("OVERRIDE_AJENO")}
 }
 if hasHook{
  b,e:=godotRead(filepath.Join(hook,"bridge.gd"),256<<10);if e!=nil||hash(b)!=m.Bridge{return godotErr("BRIDGE_AJENO")}
  entries,e:=os.ReadDir(hook);if e!=nil||len(entries)!=1||entries[0].Name()!="bridge.gd"{return godotErr("HOOK_CONTIENE_ARCHIVOS_AJENOS")}
 }
 q,e:=os.MkdirTemp(side,"retired-");if e!=nil{return e}
 if hasCfg{if e=os.Rename(cfg,filepath.Join(q,"override.cfg"));e!=nil{return e}}
 if hasHook{
  if e=os.Rename(hook,filepath.Join(q,godotHook));e!=nil{
   if hasCfg&&os.Link(filepath.Join(q,"override.cfg"),cfg)==nil{_ =os.Remove(filepath.Join(q,"override.cfg"));_ =os.Remove(q);return godotErr("RESTAURACION_REVERTIDA")}
   return godotErr("DESACTIVADO_HOOK_PENDIENTE")
  }
 }
 return nil
}
func godotStatus(selected string)(string,error){
 d,e:=detectGodot(selected)
 if e!=nil{
  if _,_,owned:=godotRecoverySelection(selected);owned==nil{return "IA_GODOT_ORIGINAL_NO_VERIFICADO | RESTAURACION PROPIA DISPONIBLE",nil}
  return "",e
 }
 if !d.installable()&&!godotLegacyCandidate(d){return d.summary()+" | SOLO INSPECCION",nil}
 m,e:=godotOwnerAt(filepath.Join(d.Root,godotSide));if e!=nil{return d.summary()+" | SIN INSTALACION PROPIA",nil}
 if !godotTargetNamesMatch(m.Target,d){return d.summary()+" | PROPIEDAD DE OTRO JUEGO",nil}
 b,e:=godotRead(filepath.Join(d.Root,"override.cfg"),4096)
 if e!=nil||hash(b)!=m.Override{return d.summary()+" | DESACTIVADO O CONFIGURACION AJENA",nil}
 b,e=godotRead(filepath.Join(d.Root,godotHook,"bridge.gd"),256<<10)
 if e!=nil||hash(b)!=m.Bridge{return d.summary()+" | PUENTE ALTERADO",nil}
 if e=godotVerifyEngine(filepath.Join(d.Root,godotSide),m,m.Engine);e!=nil{return d.summary()+" | MOTOR INCOMPLETO: restaurar y reinstalar; conservar memoria",nil}
 if godotLegacyCandidate(d){return d.summary()+" | PILOTO ANTIGUO INSTALADO; requiere lanzamiento verificado; solo controles de presentacion autorizados",nil}
 return d.summary()+" | ARCHIVOS INSTALADOS; confirmar activacion con F10",nil
}
