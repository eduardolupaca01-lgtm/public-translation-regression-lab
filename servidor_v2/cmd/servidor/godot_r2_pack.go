package main

// Independent, read-only Godot 4.3 pack contract. Never extract game files,
// decode arbitrary Variants, decrypt resources or execute the selected EXE.
import (
 "bufio"
 "bytes"
 "crypto/md5"
 "debug/pe"
 "encoding/binary"
 "io"
 "os"
 "path"
 "path/filepath"
 "sort"
 "strconv"
 "strings"
 "unicode/utf8"
)

const godotMaxDirectory=32*1024*1024
const godotMaxProject=8*1024*1024

type godotTarget struct{
 Kind string `json:"kind"`
 Launcher string `json:"launcher"`
 Pack string `json:"pack"`
 LauncherSHA string `json:"launcher_sha256"`
 PackSHA string `json:"pack_sha256"`
 Extras map[string]string `json:"extras_sha256,omitempty"`
 Native map[string]string `json:"native_sha256,omitempty"`
}

func godotModernPack(d godotDetection)bool{
 if !godotModern(d.Version){return false}
 switch d.PackFormat{
 case 2:return true
 case 3:return godotFamily(d.Version)=="4.5"||godotFamily(d.Version)=="4.6"||godotFamily(d.Version)=="4.7"
 case 4:return godotFamily(d.Version)=="4.7"
 }
 return false
}
func godotClassicPack(d godotDetection)bool{return d.PackFormat==1&&godotClassic3(d.Version)&&d.Version!="3.x"}
func godotAncientPack(d godotDetection)bool{return d.PackFormat==0&&godotAncient(d.Version)}
func godotAdmittedPack(d godotDetection)bool{return godotModernPack(d)||godotClassicPack(d)||godotAncientPack(d)}
func godotExportCandidate(d godotDetection,exe *os.File)godotDetection{
 d.Block="FORMATO_EXPORTADO_NO_VERIFICADO"
 if d.Encrypted{d.Block="DIRECTORIO_CIFRADO";return d}
 if !godotSupported(d.Version)&&!godotAncientPack(d){d.Block="VERSION_GODOT_NO_CERTIFICADA";return d}
 if !godotAdmittedPack(d){d.Block="FORMATO_PCK_NO_CERTIFICADO";return d}
 if !godotAbsent(filepath.Join(d.Root,"project.godot"))||!godotAbsent(filepath.Join(d.Root,"engine.cfg")){d.Block="FUENTE_Y_EXPORTACION_AMBIGUAS";return d}
 image,e:=pe.NewFile(exe)
 verifiedPE:=false
 if e==nil{
  defer image.Close()
  _,is64:=image.OptionalHeader.(*pe.OptionalHeader64)
  _,is32:=image.OptionalHeader.(*pe.OptionalHeader32)
  verifiedPE=image.Characteristics&0x2000==0&&((image.Machine==pe.IMAGE_FILE_MACHINE_AMD64&&is64)||(godotAncientPack(d)&&image.Machine==pe.IMAGE_FILE_MACHINE_I386&&is32))
 }else if godotAncientPack(d)&&d.Kind=="external-pck"{
  verifiedPE=godotLegacyPE32Image(exe)
 }
 // A narrow exception only for the two exact original release templates
 // that ran successfully without the bridge in R11 and R11.1.
 // Unknown images still have to pass the unchanged structural checks.
 if !verifiedPE&&!godotLegacyPinnedPE32(d,exe)&&!godotLegacyPinnedEmbeddedPE32(d,exe){d.Block="EXE_PE_X64_NO_VERIFICADO";return d}
 d.NativeSymbols=map[string]string{}
 if e=godotPackInventoryNativeVisit(d.PackPath,d.PackOffset,true,nil,d.NativeSymbols);e!=nil{d.Block=e.Error();return d}
 for name:=range d.NativeSymbols{d.Native=append(d.Native,filepath.Join(d.Root,name))}
 sort.Strings(d.Native)
 // The game's own runtime decides if and when to load supplementary
 // packs. Never auto-load, merge, rewrite or change the priority of them.
 // Validate the complete visible root inventory and reject collisions
 // with the translator before permitting an installation.
 extras,e:=godotAdditionalPacks(d)
 if e!=nil{d.Block=e.Error();return d}
 d.Extras=extras;d.ExportReady=true;d.Block=""
 if godotAncientPack(d){d.Block="PILOTO_ANTIGUO_CLI_NO_CERTIFICADO"}
 return d
}
// Keep engine generation and supported pack format, accepting older minors.
// The actual game alone decides which additional packs it loads.
func godotAdditionalCompatible(main,extra godotDetection)bool{
 if !godotAdmittedPack(main)||!godotAdmittedPack(extra)||extra.Encrypted{return false}
 a,b:=strings.Split(godotFamily(main.Version),"."),strings.Split(godotFamily(extra.Version),".")
 if len(a)!=2||len(b)!=2||a[0]!=b[0]{return false}
 am,e:=strconv.Atoi(a[1]);if e!=nil{return false}
 bm,e:=strconv.Atoi(b[1]);if e!=nil||bm>am{return false}
 if godotModernPack(main){return godotModernPack(godotDetection{Version:main.Version,PackFormat:extra.PackFormat})}
 return main.PackFormat==extra.PackFormat
}
func godotAdditionalPacks(d godotDetection)([]string,error){
 entries,e:=os.ReadDir(d.Root);if e!=nil{return nil,godotErr("PCK_INVENTARIO_NO_VERIFICADO")}
 names:=[]string{}
 for _,entry:=range entries{
  if !strings.EqualFold(filepath.Ext(entry.Name()),".pck"){continue}
  p:=filepath.Join(d.Root,entry.Name())
  if filepath.Clean(p)==filepath.Clean(d.PackPath){continue}
  if len(names)>=32||!godotFile(p){return nil,godotErr("PCK_ADICIONAL_NO_VERIFICADO")}
  f,e:=os.Open(p);if e!=nil{return nil,godotErr("PCK_ADICIONAL_NO_VERIFICADO")}
  extra,e:=godotPCKHeader(f,0);f.Close()
  if e!=nil||!godotAdditionalCompatible(d,extra){return nil,godotErr("PCK_ADICIONAL_VERSION_O_CIFRADO")}
  if e=godotPackInventory(p,0,false);e!=nil{
   return nil,godotErr("PCK_ADICIONAL_"+strings.TrimPrefix(e.Error(),"IA_GODOT_"))
  }
  names=append(names,p)
 }
 sort.Strings(names)
 return names,nil
}
func godotPackContract(filename string,offset int64)error{return godotPackInventory(filename,offset,true)}
type godotPackTextVisitor func(*os.File,string,uint64,uint64,[16]byte)error
func godotPackInventory(filename string,offset int64,requireProject bool)error{
 return godotPackInventoryVisit(filename,offset,requireProject,nil)
}
func godotPackInventoryVisit(filename string,offset int64,requireProject bool,visit godotPackTextVisitor)error{
 return godotPackInventoryNativeVisit(filename,offset,requireProject,visit,nil)
}
func godotPackInventoryNativeVisit(filename string,offset int64,requireProject bool,visit godotPackTextVisitor,native map[string]string)error{
 if !godotFile(filename){return godotErr("PCK_NO_VERIFICADO")}
 f,e:=os.Open(filename);if e!=nil{return godotErr("PCK_NO_VERIFICADO")};defer f.Close()
 st,e:=f.Stat();if e!=nil||offset<0||offset>st.Size()-88{return godotErr("PCK_INVALIDO")}
 header,e:=godotPCKHeader(f,offset)
 if e!=nil{return e}
 if godotAncientPack(header){return godotLegacyPackInventoryVisit(f,offset,header,requireProject,visit)}
 if godotClassicPack(header){return godotClassicPackInventoryVisit(f,offset,header,requireProject,visit)}
 if offset>st.Size()-100{return godotErr("PCK_INVALIDO")}
 var h [104]byte
 if _,e=f.ReadAt(h[:100],offset);e!=nil{return godotErr("PCK_INVALIDO")}
 u:=binary.LittleEndian
 format,flags:=u.Uint32(h[4:]),u.Uint32(h[20:])
 if !godotModernPack(header)||header.Encrypted||flags &^ uint32(2)!=0||header.Files>250000{return godotErr("PCK_NO_ADMITIDO")}
 limit:=uint64(st.Size())
 if offset>0&&st.Size()>=12{
  var tail [12]byte
  if _,e=f.ReadAt(tail[:],st.Size()-12);e==nil&&string(tail[8:])=="GDPC"&&u.Uint64(tail[:])==uint64(st.Size()-12-offset){limit-=12}
 }
 start:=uint64(offset);base:=u.Uint64(h[24:32]);count:=header.Files
 if start>limit{return godotErr("PCK_BASE_INVALIDA")}
 if format>=3||flags&2!=0{if base>limit-start{return godotErr("PCK_BASE_INVALIDA")};base+=start}
 var dirStart,dirEnd,dataEnd uint64
 if format==2{
  dirStart=start+100;dirEnd=base;dataEnd=limit
  if base<dirStart||base>limit{return godotErr("PCK_BASE_INVALIDA")}
 }else{
  // V3/V4 move the file data before the directory and store both
  // offsets relative to the pack start (regardless of the legacy flag).
  dir:=u.Uint64(h[32:40])
  if dir>limit-start||dir<104||base<start+104||base>start+dir||start+dir>limit-4{return godotErr("PCK_DIRECTORIO_OFFSET_INVALIDO")}
  dirStart=start+dir+4;dirEnd=limit;dataEnd=start+dir
  var c [4]byte
  if _,e=f.ReadAt(c[:],int64(start+dir));e!=nil||u.Uint32(c[:])!=count{return godotErr("PCK_DIRECTORIO_INVALIDO")}
 }
 if dirEnd<dirStart||dirEnd-dirStart>godotMaxDirectory||dataEnd<base{return godotErr("PCK_BASE_INVALIDA")}
 rd:=bufio.NewReader(io.NewSectionReader(f,int64(dirStart),int64(dirEnd-dirStart)))
 seen:=make(map[string]bool)
 var projectOffset,projectSize uint64
 var projectMD5 [16]byte
 var extensionList []byte
 descriptors:=map[string][]byte{}
 for i:=uint32(0);i<count;i++{
  var length uint32
  if binary.Read(rd,u,&length)!=nil||length<4||length>8192||length%4!=0{return godotErr("PCK_DIRECTORIO_INVALIDO")}
  raw:=make([]byte,int(length))
  if _,e=io.ReadFull(rd,raw);e!=nil{return godotErr("PCK_DIRECTORIO_INVALIDO")}
  name,pathErr:=godotVirtualPath(raw);if pathErr!=nil{return godotPackPathDiagnostic(raw,i,pathErr)}
  lower:=strings.ToLower(name)
  // Virtual resource names in PCKs preserve case, even on Windows.
  // Reserved installation paths below remain case-insensitive.
  if seen[name]{return godotErr("PCK_RUTA_DUPLICADA_EXACTA")};seen[name]=true
  if lower=="override.cfg"||lower=="project.godot"||lower=="engine.cfg"||lower=="ia_godot_bridge"||strings.HasPrefix(lower,"ia_godot_bridge/")||lower==strings.ToLower(godotSide)||strings.HasPrefix(lower,strings.ToLower(godotSide)+"/"){return godotErr("PCK_COLISION_PROPIEDAD")}
  if godotManagedResource(lower){return godotErr("PCK_RUNTIME_NO_ADMITIDO")}
  isExtension:=strings.HasSuffix(lower,".gdextension")
  if isExtension&&(!requireProject||godotFamily(header.Version)=="4.0"||len(descriptors)>=8||strings.ContainsRune(name,':')){return godotErr("PCK_RUNTIME_NO_ADMITIDO")}
  var entry [36]byte
  if _,e=io.ReadFull(rd,entry[:]);e!=nil{return godotErr("PCK_DIRECTORIO_INVALIDO")}
  rel,size:=u.Uint64(entry[:8]),u.Uint64(entry[8:16])
  if u.Uint32(entry[32:])!=0||rel>dataEnd-base||size>dataEnd-base-rel{return godotErr("PCK_DATOS_CIFRADOS_O_INVALIDOS")}
  if isExtension||lower==".godot/extension_list.cfg"{
   if size>32768||(!isExtension&&name!=".godot/extension_list.cfg"){return godotErr("PCK_EXTENSION_METADATA_INVALIDA")}
   raw:=make([]byte,int(size));var checksum [16]byte;copy(checksum[:],entry[16:32])
   if _,e=f.ReadAt(raw,int64(base+rel));e!=nil||md5.Sum(raw)!=checksum{return godotErr("PCK_EXTENSION_METADATA_INVALIDA")}
   if isExtension{if size==0{return godotErr("PCK_EXTENSION_METADATA_INVALIDA")};descriptors[name]=raw}else{extensionList=raw}
  }
  if visit!=nil{
   var checksum [16]byte;copy(checksum[:],entry[16:32])
   if e=visit(f,name,base+rel,size,checksum);e!=nil{return e}
  }
  if lower=="project.binary"{
   if name!="project.binary"||size<8||size>godotMaxProject{return godotErr("PCK_PROYECTO_INVALIDO")}
   projectOffset,projectSize=base+rel,size;copy(projectMD5[:],entry[16:32])
  }
 }
 if len(descriptors)>0||len(bytes.TrimSpace(extensionList))>0{
  validated,err:=godotValidateNativeExtensions(filepath.Dir(filename),header.Version,descriptors,extensionList)
  if err!=nil{return err}
  if native!=nil{for name,symbol:=range validated{native[name]=symbol}}
 }
 if projectSize==0{
  if requireProject{return godotErr("PCK_PROYECTO_AUSENTE")}
  return nil
 }
 raw:=make([]byte,int(projectSize))
 if _,e=f.ReadAt(raw,int64(projectOffset));e!=nil||md5.Sum(raw)!=projectMD5{return godotErr("PCK_PROYECTO_INTEGRO_NO_VERIFICADO")}
 return godotProjectBinaryContract(raw)
}

