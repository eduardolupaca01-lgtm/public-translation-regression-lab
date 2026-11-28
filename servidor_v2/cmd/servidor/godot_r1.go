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
const godotSide="IA Traductora Godot"
const godotHook="ia_godot_bridge"
const godotSchema="ia-servidor-godot-r1"
const godotOverride="[autoload]\nIAGodotBridge=\"*res://ia_godot_bridge/bridge.gd\"\n"

type godotDetection struct{
 Root,Kind,Version string
 Encrypted bool
 Files uint32
 Launcher,PackPath string
 PackOffset int64
 ExportReady bool
 Block string
}
func(d godotDetection) installable()bool{return (d.Kind=="source"&&d.Version=="4.3")||d.ExportReady}
func(d godotDetection) summary()string{
 return fmt.Sprintf("IA_GODOT_DETECTADO | tipo=%s | version=%s | entradas_pck=%d | directorio_cifrado=%t | piloto_fuente=%t | piloto_exportado=%t | piloto_instalable=%t | bloqueo=%s",d.Kind,d.Version,d.Files,d.Encrypted,d.Kind=="source"&&d.Version=="4.3",d.ExportReady,d.installable(),d.Block)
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
 var d godotDetection
 st,e:=f.Stat();if e!=nil||off<0||off>st.Size()-24{return d,godotErr("PCK_INVALIDO")}
 var h [100]byte;n,_:=f.ReadAt(h[:],off)
 if n<24||string(h[:4])!="GDPC"{return d,godotErr("PCK_INVALIDO")}
 u:=binary.LittleEndian.Uint32;format,major,minor,patch:=u(h[4:]),u(h[8:]),u(h[12:]),u(h[16:])
 if minor>100||patch>1000{return d,godotErr("PCK_VERSION")}
 switch{
 case format==1&&major==3&&n>=88:d.Files=u(h[84:])
 case format==2&&major==4&&n>=100:d.Files=u(h[96:]);d.Encrypted=u(h[20:])&1!=0
 default:return d,godotErr("PCK_FORMATO_NO_CERTIFICADO")
 }
 if d.Files==0||d.Files>1000000{return d,godotErr("PCK_INVENTARIO_INVALIDO")}
 d.Version=fmt.Sprintf("%d.%d.%d",major,minor,patch);return d,nil
}
func godotEmbedded(f *os.File)(godotDetection,bool){
 if p,e:=pe.NewFile(f);e==nil{
  for _,s:=range p.Sections{if s.Name=="pck"{for i:=int64(0);i<8;i++{if d,e:=godotPCKHeader(f,int64(s.Offset)+i);e==nil{d.PackOffset=int64(s.Offset)+i;return d,true}}}}
 }
 st,e:=f.Stat();if e!=nil||st.Size()<112{return godotDetection{},false}
 var tail [12]byte
 if _,e=f.ReadAt(tail[:],st.Size()-12);e!=nil||string(tail[8:])!="GDPC"{return godotDetection{},false}
 size:=binary.LittleEndian.Uint64(tail[:]);if size>uint64(st.Size()-12){return godotDetection{},false}
 off:=st.Size()-12-int64(size)
 d,e:=godotPCKHeader(f,off);d.PackOffset=off;return d,e==nil
}
var godotFeature=regexp.MustCompile("(?m)^config/features[ \t]*=[ \t]*PackedStringArray\\([ \t]*\"([0-9]+\\.[0-9]+)\"")
var godotConfig=regexp.MustCompile("(?m)^config_version[ \t]*=[ \t]*5[ \t]*\\r?$")
func detectGodot(selected string)(godotDetection,error){
 var d godotDetection
 p,e:=filepath.Abs(selected);if e!=nil||!godotFile(p){return d,godotErr("SELECCION_INVALIDA")}
 root:=filepath.Dir(p)
 if strings.EqualFold(filepath.Base(p),"project.godot"){
  b,e:=godotRead(p,2<<20);if e!=nil{return d,e}
  if !godotConfig.Match(b){return d,godotErr("PROYECTO_FORMATO_NO_CERTIFICADO")}
  m:=godotFeature.FindSubmatch(b);if len(m)!=2{return d,godotErr("PROYECTO_VERSION_INDETERMINADA")}
  kind:="source";if strings.Contains(string(b),"\"C#\"")||strings.Contains(string(b),"[dotnet]"){kind="source-dotnet"}
  return godotDetection{Root:root,Kind:kind,Version:string(m[1])},nil
 }
 ext:=strings.ToLower(filepath.Ext(p));if ext!=".exe"&&ext!=".pck"{return d,godotErr("SELECCION_INVALIDA")}
 f,e:=os.Open(p);if e!=nil{return d,e};defer f.Close()
 if ext==".pck"{d,e=godotPCKHeader(f,0);if e!=nil{return d,e};d.Root=root;d.Kind="external-pck";d.PackPath=p;d.Block="SELECCIONA_EXE";return d,nil}
 var mz [2]byte;if _,e=f.ReadAt(mz[:],0);e!=nil||string(mz[:])!="MZ"{return d,godotErr("EXE_INVALIDO")}
 if d,ok:=godotEmbedded(f);ok{
  d.Root=root;d.Kind="embedded-pck";d.Launcher=p;d.PackPath=p
  return godotExportCandidate(d,f),nil
 }
 packs:=[]string{};for _,q:=range []string{strings.TrimSuffix(p,filepath.Ext(p))+".pck",p+".pck"}{if godotFile(q){packs=append(packs,q)}}
 if len(packs)!=1{return d,godotErr("PCK_AUSENTE_O_AMBIGUO")}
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
 if e!=nil||json.Unmarshal(b,&m)!=nil||m.Schema!=godotSchema||m.Bridge!=hash(godotBridge)||m.Override!=hash([]byte(godotOverride)){return m,godotErr("PROPIEDAD_NO_VERIFICADA")}
 return m,nil
}
func godotIdle(side string)error{
 if !godotAbsent(filepath.Join(side,"active.lock")){return godotErr("CERRAR_JUEGO")}
 entries,e:=os.ReadDir(side);if e!=nil{return e}
 for _,n:=range entries{if strings.HasPrefix(n.Name(),"session-")&&strings.HasSuffix(n.Name(),".json"){return godotErr("SESION_PRESENTE")}}
 return nil
}
func godotPayload(p *packageReader)(map[string]string,error){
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
 for n,h:=range want{
  if !safeFile(n)||m.Engine[n]!=h{return godotErr("VERSION_DISTINTA")}
  p:=filepath.Join(side,"engine",filepath.FromSlash(n));if !godotFile(p){return godotErr("MOTOR_NO_VERIFICADO")}
  got,e:=digestFile(p);if e!=nil||got!=h{return godotErr("MOTOR_NO_VERIFICADO")}
 }
 return nil
}
func godotStage(side string,p *packageReader,want map[string]string,target *godotTarget)error{
 if e:=os.Mkdir(side,0700);e!=nil{return e}
 if e:=createNew(filepath.Join(side,".gdignore"),nil);e!=nil{return e}
 for n,h:=range want{
  dst:=filepath.Join(side,"engine",filepath.FromSlash(n))
  if e:=os.MkdirAll(filepath.Dir(dst),0700);e!=nil{return e}
  rd,e:=p.files[n].Open();if e!=nil{return e}
  out,e:=os.OpenFile(dst,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if e!=nil{rd.Close();return e}
  sum:=sha256.New();_,e=io.Copy(io.MultiWriter(out,sum),rd);rd.Close()
  se,ce:=out.Sync(),out.Close()
  if e!=nil||se!=nil||ce!=nil||hex.EncodeToString(sum.Sum(nil))!=h{return godotErr("MOTOR_SHA")}
 }
 b,e:=json.Marshal(godotOwner{Schema:godotSchema,Bridge:hash(godotBridge),Override:hash([]byte(godotOverride)),Engine:want,Target:target});if e!=nil{return e}
 return createNew(filepath.Join(side,"owner-v1.json"),b)
}
func godotInstall(selected string,p *packageReader)error{
 d,e:=detectGodot(selected);if e!=nil{return e};if !d.installable(){return godotErr("PERFIL_43_NO_HABILITADO")}
 release,e:=godotLock(d.Root);if e!=nil{return e};defer release()
 side,hook,cfg:=filepath.Join(d.Root,godotSide),filepath.Join(d.Root,godotHook),filepath.Join(d.Root,"override.cfg")
 if !godotAbsent(cfg)||!godotAbsent(hook){return godotErr("ARCHIVO_EXISTENTE_NO_SOBRESCRIBIR")}
 // Revalidate under the installer lock. Never extract or rewrite the original pack.
 d,e=detectGodot(selected);if e!=nil{return e};if !d.installable(){return godotErr("PERFIL_43_NO_HABILITADO")}
 if d.Kind=="source"{
  project,e:=godotRead(filepath.Join(d.Root,"project.godot"),2<<20);if e!=nil{return e}
  if strings.Contains(strings.ToLower(string(project)),"iagodotbridge")||strings.Contains(strings.ToLower(string(project)),godotHook){return godotErr("AUTOLOAD_OCUPADO")}
 }
 target,e:=godotTargetFor(d);if e!=nil{return e}
 want,e:=godotPayload(p);if e!=nil{return e}
 stage,e:=os.MkdirTemp(d.Root,".ia-godot-stage-");if e!=nil{return e};defer os.RemoveAll(stage)
 fresh:=godotAbsent(side)
 if fresh{if e=godotStage(filepath.Join(stage,godotSide),p,want,target);e!=nil{return e}}else{
  m,e:=godotOwnerAt(side);if e!=nil{return e};if e=godotIdle(side);e!=nil{return e};if !godotSameTarget(m.Target,target){return godotErr("JUEGO_ORIGINAL_DISTINTO")};if e=godotVerifyEngine(side,m,want);e!=nil{return e}
 }
 sh:=filepath.Join(stage,godotHook)
 if e=os.Mkdir(sh,0700);e!=nil{return e};if e=createNew(filepath.Join(sh,"bridge.gd"),godotBridge);e!=nil{return e}
 // Stage a complete activation file; publish using hard link, which fails if cfg exists.
 sc:=filepath.Join(stage,"override.cfg");if e=createNew(sc,[]byte(godotOverride));e!=nil{return e}
 if fresh{if e=os.Rename(filepath.Join(stage,godotSide),side);e!=nil{return e}}
 if e=os.Rename(sh,hook);e!=nil{if fresh{_ =os.Rename(side,filepath.Join(stage,godotSide))};return e}
 if e=os.Link(sc,cfg);e!=nil{_ =os.Rename(hook,sh);if fresh{_ =os.Rename(side,filepath.Join(stage,godotSide))};return godotErr("ACTIVACION_NO_PUBLICADA")}
 return nil
}
func godotRecover(selected string)error{
 d,e:=detectGodot(selected);if e!=nil{return e};if !d.installable(){return godotErr("PERFIL_43_NO_HABILITADO")}
 release,e:=godotLock(d.Root);if e!=nil{return e};defer release()
 side,hook,cfg:=filepath.Join(d.Root,godotSide),filepath.Join(d.Root,godotHook),filepath.Join(d.Root,"override.cfg")
 m,e:=godotOwnerAt(side);if e!=nil{return e};if e=godotIdle(side);e!=nil{return e}
 target,e:=godotTargetFor(d);if e!=nil{return e};if !godotSameTarget(m.Target,target){return godotErr("JUEGO_ORIGINAL_DISTINTO")}
 b,e:=godotRead(cfg,4096);if e!=nil||hash(b)!=m.Override{return godotErr("OVERRIDE_AJENO")}
 b,e=godotRead(filepath.Join(hook,"bridge.gd"),256<<10);if e!=nil||hash(b)!=m.Bridge{return godotErr("BRIDGE_AJENO")}
 entries,e:=os.ReadDir(hook);if e!=nil||len(entries)!=1||entries[0].Name()!="bridge.gd"{return godotErr("HOOK_CONTIENE_ARCHIVOS_AJENOS")}
 q,e:=os.MkdirTemp(side,"retired-");if e!=nil{return e}
 if e=os.Rename(cfg,filepath.Join(q,"override.cfg"));e!=nil{return e}
 if e=os.Rename(hook,filepath.Join(q,godotHook));e!=nil{
  if os.Link(filepath.Join(q,"override.cfg"),cfg)==nil{_ =os.Remove(filepath.Join(q,"override.cfg"));_ =os.Remove(q);return godotErr("RESTAURACION_REVERTIDA")}
  return godotErr("DESACTIVADO_HOOK_PENDIENTE")
 }
 return nil
}
func godotStatus(selected string)(string,error){
 d,e:=detectGodot(selected);if e!=nil{return "",e}
 if !d.installable(){return d.summary()+" | SOLO INSPECCION",nil}
 m,e:=godotOwnerAt(filepath.Join(d.Root,godotSide));if e!=nil{return d.summary()+" | SIN INSTALACION PROPIA",nil}
 if !godotTargetNamesMatch(m.Target,d){return d.summary()+" | PROPIEDAD DE OTRO JUEGO",nil}
 b,e:=godotRead(filepath.Join(d.Root,"override.cfg"),4096)
 if e!=nil||hash(b)!=m.Override{return d.summary()+" | DESACTIVADO O CONFIGURACION AJENA",nil}
 b,e=godotRead(filepath.Join(d.Root,godotHook,"bridge.gd"),256<<10)
 if e!=nil||hash(b)!=m.Bridge{return d.summary()+" | PUENTE ALTERADO",nil}
 return d.summary()+" | ARCHIVOS INSTALADOS; confirmar activacion con F10",nil
}
