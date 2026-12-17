package main

// Servidor v2: instalador propio para RPG Maker MV/MZ. Sin llamadas al
// instalador/ejecutable, registro o rutas de otra aplicación.
import(
 "archive/zip"
 "bytes"
 "crypto/sha256"
 "encoding/binary"
 "encoding/hex"
 "encoding/json"
 "errors"
 "flag"
 "fmt"
 "io"
 "os"
 "path"
 "path/filepath"
 "strings"
 "servidor-v2/unity_ra"
)

const (
 packageSchema="ia-traductora-package-v1"
 ownerSchema="ia-traductora-owner-v1"
 packageMagic="SERVIDOR2ZIPSHA1" // exactamente 16 bytes
 brandFolder="IA Traductora"
 pluginName="IATraductora"
 // The JS payload now includes the read-only SOLData runtime adapter.
 installerBuildID="RPG-MVMZ-R42-20261127"
 packageBuildID="RPG-MVMZ-R47-MULTIENGINE-20261202"
 maxArchive=int64(900*1024*1024)
)
type packageManifest struct{
 Schema string `json:"schema"`
 Files map[string]string `json:"files"`
}
type ownerManifest struct{
 Schema string `json:"schema"`
 WorkerSHA string `json:"worker_sha256"`
 PluginSHA string `json:"plugin_sha256"`
 Product string `json:"product,omitempty"`
 VXACEHelperSHA string `json:"vxace_helper_sha256,omitempty"`
 VXACEPluginSHA string `json:"vxace_plugin_sha256,omitempty"`
 VXACEPluginBuild string `json:"vxace_plugin_build,omitempty"`
}
type installReceipt struct{
 Schema string `json:"schema"`
 BeforeSHA string `json:"before_sha256"`
 AfterSHA string `json:"after_sha256"`
 PluginSHA string `json:"plugin_sha256"`
 Status string `json:"status"`
}
type packageReader struct{
 f *os.File
 archive *zip.Reader
 files map[string]*zip.File
 manifest packageManifest
 jsonFiles map[string]*zip.File
 jsonSHA map[string]string
}
func (p *packageReader)Close(){if p.f!=nil{_ =p.f.Close()}}
func hash(b []byte)string{h:=sha256.Sum256(b);return hex.EncodeToString(h[:])}
func ordinary(file string)bool{st,err:=os.Lstat(file);return err==nil&&st.Mode().IsRegular()&&st.Mode()&os.ModeSymlink==0}
func safeFile(name string)bool{
 return name!=""&&name==path.Clean(name)&&!strings.HasPrefix(name,"/")&&
 !strings.Contains(name,"\\")&&!strings.HasPrefix(name,"../")&&name!=".."&&
 !strings.HasPrefix(name,"./")&& !strings.Contains(name,":")
}
func readPackage(filename string)(*packageReader,error){
 f,err:=os.Open(filename);if err!=nil{return nil,err}
 good:=false;defer func(){if !good{_ = f.Close()}}()
 stat,err:=f.Stat();if err!=nil{return nil,err}
 if stat.Size()<56{return nil,errors.New("IA_FALTA_PAQUETE_NEURONAL")}
 footer:=make([]byte,56)
 if _,err=f.ReadAt(footer,stat.Size()-56);err!=nil{return nil,err}
 if string(footer[40:])!=packageMagic{return nil,errors.New("IA_PAQUETE_NO_ADJUNTADO")}
 size:=int64(binary.LittleEndian.Uint64(footer[:8]))
 if size<1024||size>maxArchive||size>stat.Size()-56{return nil,errors.New("IA_PAQUETE_TAMANO")}
 reader:=io.NewSectionReader(f,stat.Size()-56-size,size)
 digest:=sha256.New()
 if _,err=io.Copy(digest,reader);err!=nil{return nil,err}
 if !bytes.Equal(digest.Sum(nil),footer[8:40]){return nil,errors.New("IA_PAQUETE_SHA_INCORRECTO")}
 zr,err:=zip.NewReader(io.NewSectionReader(f,stat.Size()-56-size,size),size)
 if err!=nil{return nil,errors.New("IA_PAQUETE_ZIP_INVALIDO")}
 files:=map[string]*zip.File{};var sum int64
 ordinaryCount,offlineCount,raCount,siglusCount,siglusLiveCount,bgiCount,softpalCount:=0,0,0,0,0,0,0
 offlineNames:=map[string]mvJSONRuntimePathEntry{}
 for _,item:=range zr.File{
  if !safeFile(item.Name)||item.FileInfo().IsDir()||item.Mode()&os.ModeSymlink!=0||
    item.UncompressedSize64>uint64(maxArchive){return nil,errors.New("IA_PAQUETE_RUTA_PELIGROSA")}
  if _,exists:=files[item.Name];exists{return nil,errors.New("IA_PAQUETE_REPETIDO")}
  if strings.HasPrefix(strings.ToLower(item.Name),"json-runtime/"){
   if !item.Mode().IsRegular()||!mvJSONRuntimeName(item.Name)||!mvJSONRuntimeSizeValid(item.Name,item.UncompressedSize64)||!mvJSONRuntimeAddPath(offlineNames,item.Name){return nil,mvJSONError("RUNTIME_PAQUETE_INVALIDO")}
   offlineCount++
  }else if strings.HasPrefix(strings.ToLower(item.Name),"siglus/"){
   if (item.Name!="siglus/IATraductoraSiglus.exe"&&item.Name!="siglus/siglus-ssu.exe"&&item.Name!="siglus/LICENSE.txt"&&item.Name!="siglus/NOTICE.txt")||
      !item.Mode().IsRegular()||item.UncompressedSize64==0||item.UncompressedSize64>128<<20{
    return nil,errors.New("IA_SIGLUS_PAQUETE_INVALIDO")
   }
   siglusCount++
  }else if strings.HasPrefix(strings.ToLower(item.Name),"siglus-live/"){
   allowed:=map[string]int64{
    "siglus-live/SIGLUS-LIVE-PROBE.exe":128<<20,
    "siglus-live/siglus-live-hook.dll":128<<20,
    "siglus-live/MINHOOK-LICENSE.txt":64<<10,
   }
   limit,ok:=allowed[item.Name]
   if !ok||!item.Mode().IsRegular()||item.UncompressedSize64==0||item.UncompressedSize64>uint64(limit){
    return nil,errors.New("IA_SIGLUS_LIVE_PAQUETE_INVALIDO")
   }
   siglusLiveCount++
  }else if strings.HasPrefix(strings.ToLower(item.Name),"unity-ra/"){
   id:=strings.TrimSuffix(strings.TrimPrefix(item.Name,"unity-ra/"),".zip")
   pin,e:=unityra.InstallProfileByID(id)
   if e!=nil||item.Name!=unityra.ArchiveName(pin)||!item.Mode().IsRegular()||item.UncompressedSize64==0||item.UncompressedSize64>128<<20{return nil,errors.New("IA_UNITY_RA_PAQUETE_INVALIDO")}
   raCount++
  }else if strings.HasPrefix(strings.ToLower(item.Name),"bgi/"){
   allowed:=map[string]uint64{"bgi/BGI IA.exe":16<<20,"bgi/bgi_live.dll":32<<20}
   limit,ok:=allowed[item.Name]
   if !ok||!item.Mode().IsRegular()||item.UncompressedSize64<1024||item.UncompressedSize64>limit{return nil,errors.New("IA_BGI_PAQUETE_INVALIDO")}
   bgiCount++
  }else if strings.HasPrefix(strings.ToLower(item.Name),"softpal/"){
   if item.Name!="softpal/SoftPAL IA.exe"||!item.Mode().IsRegular()||
      item.UncompressedSize64<1024||item.UncompressedSize64>32<<20{
    return nil,errors.New("IA_SOFTPAL_PAQUETE_INVALIDO")
   }
   softpalCount++
  }else{ordinaryCount++}
  sum+=int64(item.UncompressedSize64)
  if sum>maxArchive||ordinaryCount>66||offlineCount>1024||raCount>8||siglusCount>4||siglusLiveCount>3||bgiCount>2||softpalCount>1{return nil,errors.New("IA_PAQUETE_EXPANSION")}
  files[item.Name]=item
 }
 mf:=files["manifest.json"]
 if mf==nil{return nil,errors.New("IA_FALTA_MANIFIESTO")}
 raw,err:=readZip(mf,256*1024);if err!=nil{return nil,err}
 var manifest packageManifest
 if json.Unmarshal(raw,&manifest)!=nil||manifest.Schema!=packageSchema||
 len(manifest.Files)!=len(files)-1{return nil,errors.New("IA_MANIFIESTO_INVALIDO")}
 for filename,sha:=range manifest.Files{
  if !safeFile(filename)||files[filename]==nil||len(sha)!=64{
   return nil,errors.New("IA_ARCHIVOS_MANIFIESTO_INCORRECTOS")
  }
  if strings.HasPrefix(filename,"unity-ra/"){
   pin,e:=unityra.InstallProfileByID(strings.TrimSuffix(strings.TrimPrefix(filename,"unity-ra/"),".zip"))
   if e!=nil||sha!=pin.ArchiveSHA256{return nil,errors.New("IA_UNITY_RA_SHA_NO_CERTIFICADO")}
  }
 }
 if bgiCount!=0{
  if bgiCount!=2||files["bgi/BGI IA.exe"]==nil||files["bgi/bgi_live.dll"]==nil{
   return nil,errors.New("IA_BGI_PAQUETE_INCOMPLETO")
  }
  for _,name:=range []string{"bgi/BGI IA.exe","bgi/bgi_live.dll"}{
   if len(manifest.Files[name])!=64{return nil,errors.New("IA_BGI_MANIFIESTO_INVALIDO")}
   raw,e:=readZip(files[name],32<<20)
   if e!=nil||!bgiX86PE(raw){return nil,errors.New("IA_BGI_ASSET_X86_INVALIDO")}
  }
 }
 if softpalCount!=0{
  item:=files["softpal/SoftPAL IA.exe"]
  if softpalCount!=1||item==nil||len(manifest.Files["softpal/SoftPAL IA.exe"])!=64{
   return nil,errors.New("IA_SOFTPAL_PAQUETE_INCOMPLETO")
  }
  raw,e:=readZip(item,32<<20)
  if e!=nil||!softpalX64PE(raw){return nil,errors.New("IA_SOFTPAL_LANZADOR_INVALIDO")}
 }
 if siglusCount!=0{
  if siglusCount!=4{return nil,errors.New("IA_SIGLUS_PAQUETE_INCOMPLETO")}
  for _,name:=range []string{"siglus/IATraductoraSiglus.exe","siglus/siglus-ssu.exe","siglus/LICENSE.txt","siglus/NOTICE.txt"}{
   if files[name]==nil||len(manifest.Files[name])!=64{return nil,errors.New("IA_SIGLUS_PAQUETE_INCOMPLETO")}
  }
  notice,e:=readZip(files["siglus/NOTICE.txt"],16*1024)
  if e!=nil||!bytes.Contains(notice,[]byte("SiglusSceneScriptUtility 0.5.10"))||
     !bytes.Contains(notice,[]byte("3aaf4ae98c9e269cc4bcf04d8b3860c425a06bdf")){
   return nil,errors.New("IA_SIGLUS_NOTICE_NO_VERIFICADO")
  }
  noticeHash:=sha256.Sum256(notice)
  if hex.EncodeToString(noticeHash[:])!=manifest.Files["siglus/NOTICE.txt"]{
   return nil,errors.New("IA_SIGLUS_NOTICE_SHA_INVALIDO")
  }
  license,e:=readZip(files["siglus/LICENSE.txt"],64*1024)
  if e!=nil||!bytes.Contains(license,[]byte("UNICODE LICENSE V3"))||
     !bytes.Contains(license,[]byte("Unicode, Inc.")){
   return nil,errors.New("IA_SIGLUS_LICENCIA_NO_VERIFICADA")
  }
  licenseHash:=sha256.Sum256(license)
  if hex.EncodeToString(licenseHash[:])!=manifest.Files["siglus/LICENSE.txt"]{
   return nil,errors.New("IA_SIGLUS_LICENCIA_SHA_INVALIDO")
  }
  if siglusLiveCount!=0{
   if siglusLiveCount!=3{return nil,errors.New("IA_SIGLUS_LIVE_PAQUETE_INCOMPLETO")}
   for _,name:=range []string{"siglus-live/SIGLUS-LIVE-PROBE.exe","siglus-live/siglus-live-hook.dll","siglus-live/MINHOOK-LICENSE.txt"}{
    if files[name]==nil||len(manifest.Files[name])!=64{return nil,errors.New("IA_SIGLUS_LIVE_PAQUETE_INCOMPLETO")}
   }
   probe,e:=readZip(files["siglus-live/SIGLUS-LIVE-PROBE.exe"],128<<20)
   if e!=nil||!siglusPackageX86PE(probe){return nil,errors.New("IA_SIGLUS_LIVE_PROBE_X86_INVALIDO")}
   hook,e:=readZip(files["siglus-live/siglus-live-hook.dll"],128<<20)
   if e!=nil||!siglusPackageX86PE(hook){return nil,errors.New("IA_SIGLUS_LIVE_HOOK_X86_INVALIDO")}
   liveLicense,e:=readZip(files["siglus-live/MINHOOK-LICENSE.txt"],64<<10)
   if e!=nil||!bytes.Contains(liveLicense,[]byte("Copyright (C) 2009-2017 Tsuda Kageyu."))||
      !bytes.Contains(liveLicense,[]byte("Redistribution and use in source and binary forms")){
    return nil,errors.New("IA_SIGLUS_LIVE_LICENCIA_NO_VERIFICADA")
   }
   liveLicenseHash:=sha256.Sum256(liveLicense)
   if hex.EncodeToString(liveLicenseHash[:])!=manifest.Files["siglus-live/MINHOOK-LICENSE.txt"]{
    return nil,errors.New("IA_SIGLUS_LIVE_LICENCIA_SHA_INVALIDO")
   }
  }
 }else if siglusLiveCount!=0{
  return nil,errors.New("IA_SIGLUS_LIVE_SIN_MOTOR_SIGLUS")
 }
 for _,name:=range []string{"IATraductora.exe","IATraductora.js","models/opus_ja_es/model.bin",
   "models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
   "models/opus_en_es/model.bin","models/opus_en_es/source.spm",
   "models/opus_en_es/target.spm"}{
  if files[name]==nil{return nil,errors.New("IA_MODELOS_NO_INCLUIDOS")}
 }
 // VX Ace support is optional for old MV/MZ packages, but the helper and
 // Ruby runtime must arrive together; never accept a half-packaged adapter.
 helperPresent:=files["vxace-helper.exe"]!=nil
 pluginPresent:=files["vxace/IATraductoraVXACE.rb"]!=nil
 if helperPresent!=pluginPresent{return nil,errors.New("IA_VXACE_PAQUETE_INCOMPLETO")}
 if helperPresent{
  if len(manifest.Files["vxace-helper.exe"])!=64||
     len(manifest.Files["vxace/IATraductoraVXACE.rb"])!=64{
   return nil,errors.New("IA_VXACE_MANIFIESTO_INVALIDO")
  }
 }
 if (files[xpLauncherAsset]!=nil)!=(files[xpPluginAsset]!=nil){return nil,errors.New("IA_RPGXP_PAQUETE_INCOMPLETO")}
 // Keep old packages readable; the optional desktop host is all-or-nothing.
 hostCount:=0
 for _,name:=range webHostFiles{if files["webhost/"+name]!=nil{hostCount++}}
 if hostCount!=0&&hostCount!=len(webHostFiles){return nil,errors.New("IA_WEB_HOST_PAQUETE_INCOMPLETO")}
 jsonFiles:=map[string]*zip.File{}
 jsonSHA:=map[string]string{}
 if offlineCount>0{
  for _,name:=range mvJSONRequiredRuntime{
   if files[name]==nil{return nil,mvJSONError("RUNTIME_PAQUETE_INCOMPLETO")}
  }
  for name,item:=range files{
   if strings.HasPrefix(name,"json-runtime/"){
    if !xpSHA(manifest.Files[name]){return nil,mvJSONError("RUNTIME_PAQUETE_INVALIDO")}
    jsonFiles[name]=item;jsonSHA[name]=manifest.Files[name]
    delete(files,name);delete(manifest.Files,name)
   }
  }
 }
 good=true
 return &packageReader{f:f,archive:zr,files:files,manifest:manifest,jsonFiles:jsonFiles,jsonSHA:jsonSHA},nil
}
func siglusPackageX86PE(raw []byte) bool {
 if len(raw)<64||string(raw[:2])!="MZ"{return false}
 offset:=int64(binary.LittleEndian.Uint32(raw[60:64]))
 if offset<64||offset>1024*1024||offset+26>int64(len(raw)){return false}
 header:=raw[offset:offset+26]
 return string(header[:4])=="PE\x00\x00"&&
  binary.LittleEndian.Uint16(header[4:6])==0x014c&&
  binary.LittleEndian.Uint16(header[24:26])==0x010b
}
func readZip(item *zip.File,limit int64)([]byte,error){
 if item==nil||int64(item.UncompressedSize64)>limit{return nil,errors.New("IA_ARCHIVO_EXCESIVO")}
 reader,err:=item.Open();if err!=nil{return nil,err};defer reader.Close()
 b,err:=io.ReadAll(io.LimitReader(reader,limit+1));if err!=nil||int64(len(b))>limit{
  return nil,errors.New("IA_LECTURA_ARCHIVO")
 }
 return b,nil
}
// Recognize a native MZ compressed database, not an arbitrary .jsono file.
func porCompressedDatabase(content string) bool {
 js:=filepath.Join(content,"js")
 data:=filepath.Join(content,"data")
 for _,dir:=range []string{content,js,filepath.Join(js,"plugins"),data}{
  st,err:=os.Lstat(dir);if err!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return false}
 }
 for _,n:=range []string{"POR_DatabaseEncoder.js","lz-string.min.js"}{
  if !ordinary(filepath.Join(js,"plugins",n)){return false}
 }
 for _,n:=range []string{"System.jsono","Actors.jsono","CommonEvents.jsono","MapInfos.jsono"}{
  file:=filepath.Join(data,n);if !ordinary(file){return false}
  st,err:=os.Stat(file);if err!=nil||st.Size()<4||st.Size()>2*1024*1024{return false}
 }
 registry:=filepath.Join(js,"plugins.js")
 if !ordinary(registry){return false}
 st,err:=os.Stat(registry);if err!=nil||st.Size()>2*1024*1024{return false}
 raw,err:=os.ReadFile(registry);if err!=nil{return false}
 _,entries,err:=parseRegistry(raw);if err!=nil{return false}
 active:=map[string]bool{}
 for _,entry:=range entries{
  var name string;var status bool
  if json.Unmarshal(entry["name"],&name)==nil&&json.Unmarshal(entry["status"],&status)==nil&&status{active[name]=true}
 }
 if !active["POR_DatabaseEncoder"]||!active["lz-string.min"]{return false}
 raw,err=os.ReadFile(filepath.Join(data,"System.jsono"))
 if err!=nil||len(raw)%4!=0{return false}
 body:=bytes.TrimRight(raw,"=")
 if len(body)==0||len(raw)-len(body)>3{return false}
 for _,c:=range body{if !((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='+'||c=='/'){return false}}
 return true
}
// SOLData is an observed MV deployment profile, not proof that an
// arbitrary binary file is decryptable. The game owns its loader.
// Require the complete MV core, normal directories and four consistent
// opaque database markers. No decoder, key, extraction or rename.
func soldataDatabase(content string) bool {
 js:=filepath.Join(content,"js")
 data:=filepath.Join(content,"data")
 for _,dir:=range []string{content,js,filepath.Join(js,"plugins"),data}{
  st,err:=os.Lstat(dir)
  if err!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return false}
 }
 for _,n:=range []string{"rpg_core.js","rpg_managers.js","rpg_objects.js","rpg_scenes.js","rpg_windows.js","plugins.js"}{
  f:=filepath.Join(js,n)
  if !ordinary(f){return false}
  st,err:=os.Stat(f)
  if err!=nil||st.Size()<=0||st.Size()>8*1024*1024{return false}
 }
 for _,n:=range []string{"System","Actors","CommonEvents","MapInfos"}{
  f:=filepath.Join(data,n+".soldata")
  if !ordinary(f){return false}
  st,err:=os.Stat(f)
  if err!=nil||st.Size()<16||st.Size()>32*1024*1024||st.Size()%16!=0{return false}
 }
 return true
}
// Detect deployed engines by original file markers, without running game code.
func engineAt(content string) string {
 js:=filepath.Join(content,"js")
 mv:=ordinary(filepath.Join(js,"rpg_core.js"))
 mz:=ordinary(filepath.Join(js,"rmmz_core.js"))
 if mv&&mz{return "AMBIGUOUS"}
 if !ordinary(filepath.Join(js,"plugins.js")){return ""}
 plain:=ordinary(filepath.Join(content,"data","System.json"))
 if !plain&&!(mz&&porCompressedDatabase(content))&&!(mv&&soldataDatabase(content)){return ""}
 if mz {
  for _,n:=range []string{"rmmz_managers.js","rmmz_objects.js","rmmz_scenes.js","rmmz_windows.js"}{
   if !ordinary(filepath.Join(js,n)){return "AMBIGUOUS"}
  }
  for _,dir:=range []string{content,js,filepath.Join(content,"data")}{
   st,err:=os.Lstat(dir);if err!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return "AMBIGUOUS"}
  }
  return "MZ"
 }
 if mv{return "MV"}
 return ""
}
func detectGame(gameEXE string)(string,string,error){
 absolute,err:=filepath.Abs(gameEXE);if err!=nil||!strings.EqualFold(filepath.Ext(absolute),".exe")||
 !ordinary(absolute){return "","",errors.New("IA_SELECCIONA_GAME_EXE")}
 root:=filepath.Dir(absolute);st,err:=os.Lstat(root)
 if err!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{
  return "","",errors.New("IA_JUEGO_RUTA_INVALIDA")
 }
 // Packed Cook Tool roots must not be mistaken for a loose RPG project.
 // The launch cache can be regenerated or removed by the vendor.
 if e:=cookToolPreflight(root);e!=nil{return "","",e}
 // Compiled plugin layouts are not ordinary plaintext plugin registries.
 if e:=mvnwbinGate(root);e!=nil{return "","",e}
 var chosen string
 for _,dir:=range []string{filepath.Join(root,"www"),root}{
  kind:=engineAt(dir)
  if kind=="AMBIGUOUS"{return "","",errors.New("IA_RPG_RUTAS_AMBIGUAS")}
  if kind!=""{
   if chosen!=""{return "","",errors.New("IA_RPG_RUTAS_AMBIGUAS")}
   chosen=dir
  }
 }
 // XP is a different Ruby runtime, not a JS or RGSS3 installation target.
 if matched,xpErr:=detectRPGXP(gameEXE);matched{
  if chosen!=""{return "","",errors.New("IA_RPG_RUTAS_AMBIGUAS")}
  if xpErr!=nil{return "","",xpErr}
  return "","",errors.New(rpgxpLooseRouteCode)
 }
 if chosen==""{return "","",errors.New("IA_SOLO_RPG_MAKER_MV_MZ")}
 if info,err:=os.Lstat(filepath.Join(chosen,"js","plugins"));err!=nil||!info.IsDir()||
 info.Mode()&os.ModeSymlink!=0{return "","",errors.New("IA_CARPETA_PLUGINS_INVALIDA")}
 return root,chosen,nil
}
func parseRegistry(reg []byte)(int,[]map[string]json.RawMessage,error){
 // MV produces static var $plugins = [{...},...]; no eval and no code execution.
 text:=strings.TrimPrefix(string(bytes.TrimPrefix(reg,[]byte{0xef,0xbb,0xbf})),"//")
 loc:=strings.Index(text,"var $plugins")
 if loc<0{return -1,nil,errors.New("IA_REGISTRO_MV_NO_ESTATICO")}
 start:=strings.IndexByte(text[loc:],'[')
 if start<0{return -1,nil,errors.New("IA_REGISTRO_SIN_LISTA")}
 start+=loc
 // Use JSON decoder for the bounded array; no dynamic JS support.
 decoder:=json.NewDecoder(strings.NewReader(text[start:]))
 var entries []map[string]json.RawMessage
 if decoder.Decode(&entries)!=nil||len(entries)>500{
  return -1,nil,errors.New("IA_PLUGIN_JS_NO_ADMITIDO")
 }
 // Determine exact closing bracket while respecting strings and escapes.
 depth,quoted,escaped:=0,false,false
 finish:=-1
 for i:=start;i<len(text);i++{
  c:=text[i]
  if quoted{
   if escaped{escaped=false}else if c=='\\'{escaped=true}else if c=='"'{quoted=false}
   continue
  }
  if c=='"'{quoted=true}else if c=='['{depth++}else if c==']'{
   depth--;if depth==0{finish=i;break}
  }
 }
 if finish<0{return -1,nil,errors.New("IA_REGISTRO_INCOMPLETO")}
 return finish+len(string(reg))-len(text),entries,nil
}
func checkEntries(entries []map[string]json.RawMessage)(bool,error){
 installed:=false
 for _,entry:=range entries{
  var name string;var enabled bool
  if json.Unmarshal(entry["name"],&name)!=nil{return false,errors.New("IA_COMPLEMENTO_SIN_NOMBRE")}
  _=json.Unmarshal(entry["status"],&enabled)
  if strings.EqualFold(name,pluginName){
   if installed{return false,errors.New("IA_COMPLEMENTO_REGISTRADO_DUPLICADO")}
   if !enabled{return false,errors.New("IA_COMPLEMENTO_DESACTIVADO")}
   installed=true
  }
  if enabled&&strings.EqualFold(name,"TenshixgameRPGLive"){
   return false,errors.New("IA_MIGRACION_PREVIA_REQUERIDA")
  }
 }
 return installed,nil
}
func appendRegistry(reg []byte)([]byte,error){
 return appendRegistryParams(reg,map[string]string{})
}
func appendRegistryParams(reg []byte,params map[string]string)([]byte,error){
 finish,entries,err:=parseRegistry(reg);if err!=nil{return nil,err}
 already,err:=checkEntries(entries);if err!=nil{return nil,err}
 if already{return nil,errors.New("IA_PLUGIN_YA_REGISTRADO")}
 obj:=map[string]any{"name":pluginName,"status":true,
  "description":"IA Traductora: japonés/inglés a español (local)",
  "parameters":params}
 raw,_:=json.Marshal(obj)
 // Insert exactly before closing bracket. The original bytes are kept intact.
 prefix:=reg[:finish];suffix:=reg[finish:]
 sep:="";if len(entries)>0{sep=","}
 return append(append(append([]byte{},prefix...),[]byte(sep+"\n"+string(raw)+"\n")...),suffix...),nil
}
func writeAtomic(filename string,b []byte)error{
 parent:=filepath.Dir(filename)
 f,err:=os.CreateTemp(parent,".servidor-v2-")
 if err!=nil{return err}
 tmp:=f.Name();defer os.Remove(tmp)
 if _,err=f.Write(b);err!=nil{f.Close();return err}
 if err=f.Sync();err!=nil{f.Close();return err}
 if err=f.Close();err!=nil{return err}
 return os.Rename(tmp,filename)
}
func createNew(filename string,b []byte)error{
 f,err:=os.OpenFile(filename,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if err!=nil{return err}
 if _,err=f.Write(b);err!=nil{f.Close();return err}
 if err=f.Sync();err!=nil{f.Close();return err};return f.Close()
}
// Explicitly separate staging, Windows publication and recovery from the
// MV-specific installer. Existing game assets are never overwritten here.
func prepareSidecar(game string,pkg *packageReader)(string,error){
 return iaPrepareAndPublishSidecar(game,pkg)
}
func Install(gameEXE string,pkg *packageReader)error{
 if fingerprint,matched,vxErr:=detectVXAce(gameEXE);matched{
  if vxErr!=nil{return vxErr}
  return installVXAce(fingerprint,pkg)
 }
 root,content,err:=detectGame(gameEXE)
 if err!=nil{
  if err.Error()==rpgxpLooseRouteCode{return xpInstallLab(gameEXE,pkg)}
  if packed,ok:=halvaRootFromDetection(gameEXE,err);ok{
   if _,_,e:=halvaInspect(packed);e==nil{return installHalva(packed,pkg)}
  }
  return err
 }
 registry:=filepath.Join(content,"js","plugins.js")
 jsfile:=filepath.Join(content,"js","plugins",pluginName+".js")
 old,err:=os.ReadFile(registry);if err!=nil||len(old)>4*1024*1024{
  return errors.New("IA_REGISTRO_NO_SE_PUEDE_LEER")
 }
 updated,err:=appendRegistry(old)
 var previous *migrationPlan
 if err!=nil {
  switch err.Error() {
  case "IA_PLUGIN_YA_REGISTRADO":
   return iaUpgradeOwnPlugin(root,content,old,pkg)
  case "IA_MIGRACION_PREVIA_REQUERIDA":
   if engineAt(content)=="MZ"{return errors.New("IA_MZ_MIGRACION_MANUAL_REQUERIDA")}
   previous,err=verifiedOldMigration(root,content,old)
   if err!=nil{return err}
   updated,err=appendRegistry(previous.OriginalRegistry)
   if err!=nil{return err}
  default:
   return err
  }
 }
 // A verified game recovered to its exact original registry must be
 // safely re-enabled/upgraded instead of falsely treating our JS as foreign.
 if ordinary(jsfile){return iaReinstallAfterRecovery(root,content,old,updated,pkg)}
 if _,e:=os.Lstat(jsfile);!os.IsNotExist(e){return errors.New("IA_COMPLEMENTO_AJENO_EXISTE")}
 script,err:=readZip(pkg.files["IATraductora.js"],1024*1024)
 if err!=nil||hash(script)!=pkg.manifest.Files["IATraductora.js"]{
  return errors.New("IA_PLUGIN_SHA_INCORRECTO")
 }
 if !bytes.Contains(script,[]byte("◆ IA Traductora · F10"))||
    bytes.Contains(script,[]byte("TENSHIXGAME RPG")){
  return errors.New("IA_PLUGIN_MARCA_ANTIGUA")
 }
 sidecar,err:=prepareSidecar(root,pkg)
 if err!=nil{return err}
 // All recovery data is written before changing the original registry.
 backup:=filepath.Join(sidecar,"install","original-plugins.js")
 if err=createNew(backup,old);err!=nil{return err}
 receipt:=installReceipt{Schema:"ia-traductora-install-v1",BeforeSHA:hash(old),
  AfterSHA:hash(updated),PluginSHA:hash(script),Status:"PREPARED"}
 recFile:=filepath.Join(sidecar,"install","receipt.json")
 recBytes,_:=json.MarshalIndent(receipt,"","  ")
 if err=createNew(recFile,recBytes);err!=nil{return err}
 if err=createNew(jsfile,script);err!=nil{return err}
 if err=writeAtomic(registry,updated);err!=nil{return err}
 receipt.Status="INSTALLED";recBytes,_=json.MarshalIndent(receipt,"","  ")
 if err=writeAtomic(recFile,recBytes);err!=nil{return err}
 // Postcondition: do not report success for different game resources.
 onDisk,_:=os.ReadFile(jsfile)
 list,_:=os.ReadFile(registry)
 if hash(onDisk)!=receipt.PluginSHA||hash(list)!=receipt.AfterSHA{
  return errors.New("IA_INSTALACION_NO_VERIFICADA")
 }
 if previous!=nil {
  if err=archiveOldMigration(previous,sidecar,registry,jsfile);err!=nil {
   // No deletion or forced overwrite. A valid new plugin is installed,
   // but do not claim completion while the old runtime remains visible.
   return fmt.Errorf("IA_MIGRACION_NO_SE_PUDO_ARCHIVAR: %w",err)
  }
 }
 return verifiedNewInstallation(root,content,list)
}
// The receipt may be valid for an older version. Verify the bytes against
// the selected package before announcing successful installation.
func installedPackageIdentity(gameEXE string,pkg *packageReader)(string,error){
 if fingerprint,matched,vxErr:=detectVXAce(gameEXE);matched{
  if vxErr!=nil{return "",vxErr}
  return installedVXAceIdentity(fingerprint,pkg)
 }
 root,content,err:=detectGame(gameEXE)
 if err!=nil{
  if err.Error()==rpgxpLooseRouteCode{return xpInstalledIdentity(gameEXE,pkg)}
  if packed,ok:=halvaRootFromDetection(gameEXE,err);ok{return halvaIdentity(packed,pkg)}
  return "",err
 }
 script:=filepath.Join(content,"js","plugins",pluginName+".js")
 worker:=filepath.Join(root,brandFolder,".local","Rpg","engine","IATraductora.exe")
 if !ordinary(script)||!ordinary(worker){return "",errors.New("IA_INSTALACION_VERSION_NO_VERIFICADA")}
 source,err:=os.ReadFile(script)
 if err!=nil||hash(source)!=pkg.manifest.Files["IATraductora.js"]{
  return "",errors.New("IA_INSTALACION_VERSION_NO_VERIFICADA")
 }
 digest,err:=digestFile(worker)
 if err!=nil||digest!=pkg.manifest.Files["IATraductora.exe"]{
  return "",errors.New("IA_INSTALACION_MOTOR_VERSION_NO_VERIFICADA")
 }
 build:="SIN-MARCA"
 const marker="var BUILD_ID=\""
 if i:=bytes.Index(source,[]byte(marker));i>=0{
  rest:=source[i+len(marker):]
  if j:=bytes.IndexByte(rest,'"');j>0&&j<=32{
   v:=string(rest[:j]);safe:=true
   for _,r:=range v{if !(r>='A'&&r<='Z'||r>='0'&&r<='9'||r=='-'){safe=false;break}}
   if safe{build=v}
  }
 }
 return build+" SHA256="+hash(source),nil
}
func main(){
 exe:=flag.String("game","","Game.exe de una copia cerrada de RPG Maker MV, MZ, VX Ace o XP experimental")
 payload:=flag.String("package","","Ejecutable Servidor.exe con paquete firmado; por defecto el propio ejecutable")
 recoverGame:=flag.Bool("recover",false,"Recuperar el inicio RPG original (no necesita modelos)")
 inspect:=flag.Bool("inspect",false,"Diagnóstico RPG de solo lectura, sin modelos ni ejecución del juego")
 copyVXAce:=flag.Bool("copy-vxace",false,"Crear una copia independiente VX Ace empaquetada, sin reemplazar el original")
 copyParent:=flag.String("copy-parent","","Carpeta existente donde crear una nueva copia VX Ace (opcional)")
 webFolder:=flag.String("web-folder","","Carpeta web extraída con index.html y assets (experimental, no EXE)")
 webPort:=flag.Int("web-port",8765,"Puerto local fijo de la carpeta web")
 webNoBrowser:=flag.Bool("web-no-browser",false,"No abrir navegador automáticamente (pruebas)")
 webEXE:=flag.String("web-exe","","EXE Go con recursos web embed.FS (lectura estática, sin ejecutarlo)")
 webCopy:=flag.Bool("web-copy",false,"Preparar copia web independiente con lanzador de escritorio")
 webCopyParent:=flag.String("web-copy-parent","","Carpeta existente para la copia web")
 xpLabInstall:=flag.Bool("xp-lab-install",false,"Experimental XP installation on a CLOSED loose copy")
 xpLabRecover:=flag.Bool("xp-lab-recover",false,"Restore an XP laboratory installation")
 xpParent:=flag.Int("xp-launch-parent",0,"Internal installed XP launcher; parent PID")
 xpProbe:=flag.Bool("xp-native-probe",false,"Validate genuine RGSS1 using an isolated synthetic game")
 jsonCopy:=flag.Bool("mv-json-copy",false,"Crear copia independiente de prueba con el mapa inicial MV/NWBin traducido")
 jsonDirect:=flag.Bool("mv-json-install",false,"Instalación JSON explícita en la carpeta seleccionada, con respaldos y recuperación")
 renpyInstallFlag:=flag.Bool("renpy-install",false,"Instalar traductor Ren'Py en una copia cerrada")
 renpyRecoverFlag:=flag.Bool("renpy-recover",false,"Desactivar exclusivamente el traductor Ren'Py")
 renpyInspectFlag:=flag.Bool("renpy-inspect",false,"Inventario Ren'Py de solo lectura")
 renpyPlayFlag:=flag.Bool("renpy-play",false,"Iniciar el juego Ren'Py instalado mediante su ejecutable original")
 godotLegacyInstallFlag:=flag.Bool("godot-legacy-install",false,"QA explicito Godot 1.x/2.x exportado: solo Label autorizados")
 godotLegacyPlayFlag:=flag.Bool("godot-legacy-play",false,"QA explicito: iniciar EXE antiguo original mediante motor verificado")
 godotInstallFlag:=flag.Bool("godot-install",false,"Instalar complemento propio Godot 3.x/4.x en copia cerrada admitida")
 godotRecoverFlag:=flag.Bool("godot-recover",false,"Desactivar complemento Godot propio")
 godotInspectFlag:=flag.Bool("godot-inspect",false,"Diagnóstico Godot de solo lectura")
 godotStatusFlag:=flag.Bool("godot-status",false,"Estado Godot")
 godotPrepareFlag:=flag.Bool("godot-prepare",false,"Preparar memoria de recursos de texto Godot sin abrir el juego")
 raAudit:=flag.Bool("unity-ra-package-audit",false,"Validar el contenido completo del paquete de Servidor")
 raRequire:=flag.Bool("unity-ra-require-certified",false,"Exigir perfiles Mono e IL2CPP certificados en la auditoría")
 raInspect:=flag.Bool("unity-ra-inspect",false,"Diagnóstico Unity RA de solo lectura")
 raStatus:=flag.Bool("unity-ra-status",false,"Estado de una instalación Unity RA")
 raInstall:=flag.Bool("unity-ra-install",false,"Instalar Unity RA certificado en una copia cerrada")
 raRestore:=flag.Bool("unity-ra-restore",false,"Restaurar exclusivamente archivos propios Unity RA")
 flag.Parse()
 if *raAudit||*raRequire||*raInspect||*raStatus||*raInstall||*raRestore{
  action:="";count:=0
  for _,x:=range []struct{enabled bool;name string}{{*raAudit,"unity-ra-package-audit"},{*raInspect,"unity-ra-inspect"},{*raStatus,"unity-ra-status"},{*raInstall,"unity-ra-install"},{*raRestore,"unity-ra-restore"}}{if x.enabled{count++;action=x.name}}
  valid:=count==1&&flag.NArg()==0&&(!*raRequire||*raAudit)
  if *raAudit{valid=valid&&*exe==""}else{valid=valid&&*exe!=""}
  flag.Visit(func(f *flag.Flag){if f.Name!=action&&!(f.Name=="game"&&!*raAudit)&&!(f.Name=="package"&&!*raInspect)&&!(f.Name=="unity-ra-require-certified"&&*raAudit){valid=false}})
  if !valid{fmt.Fprintln(os.Stderr,"IA_UNITY_RA_ARGUMENTOS_INVALIDOS");os.Exit(1)}
  result,e:=raCommand(action,*exe,*payload,*raRequire)
  if e!=nil{fmt.Fprintln(os.Stderr,"IA_UNITY_RA_"+unityra.SafeDeploymentError(e));os.Exit(1)}
  fmt.Println(result);return
 }
 if *godotPrepareFlag{
  valid:=*exe!=""&&flag.NArg()==0
  flag.Visit(func(f *flag.Flag){if f.Name!="game"&&f.Name!="package"&&f.Name!="godot-prepare"{valid=false}})
  if !valid{fmt.Fprintln(os.Stderr,"IA_GODOT_ARGUMENTOS_INVALIDOS");os.Exit(1)}
  source:=*payload;var e error
  if source==""{source,e=os.Executable()}
  var result string
  if e==nil{var p *packageReader;p,e=readPackage(source);if e==nil{defer p.Close();result,e=godotPrepare(*exe,p,func(s string){fmt.Println(s)})}}
  if e!=nil{fmt.Fprintln(os.Stderr,godotIOPhase("PREPARACION",e));os.Exit(1)}
  fmt.Println(result);return
 }
 if *godotLegacyInstallFlag||*godotLegacyPlayFlag{
  valid:=*godotLegacyInstallFlag!=*godotLegacyPlayFlag&&*exe!=""&&flag.NArg()==0
  flag.Visit(func(f *flag.Flag){if f.Name!="game"&&f.Name!="package"&&f.Name!="godot-legacy-install"&&f.Name!="godot-legacy-play"{valid=false}})
  if !valid{fmt.Fprintln(os.Stderr,"IA_GODOT_ARGUMENTOS_INVALIDOS");os.Exit(1)}
  source:=*payload;var e error
  if source==""{source,e=os.Executable()}
  if e==nil{
   var p *packageReader
   p,e=readPackage(source)
   if e==nil{
    defer p.Close()
    if *godotLegacyInstallFlag{e=godotInstallLegacy(*exe,p)}else{e=godotPlayLegacy(*exe,p)}
   }
  }
  if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}
  fmt.Println("IA_GODOT_LEGACY_OPERACION_COMPLETADA");return
 }
 if *godotInstallFlag||*godotRecoverFlag||*godotInspectFlag||*godotStatusFlag{
  count:=0;for _,v:=range []bool{*godotInstallFlag,*godotRecoverFlag,*godotInspectFlag,*godotStatusFlag}{if v{count++}}
  valid:=count==1&&*exe!=""&&flag.NArg()==0
  flag.Visit(func(f *flag.Flag){if f.Name!="game"&&f.Name!="godot-install"&&f.Name!="godot-recover"&&f.Name!="godot-inspect"&&f.Name!="godot-status"&&!(f.Name=="package"&&*godotInstallFlag){valid=false}})
  if !valid{fmt.Fprintln(os.Stderr,"IA_GODOT_ARGUMENTOS_INVALIDOS");os.Exit(1)}
  var e error
  if *godotInspectFlag{var d godotDetection;d,e=detectGodot(*exe);if e==nil{fmt.Println(d.summary())}}
  if *godotStatusFlag{var s string;s,e=godotStatus(*exe);if e==nil{fmt.Println(s)}}
  if *godotRecoverFlag{e=godotRecover(*exe);if e==nil{fmt.Println("IA_GODOT_RESTAURADO")}}
  if *godotInstallFlag{
   source:=*payload;if source==""{source,e=os.Executable()}
   if e==nil{var p *packageReader;p,e=readPackage(source);if e==nil{defer p.Close();e=godotInstall(*exe,p)}}
   if e==nil{fmt.Println("IA_GODOT_INSTALADO_PILOTO")}
  }
  if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)};return
 }
 if *renpyInstallFlag||*renpyRecoverFlag||*renpyInspectFlag||*renpyPlayFlag{
  count:=0;for _,v:=range []bool{*renpyInstallFlag,*renpyRecoverFlag,*renpyInspectFlag,*renpyPlayFlag}{if v{count++}}
  valid:=count==1&&*exe!=""&&flag.NArg()==0
  flag.Visit(func(f *flag.Flag){if f.Name!="game"&&f.Name!="renpy-install"&&f.Name!="renpy-recover"&&f.Name!="renpy-inspect"&&f.Name!="renpy-play"&&!(f.Name=="package"&&*renpyInstallFlag){valid=false}})
  if !valid{fmt.Fprintln(os.Stderr,"IA_RENPY_ARGUMENTOS_INVALIDOS");os.Exit(1)}
  var e error
  if *renpyInspectFlag{var d renpyDetection;d,e=detectRenpy(*exe);if e==nil{fmt.Println(d.summary())}}
  if *renpyRecoverFlag{e=renpyRecover(*exe);if e==nil{fmt.Println("IA_RENPY_RESTAURADO")}}
  if *renpyPlayFlag{e=renpyPlay(*exe);if e==nil{fmt.Println("IA_RENPY_INICIO_SOLICITADO")}}
  if *renpyInstallFlag{
   source:=*payload;if source==""{source,e=os.Executable()}
   if e==nil{var p *packageReader;p,e=readPackage(source);if e==nil{defer p.Close();e=renpyInstall(*exe,p)}}
   if e==nil{fmt.Println("IA_RENPY_INSTALADO")}
  }
  if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)};return
 }
 if *jsonDirect{
  valid:=*exe!=""&&flag.NArg()==0
  flag.Visit(func(f *flag.Flag){if f.Name!="mv-json-install"&&f.Name!="game"&&f.Name!="package"{valid=false}})
  if !valid{fmt.Fprintln(os.Stderr,"IA_MV_JSON_SOLICITUD_INVALIDA");os.Exit(1)}
  source:=*payload;if source==""{var e error;source,e=os.Executable();if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}}
  p,e:=readPackage(source);if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)};defer p.Close()
  report,e:=mvJSONInstallDirect(*exe,p)
  if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}
  fmt.Printf("IA_MV_JSON_DIRECTO_LISTO|%d\n",report.Lines)
  return
 }
 if *jsonCopy{
  valid:=*exe!=""&&flag.NArg()==0
  flag.Visit(func(f *flag.Flag){if f.Name!="mv-json-copy"&&f.Name!="game"&&f.Name!="package"{valid=false}})
  if !valid{fmt.Fprintln(os.Stderr,"IA_MV_JSON_SOLICITUD_INVALIDA");os.Exit(1)}
  source:=*payload;if source==""{var e error;source,e=os.Executable();if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}}
  p,e:=readPackage(source);if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)};defer p.Close()
  final,report,e:=mvJSONCopyPilot(*exe,p)
  if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}
  fmt.Printf("IA_MV_JSON_COPIA_LISTA|%s\nIA_MV_JSON_LINEAS=%d\n",final,report.Lines)
  return
 }
 if *xpProbe {
  if err:=xpNativeCommand(*exe,*payload);err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(1)}
  return
 }
 if *xpLabInstall||*xpLabRecover||*xpParent!=0 {
  if err:=xpLabCommand(*xpLabInstall,*xpLabRecover,*xpParent,*exe,*payload);err!=nil{
   fmt.Fprintln(os.Stderr,err);os.Exit(1)
  }
  return
 }
 webInput:=*webFolder!=""||*webEXE!=""
 if (*webFolder!=""&&*webEXE!="")||(*webEXE!=""&&!*webCopy)||
    (*webCopy&&(!webInput||*webNoBrowser||*webPort!=8765))||(!*webCopy&&*webCopyParent!=""){
  fmt.Fprintln(os.Stderr,"IA_WEB_ARGUMENTOS_INVALIDOS");os.Exit(1)
 }
 if (webInput&&(*exe!=""||*inspect||*recoverGame||*copyVXAce||*copyParent!=""))||
    (!webInput&&(*webPort!=8765||*webNoBrowser))||
    (webInput&&(*webPort<1024||*webPort>65535)){
  fmt.Fprintln(os.Stderr,"IA_WEB_ARGUMENTOS_INVALIDOS");os.Exit(1)
 }
 if (*copyVXAce&&(*inspect||*recoverGame||*exe==""))||(!*copyVXAce&&*copyParent!=""){
  fmt.Fprintln(os.Stderr,"IA_VXACE_COPIA_ARGUMENTOS_INVALIDOS");os.Exit(1)
 }
 if *inspect {
  if *exe==""||*recoverGame{fmt.Fprintln(os.Stderr,"IA_INSPECCION_GAME_EXE_REQUERIDO");os.Exit(1)}
  kind,e:=detectInstallTarget(*exe)
  if e!=nil{fmt.Println(e.Error());os.Exit(2)}
  fmt.Println("IA_RPG_RECURSOS_ACCESIBLES motor="+kind+" version="+packageBuildID)
  return
 }
 if *recoverGame{
  if *exe==""{fmt.Fprintln(os.Stderr,"IA_RECUPERACION_GAME_EXE_REQUERIDO");os.Exit(1)}
  if err:=RecoverGame(*exe);err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(1)}
  fmt.Println("IA_RECUPERACION_REGISTRO_ORIGINAL_VERIFICADA")
  return
 }
 if *exe==""&&!webInput{runUI();return}
 source:=*payload;if source==""{var err error;source,err=os.Executable();if err!=nil{fmt.Fprintln(os.Stderr,"IA_EXE_NO_DISPONIBLE");os.Exit(1)}}
 p,err:=readPackage(source)
 if err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(1)}
 defer p.Close()
 if webInput{
  if *webCopy{
   var path string
   var e error
   if *webEXE!=""{path,e=webCloneFromEXE(*webEXE,*webCopyParent,p)}else{path,e=webCloneInstall(*webFolder,*webCopyParent,p)}
   if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}
   fmt.Println("IA_WEB_COPIA_LISTA|"+path)
  }else if e:=webLaunch(*webFolder,*webPort,*webNoBrowser,p);e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}
  return
 }
 if *copyVXAce{
  final,identity,e:=vxaceCloneInstall(*exe,*copyParent,p)
  if e!=nil{fmt.Fprintln(os.Stderr,e);os.Exit(1)}
  fmt.Println("IA_VXACE_COPIA_LISTA|"+final)
  fmt.Println("[IA_VERSION_INSTALADA] "+identity)
  return
 }
 if err=Install(*exe,p);err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(1)}
 identity,err:=installedPackageIdentity(*exe,p)
 if err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(1)}
 fmt.Println("[IA_VERSION_INSTALADA] "+identity)
 fmt.Println("IA Traductora: instalación RPG verificada. Reinicia el juego.")
}
