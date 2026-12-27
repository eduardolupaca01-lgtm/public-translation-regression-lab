package main

// Native Tyrano installer. Never extracts the game, replaces the game EXE,
// rewrites packages or launches the shared WEB/WebView2 player.
import (
 "archive/zip"
 "bytes"
 "crypto/sha256"
 "encoding/binary"
 "encoding/hex"
 "encoding/json"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "strings"
 "strconv"
 "time"
)

var tyranoNativeLauncherBytes []byte
const tyranoNativeSchema="ia-tyrano-native-v8"
const tyranoV7Schema="ia-tyrano-native-v7"
const tyranoPreviousSchema="ia-tyrano-native-v6"
const tyranoMarkerName=".ia-tyrano-install-v2"
const tyranoNativeRevision="native-nw-electron-v8"
const tyranoNativeDir="TYRANO-NATIVE"

type tyranoNativePlan struct {
 source, archive, profile string
 scenes int
}
func(p *tyranoNativePlan)summary()string{
 return fmt.Sprintf("TYRANO V8 | %s | escenas=%d | EXE ORIGINAL | archivos de juego intactos | sin WebView2",p.profile,p.scenes)
}
func tyranoNativeRoot(origin string)string{return filepath.Join(origin,"IA Traductora",tyranoNativeDir)}
func tyranoNativePackagePath(root,rel string)string{
 if rel==""{return ""}
 return filepath.Join(root,filepath.FromSlash(rel))
}
func tyranoNativePE(source string)error{
 if !ordinary(source)||!vxaceCloneOrdinaryPath(source)||vxaceCloneCheckAncestors(filepath.Dir(source))!=nil{return tyranoErr("RUTA_INVALIDA")}
 if !strings.EqualFold(filepath.Ext(source),".exe")||strings.EqualFold(filepath.Base(source),tyranoPlayer){return tyranoErr("SELECCIONA_EXE_ORIGINAL")}
 // Electron releases may contain COFF symbol/debug metadata unsupported by
 // debug/pe.Open. We only need a structurally valid executable image, not
 // its debug symbols or resource table. Its independent Tyrano markers
 // must still be verified before installation.
 f,e:=os.Open(source);if e!=nil{return tyranoErr("EXE_NO_VERIFICADO")};defer f.Close()
 st,e:=f.Stat();if e!=nil||st.Size()<256{return tyranoErr("EXE_NO_VERIFICADO")}
 fail:=tyranoErr("EXE_NO_VERIFICADO")
 var dos [64]byte;if _,e=f.ReadAt(dos[:],0);e!=nil||string(dos[:2])!="MZ"{return fail}
 u:=binary.LittleEndian;off:=int64(u.Uint32(dos[60:64]))
 if off<64||off>1024*1024||off+24>st.Size(){return fail}
 var coff [24]byte;if _,e=f.ReadAt(coff[:],off);e!=nil||string(coff[:4])!="PE\x00\x00"{return fail}
 machine,sections,optSize,flags:=u.Uint16(coff[4:6]),u.Uint16(coff[6:8]),u.Uint16(coff[20:22]),u.Uint16(coff[22:24])
 if (machine!=0x14c&&machine!=0x8664)||sections<1||sections>96||flags&2==0||flags&0x2000!=0||optSize<96||optSize>4096{return fail}
 end:=off+24+int64(optSize)+int64(sections)*40;if end>st.Size(){return fail}
 opt:=make([]byte,int(optSize));if _,e=f.ReadAt(opt,off+24);e!=nil{return fail}
 magic:=u.Uint16(opt[:2]);if (machine==0x14c&&magic!=0x10b)||(machine==0x8664&&(magic!=0x20b||optSize<112)){return fail}
 entry,image,headers:=u.Uint32(opt[16:20]),u.Uint32(opt[56:60]),u.Uint32(opt[60:64])
 if image==0||entry==0||entry>=image||int64(headers)<end||int64(headers)>st.Size(){return fail}
 for i:=0;i<int(sections);i++{
  var section [40]byte;if _,e=f.ReadAt(section[:],off+24+int64(optSize)+int64(i)*40);e!=nil{return fail}
  size,ptr:=uint64(u.Uint32(section[16:20])),uint64(u.Uint32(section[20:24]))
  if size>0&&(ptr<uint64(headers)||ptr+size>uint64(st.Size())){return fail}
 }
 return nil
}
func tyranoNativeMarkers(index,manifest []byte,engine bool,scenes int)error{
 b:=bytes.ToLower(index)
 if !bytes.Contains(b,[]byte("<head"))||!bytes.Contains(b,[]byte("tyrano/"))||!engine||scenes==0{return tyranoErr("MARCADORES_NATIVOS_NO_ENCONTRADOS")}
 if len(manifest)==0||!bytes.Contains(bytes.ToLower(manifest),[]byte("main")){return tyranoErr("MANIFIESTO_NATIVO_INVALIDO")}
 return nil
}
func tyranoNativeZip(source string)(int,error){
 f,e:=os.Open(source);if e!=nil{return 0,e};defer f.Close()
 st,e:=f.Stat();if e!=nil{return 0,e}
 z,e:=zip.NewReader(f,st.Size());if e!=nil{return 0,tyranoErr("ZIP_NO_VERIFICADO")}
 if len(z.File)>100000{return 0,tyranoErr("PAQUETE_LIMITES")}
 var index,manifest []byte;engine:=false;scenes:=0
 for _,m:=range z.File{
  switch m.Name{
  case "index.html","package.json":
   if m.UncompressedSize64>1024*1024||m.Flags&1!=0{return 0,tyranoErr("MARCADOR_INVALIDO")}
   r,e:=m.Open();if e!=nil{return 0,e}
   b,e:=io.ReadAll(io.LimitReader(r,1024*1024+1));r.Close();if e!=nil||uint64(len(b))!=m.UncompressedSize64{return 0,tyranoErr("MARCADOR_INVALIDO")}
   if m.Name=="index.html"{index=b}else{manifest=b}
  case "tyrano/tyrano.js":engine=m.UncompressedSize64>0
  default:if strings.HasPrefix(m.Name,"data/scenario/")&&strings.HasSuffix(strings.ToLower(m.Name),".ks"){scenes++}
  }
 }
 return scenes,tyranoNativeMarkers(index,manifest,engine,scenes)
}
// Parse only the exact core markers. The native Electron runtime owns its
// other resources, unpacked modules, resource paths and save data.
func tyranoNativeASAR(source string)(int,error){
 if !ordinary(source)||!vxaceCloneOrdinaryPath(source)||vxaceCloneCheckAncestors(filepath.Dir(source))!=nil{return 0,tyranoErr("ASAR_NO_VERIFICADO")}
 f,e:=os.Open(source);if e!=nil{return 0,e};defer f.Close()
 st,e:=f.Stat();if e!=nil{return 0,e}
 var h [16]byte;if _,e=f.ReadAt(h[:],0);e!=nil{return 0,tyranoErr("ASAR_CABECERA")}
 u:=binary.LittleEndian;header,n:=uint64(u.Uint32(h[4:8])),uint64(u.Uint32(h[12:16]));base:=8+header
 if u.Uint32(h[:4])!=4||header<8||header>32*1024*1024||n==0||n+8>header||header-(n+8)>3||uint64(u.Uint32(h[8:12]))+4!=header||header%4!=0||base>uint64(st.Size()){return 0,tyranoErr("ASAR_CABECERA")}
 raw:=make([]byte,int(n));if _,e=f.ReadAt(raw,16);e!=nil{return 0,e}
 if !tyranoASARUniqueJSON(raw){return 0,tyranoErr("ASAR_INDICE_INVALIDO")}
 var root tyranoASARNode;if json.Unmarshal(raw,&root)!=nil||root.Files==nil{return 0,tyranoErr("ASAR_INDICE_INVALIDO")}
 read:=func(node tyranoASARNode)([]byte,error){
  if node.Size==nil||*node.Size>1024*1024||node.Unpacked||node.Link!=""{return nil,tyranoErr("MARCADOR_INVALIDO")}
  off,e:=strconv.ParseUint(node.Offset,10,64);if e!=nil||off>uint64(st.Size())-base||*node.Size>uint64(st.Size())-base-off{return nil,tyranoErr("ASAR_OFFSET_INVALIDO")}
  b:=make([]byte,int(*node.Size));_,e=f.ReadAt(b,int64(base+off));return b,e
 }
 index,e:=read(root.Files["index.html"]);if e!=nil{return 0,e}
 manifest,e:=read(root.Files["package.json"]);if e!=nil{return 0,e}
 engine:=root.Files["tyrano"].Files["tyrano.js"];scenes:=0
 var walk func(map[string]tyranoASARNode,int)
 walk=func(nodes map[string]tyranoASARNode,depth int){if depth>64||scenes>100000{return};for n,v:=range nodes{if v.Files!=nil{walk(v.Files,depth+1)}else if strings.HasSuffix(strings.ToLower(n),".ks")&&v.Size!=nil&&*v.Size>0{scenes++}}}
 walk(root.Files["data"].Files["scenario"].Files,0)
 return scenes,tyranoNativeMarkers(index,manifest,engine.Size!=nil&&*engine.Size>0,scenes)
}
func tyranoNativeLoose(root string)(int,error){
 if vxaceCloneCheckAncestors(root)!=nil{return 0,tyranoErr("RUTA_INVALIDA")}
 read:=func(n string)([]byte,error){p:=filepath.Join(root,n);if !ordinary(p)||!vxaceCloneOrdinaryPath(p){return nil,tyranoErr("MARCADOR_INVALIDO")};st,e:=os.Stat(p);if e!=nil||st.Size()>1024*1024{return nil,tyranoErr("MARCADOR_INVALIDO")};return os.ReadFile(p)}
 index,e:=read("index.html");if e!=nil{return 0,e}
 manifest,e:=read("package.json");if e!=nil{return 0,e}
 scenes:=0;_ = filepath.WalkDir(filepath.Join(root,"data","scenario"),func(p string,d os.DirEntry,e error)error{if e==nil&&!d.IsDir()&&strings.EqualFold(filepath.Ext(p),".ks"){scenes++};return nil})
 return scenes,tyranoNativeMarkers(index,manifest,ordinary(filepath.Join(root,"tyrano","tyrano.js")),scenes)
}
func tyranoNativeDetect(source string)(*tyranoNativePlan,error){
 source,e:=filepath.Abs(source);if e!=nil{return nil,e}
 if e=tyranoNativePE(source);e!=nil{return nil,e}
 origin:=filepath.Dir(source)
 // Electron first, regardless of the presence of a ZIP-like PE overlay.
 for _,name:=range []string{"resources/app.asar","package.nw"}{
  f:=tyranoNativePackagePath(origin,name);if _,e=os.Stat(f);e!=nil{continue}
  if name=="resources/app.asar"{n,e:=tyranoNativeASAR(f);if e==nil{return &tyranoNativePlan{source,name,"electron-asar",n},nil};return nil,e}
  n,e:=tyranoNativeZip(f);if e==nil{return &tyranoNativePlan{source,name,"nw-package",n},nil}
 }
 if n,e:=tyranoNativeZip(source);e==nil{return &tyranoNativePlan{source,filepath.Base(source),"nw-exe",n},nil}
 for _,name:=range []string{"resources/app","."}{if n,e:=tyranoNativeLoose(filepath.Join(origin,filepath.FromSlash(name)));e==nil{return &tyranoNativePlan{source,name,"native-loose",n},nil}}
 return nil,tyranoErr("MARCADORES_NATIVOS_NO_ENCONTRADOS")
}
type tyranoNativeReceipt struct{
 Schema string `json:"schema"`
 Source string `json:"source"`
 Archive string `json:"archive"`
 Profile string `json:"profile"`
 LauncherSHA string `json:"launcher_sha256"`
 Models map[string]string `json:"models"`
}
func tyranoNativeRead(origin string)(r tyranoNativeReceipt,e error){
 p:=filepath.Join(tyranoNativeRoot(origin),"receipt.json")
 if !ordinary(p)||!vxaceCloneOrdinaryPath(p)||vxaceCloneCheckAncestors(filepath.Dir(p))!=nil{return r,tyranoErr("NATIVE_NO_INSTALADO")}
 st,e:=os.Stat(p);if e!=nil||st.Size()>16384{return r,tyranoErr("NATIVE_MANIFIESTO_INVALIDO")}
 raw,e:=os.ReadFile(p);if e!=nil||json.Unmarshal(raw,&r)!=nil||(r.Schema!=tyranoNativeSchema&&r.Schema!=tyranoV7Schema&&r.Schema!=tyranoPreviousSchema)||r.Source==""||filepath.Base(r.Source)!=r.Source||strings.EqualFold(r.Source,tyranoPlayer){return r,tyranoErr("NATIVE_MANIFIESTO_INVALIDO")}
 return r,nil
}
func tyranoNativeVerify(origin string)(tyranoNativeReceipt,error){
 r,e:=tyranoNativeRead(origin);if e!=nil{return r,e}
 f:=filepath.Join(origin,tyranoPlayer);if !ordinary(f)||!vxaceCloneOrdinaryPath(f){return r,tyranoErr("LANZADOR_NO_VERIFICADO")}
 h,e:=digestFile(f);if e!=nil||h!=r.LauncherSHA{return r,tyranoErr("LANZADOR_NO_VERIFICADO")}
 return r,nil
}
type tyranoInstallMarker struct{
 Schema string `json:"schema"`
 Motor string `json:"motor"`
 Revision string `json:"revision"`
 GameEXE string `json:"game_exe"`
 GameSHA string `json:"game_sha256"`
 LauncherSHA string `json:"launcher_sha256"`
 WorkerSHA string `json:"worker_sha256"`
 Profile string `json:"profile"`
}
func tyranoMarkerExisting(origin,source string)(os.FileInfo,error){
 p:=filepath.Join(origin,tyranoMarkerName)
 st,e:=os.Lstat(p);if os.IsNotExist(e){return nil,nil};if e!=nil{return nil,e}
 if !st.Mode().IsRegular()||st.Size()>8192||!vxaceCloneOrdinaryPath(p){return nil,tyranoErr("MARCADOR_EXISTENTE_NO_VERIFICADO")}
 raw,e:=os.ReadFile(p);var m tyranoInstallMarker
 if e!=nil||json.Unmarshal(raw,&m)!=nil||m.Schema!="ia-tyrano-install-v2"||m.Motor!="TYRANO"||!strings.EqualFold(m.GameEXE,source){return nil,tyranoErr("MARCADOR_EXISTENTE_NO_VERIFICADO")}
 return st,nil
}
func tyranoPublishMarker(origin string,m tyranoInstallMarker,old os.FileInfo)error{
 p:=filepath.Join(origin,tyranoMarkerName)
 raw,e:=json.Marshal(m);if e!=nil{return e}
 if old==nil{return createNew(p,raw)}
 if present,e:=os.ReadFile(p);e==nil&&bytes.Equal(present,raw){return nil}
 tmp,e:=os.CreateTemp(origin,".ia-tyrano-marker-");if e!=nil{return e}
 n:=tmp.Name();defer os.Remove(n)
 _,we:=tmp.Write(raw);ce:=tmp.Close();if we!=nil{return we};if ce!=nil{return ce}
 return vxaceReplaceOnce(n,p,old)
}
func tyranoNativeInstall(source string,pkg *packageReader)(string,error){
 p,e:=tyranoNativeDetect(source);if e!=nil{return "",e}
 if pkg==nil||len(tyranoNativeLauncherBytes)<1024||!bytes.HasPrefix(tyranoNativeLauncherBytes,[]byte("MZ")){return "",tyranoErr("NATIVE_NO_INCLUIDO")}
 origin:=filepath.Dir(p.source);base:=filepath.Join(origin,"IA Traductora");root:=tyranoNativeRoot(origin);launcher:=filepath.Join(origin,tyranoPlayer)
 if e=os.MkdirAll(base,0700);e!=nil||vxaceCloneCheckAncestors(base)!=nil{return "",tyranoErr("DESTINO_INVALIDO")}
 markerInfo,e:=tyranoMarkerExisting(origin,filepath.Base(p.source));if e!=nil{return "",e}
 oldFile,le:=os.Lstat(launcher)
 var old tyranoNativeReceipt;hadNative:=false
 if le==nil{
  if !oldFile.Mode().IsRegular()||!vxaceCloneOrdinaryPath(launcher){return "",tyranoErr("DESTINO_EXISTENTE_NO_VERIFICADO")}
  if old,e=tyranoNativeVerify(origin);e==nil{hadNative=true;if old.Source!=filepath.Base(p.source){return "",tyranoErr("ORIGEN_DISTINTO")}}
  if !hadNative{
   // Upgrade only our exact previous WebView player. Leave that copy and
   // any saves intact; never launch it again or delete user data.
   hash,e:=digestFile(launcher);if e!=nil||hash!=pkg.manifest.Files["webhost/"+webPlayer]{return "",tyranoErr("DESTINO_EXISTENTE_NO_VERIFICADO")}
  }
 }else if !os.IsNotExist(le){return "",le}
 if _,e=os.Lstat(root);e==nil&&!hadNative{return "",tyranoErr("DESTINO_EXISTENTE_NO_VERIFICADO")}else if e!=nil&&!os.IsNotExist(e){return "",e}
 want:=fmt.Sprintf("%x",sha256.Sum256(tyranoNativeLauncherBytes))
 gameHash,e:=digestFile(p.source);if e!=nil{return "",tyranoErr("EXE_HASH_NO_LEIBLE")}
 marker:=tyranoInstallMarker{"ia-tyrano-install-v2","TYRANO",tyranoNativeRevision,filepath.Base(p.source),gameHash,want,want,p.profile}
 receipt:=tyranoNativeReceipt{tyranoNativeSchema,filepath.Base(p.source),p.archive,p.profile,want,map[string]string{}}
 if hadNative&&old.LauncherSHA==want&&old.Archive==p.archive&&old.Profile==p.profile{
  complete:=true
  for _,name:=range iaSortedFiles(pkg){
   if !strings.HasPrefix(name,"models/opus_en_es/")&&!strings.HasPrefix(name,"models/opus_ja_es/"){continue}
   f:=filepath.Join(root,filepath.FromSlash(name))
   if !ordinary(f)||!vxaceCloneOrdinaryPath(f)||old.Models[name]!=pkg.manifest.Files[name]{complete=false;break}
   h,e:=digestFile(f);if e!=nil||h!=old.Models[name]{complete=false;break}
  }
  if complete{if e=tyranoPublishMarker(origin,marker,markerInfo);e!=nil{return "",tyranoErr("MARCADOR_PUBLICACION_FALLO")};return launcher,nil}
 }
 // Reuse exact model bytes and only install selected OPUS files, not the
 // general sidecar, WEB host, game assets, or another motor.
 stage,e:=os.MkdirTemp(base,".tyrano-native-stage-");if e!=nil{return "",e};defer os.RemoveAll(stage)
 for _,name:=range iaSortedFiles(pkg){
  if !strings.HasPrefix(name,"models/opus_en_es/")&&!strings.HasPrefix(name,"models/opus_ja_es/"){continue}
  z:=pkg.files[name];if z==nil{return "",tyranoErr("MODELO_FALTANTE")}
  to:=filepath.Join(stage,filepath.FromSlash(name))
  if e=os.MkdirAll(filepath.Dir(to),0700);e!=nil{return "",e}
  in,e:=z.Open();if e!=nil{return "",e}
  out,e:=os.OpenFile(to,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{in.Close();return "",e}
  h:=sha256.New();n,ce:=io.Copy(io.MultiWriter(out,h),in);ie:=in.Close();oe:=out.Close()
  if ce!=nil||ie!=nil||oe!=nil||uint64(n)!=z.UncompressedSize64||hex.EncodeToString(h.Sum(nil))!=pkg.manifest.Files[name]{return "",tyranoErr("MODELO_SHA_INVALIDO")}
  receipt.Models[name]=pkg.manifest.Files[name]
 }
 for _,lang:=range []string{"en","ja"}{if receipt.Models["models/opus_"+lang+"_es/model.bin"]==""{return "",tyranoErr("MODELO_FALTANTE")}}
 raw,e:=json.MarshalIndent(receipt,"","  ");if e!=nil{return "",e}
 if e=createNew(filepath.Join(stage,"receipt.json"),raw);e!=nil{return "",e}
 temporary:=filepath.Join(stage,".launcher.exe");if e=createNew(temporary,tyranoNativeLauncherBytes);e!=nil{return "",e}
 var previous string
 if hadNative{
  lock:=filepath.Join(root,"session.lock")
  if _,e:=os.Stat(lock);e==nil{if !ordinary(lock)||!vxaceCloneOrdinaryPath(lock){return "",tyranoErr("DESTINO_INVALIDO")};f,err:=os.OpenFile(lock,os.O_RDWR,0);if err!=nil{return "",tyranoErr("CIERRA_TYRANO_ANTES_DE_ACTUALIZAR")};f.Close()}
  previous=filepath.Join(base,fmt.Sprintf(".tyrano-native-backup-%d",time.Now().UnixNano()))
  if e=os.Rename(root,previous);e!=nil{return "",tyranoErr("CIERRA_TYRANO_ANTES_DE_ACTUALIZAR")}
 }
 if e=os.Rename(stage,root);e!=nil{if previous!=""{_ = os.Rename(previous,root)};return "",e}
 temporary=filepath.Join(root,".launcher.exe")
 if le==nil{e=vxaceReplaceOnce(temporary,launcher,oldFile)}else{e=vxaceCloneFile(temporary,launcher)}
 if e!=nil{
  _=os.Rename(root,stage);if previous!=""{_ = os.Rename(previous,root)};return "",e
 }
 _=os.Remove(temporary)
 if previous!=""{
  // Preserve translation memory; do not remove unverified existing data.
  oldCache:=filepath.Join(previous,"IA Traductora",".local","Rpg","cache");newCache:=filepath.Join(root,"IA Traductora",".local","Rpg","cache");_ = os.MkdirAll(filepath.Dir(newCache),0700)
  if st,e:=os.Stat(oldCache);e==nil&&st.IsDir()&&vxaceCloneOrdinaryPath(oldCache){_ = os.Rename(oldCache,newCache)}
  // The V7 UI format remains exactly the same in V8. Move only this
  // translator-owned cache; the original graphics are never changed.
  if old.Schema==tyranoV7Schema||old.Schema==tyranoNativeSchema{
   oldUI:=filepath.Join(previous,"ui-cache");newUI:=filepath.Join(root,"ui-cache")
   if st,e:=os.Stat(oldUI);e==nil&&st.IsDir()&&vxaceCloneCheckAncestors(oldUI)==nil{_ = os.Rename(oldUI,newUI)}
  }
 }
 if e=tyranoPublishMarker(origin,marker,markerInfo);e!=nil{return "",tyranoErr("MARCADOR_PUBLICACION_FALLO")}
 return launcher,nil
}
func tyranoNativeDiagnostic(origin string)string{
 if _,e:=tyranoNativeVerify(origin);e!=nil{return "[IA_TYRANO] Sin instalación nativa V8."}
 lines:="[IA_TYRANO] V8 nativo verificado | EXE original | sin copia | F10"
 f:=filepath.Join(tyranoNativeRoot(origin),"status.json");if st,e:=os.Stat(f);e==nil&&st.Size()<8192&&ordinary(f)&&vxaceCloneOrdinaryPath(f){if b,e:=os.ReadFile(f);e==nil&&json.Valid(b){lines+="\r\n"+string(b)}}
 return lines
}