// Managed payloads are distinct from passive editor metadata.
func godotManagedResource(lower string)bool{
 leaf:=path.Base(lower)
 return strings.HasSuffix(lower,".cs")||strings.HasSuffix(lower,".cs.remap")||
  strings.HasSuffix(lower,".csproj")||strings.HasPrefix(lower,".godot/mono/")||
  strings.HasPrefix(lower,".mono/")||leaf=="godotsharp.dll"||leaf=="godotsharpeditor.dll"
}
// Only read documented primitive Variant layouts, never instantiate objects.
func godotConfigString(value []byte)(string,bool){
 if len(value)<8||binary.LittleEndian.Uint32(value[:4])!=4{return "",false}
 n:=uint64(binary.LittleEndian.Uint32(value[4:8]))
 if n>4096||8+((n+3)&^uint64(3))!=uint64(len(value)){return "",false}
 raw:=value[8:8+int(n)]
 if !utf8.Valid(raw)||bytes.IndexByte(raw,0)>=0{return "",false}
 for _,c:=range raw{if c<32||c==127{return "",false}}
 return string(raw),true
}
func godotPassiveDotnet(key string,value []byte)bool{
 switch key{
 case "dotnet/project/assembly_name":
  name,ok:=godotConfigString(value)
  return ok&&!strings.ContainsAny(name,"/\\:")&&name!="."&&name!=".."
 case "dotnet/project/solution_directory":
  _,ok:=godotConfigString(value);return ok // never follow this path
 case "dotnet/project/assembly_reload_attempts":
  if len(value)==8&&binary.LittleEndian.Uint32(value[:4])==2{
   n:=int32(binary.LittleEndian.Uint32(value[4:]));return n>=1&&n<=3600
  }
  if len(value)==12&&binary.LittleEndian.Uint32(value[:4])==0x10002{
   n:=int64(binary.LittleEndian.Uint64(value[4:]));return n>=1&&n<=3600
  }
 }
 return false
}
func godotProjectBinaryContract(raw []byte)error{return godotBinaryConfigContract(raw,"application/run/main_scene")}
func godotBinaryConfigContract(raw []byte,mainKey string)error{
 // ECFG format: property name length, name, Variant byte length, bytes.
 // Treat each value as opaque. Do not execute or deserialize object Variants.
 if len(raw)<8||len(raw)>godotMaxProject||string(raw[:4])!="ECFG"{return godotErr("PCK_PROYECTO_INVALIDO")}
 count:=binary.LittleEndian.Uint32(raw[4:8])
 if count==0||count>100000{return godotErr("PCK_PROYECTO_INVALIDO")}
 rd:=bytes.NewReader(raw[8:]);mainScene:=false;keys:=map[string]bool{}
 for i:=uint32(0);i<count;i++{
  var n uint32
  if binary.Read(rd,binary.LittleEndian,&n)!=nil||n==0||n>4096||uint64(n)>uint64(rd.Len()){return godotErr("PCK_PROYECTO_INVALIDO")}
  keyBytes:=make([]byte,int(n));_,_=io.ReadFull(rd,keyBytes)
  if !utf8.Valid(keyBytes)||bytes.IndexByte(keyBytes,0)>=0{return godotErr("PCK_PROYECTO_INVALIDO")}
  key:=strings.ToLower(string(keyBytes))
  if keys[key]{return godotErr("PCK_PROYECTO_AMBIGUO")};keys[key]=true
  if key==mainKey{mainScene=true}
  if mainKey=="application/main_scene"&&key=="application/main_loop_type"{return godotErr("PCK_MAIN_LOOP_NO_ADMITIDO")}
  if strings.HasPrefix(key,"autoload/iagodotbridge")||strings.HasPrefix(key,"autoload_prepend/iagodotbridge")||strings.Contains(key,"ia_godot_bridge"){return godotErr("PCK_AUTOLOAD_COLISION")}
  if binary.Read(rd,binary.LittleEndian,&n)!=nil||n<4||uint64(n)>uint64(rd.Len()){return godotErr("PCK_PROYECTO_INVALIDO")}
  value:=make([]byte,int(n));_,_=io.ReadFull(rd,value)
  low:=bytes.ToLower(value)
  // Metadata by itself does not establish use of the .NET runtime.
  if strings.HasPrefix(key,"dotnet/")&&!godotPassiveDotnet(key,value){return godotErr("PCK_DOTNET_CONFIG_NO_ADMITIDA")}
  if key=="application/config/disable_project_settings_override"{
   if len(value)!=8||binary.LittleEndian.Uint32(value[:4])!=1||binary.LittleEndian.Uint32(value[4:])!=0{return godotErr("PCK_OVERRIDE_DESHABILITADO")}
  }
  if bytes.Contains(low,[]byte("ia_godot_bridge"))||bytes.Contains(low,[]byte("iagodotbridge")){return godotErr("PCK_COLISION_PROPIEDAD")}
  if (key=="application/config/features"||key=="_custom_features")&&(bytes.Contains(low,[]byte("c#"))||bytes.Contains(low,[]byte("dotnet"))||bytes.Contains(low,[]byte("mono"))){return godotErr("PCK_RUNTIME_NO_ADMITIDO")}
 }
 if rd.Len()!=0||!mainScene{return godotErr("PCK_PROYECTO_INVALIDO")}
 return nil
}
func godotTargetFor(d godotDetection)(*godotTarget,error){
 if d.Kind=="source"{return nil,nil}
 if !d.ExportReady||!godotFile(d.Launcher)||!godotFile(d.PackPath)||filepath.Dir(d.Launcher)!=d.Root||filepath.Dir(d.PackPath)!=d.Root{return nil,godotErr("JUEGO_NO_VERIFICADO")}
 exeSHA,e:=digestFile(d.Launcher);if e!=nil{return nil,godotErr("EXE_SHA")}
 packSHA:=exeSHA
 if d.Launcher!=d.PackPath{packSHA,e=digestFile(d.PackPath);if e!=nil{return nil,godotErr("PCK_SHA")}}
 target:=&godotTarget{Kind:d.Kind,Launcher:filepath.Base(d.Launcher),Pack:filepath.Base(d.PackPath),LauncherSHA:exeSHA,PackSHA:packSHA}
 if len(d.Extras)>0{
  target.Extras=map[string]string{}
  for _,p:=range d.Extras{
   if filepath.Dir(p)!=d.Root||!godotFile(p){return nil,godotErr("PCK_ADICIONAL_NO_VERIFICADO")}
   digest,e:=digestFile(p);if e!=nil{return nil,godotErr("PCK_ADICIONAL_SHA")}
   target.Extras[filepath.Base(p)]=digest
  }
 }
 if len(d.Native)>0{
  target.Native=map[string]string{}
  for _,p:=range d.Native{
   name:=filepath.Base(p)
   symbol:=d.NativeSymbols[name]
   if filepath.Dir(p)!=d.Root||!godotNativeSymbolAllowed(name,symbol)||!godotNativeLibrary(p,symbol){return nil,godotErr("EXTENSION_DLL_NO_VERIFICADA")}
   digest,e:=digestFile(p);if e!=nil{return nil,godotErr("EXTENSION_DLL_SHA")}
   target.Native[name]=digest
  }
 }
 return target,nil
}
func godotSameTarget(a,b *godotTarget)bool{
 if a==nil||b==nil{return a==nil&&b==nil}
 if a.Kind!=b.Kind||a.Launcher!=b.Launcher||a.Pack!=b.Pack||a.LauncherSHA!=b.LauncherSHA||a.PackSHA!=b.PackSHA||len(a.Extras)!=len(b.Extras)||len(a.Native)!=len(b.Native){return false}
 for name,digest:=range a.Extras{if b.Extras[name]!=digest{return false}}
 for name,digest:=range a.Native{if b.Native[name]!=digest{return false}}
 return true
}
func godotTargetNamesMatch(t *godotTarget,d godotDetection)bool{
 if d.Kind=="source"{return t==nil}
 if t==nil||!d.ExportReady||t.Kind!=d.Kind||t.Launcher!=filepath.Base(d.Launcher)||t.Pack!=filepath.Base(d.PackPath)||len(t.Extras)!=len(d.Extras)||len(t.Native)!=len(d.Native){return false}
 for _,p:=range d.Extras{if t.Extras[filepath.Base(p)]==""{return false}}
 for _,p:=range d.Native{if t.Native[filepath.Base(p)]==""{return false}}
 return true
}
