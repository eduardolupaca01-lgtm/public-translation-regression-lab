package main

import (
 "bytes"
 "path"
 "path/filepath"
 "regexp"
 "strconv"
 "strings"
 "unicode/utf8"
)

const godotSpineDLL="libspine_godot.windows.template_release.x86_64.dll"
const godotMediaVideoDLL="libmediavideo.windows.template_release.x86_64.dll"
var godotNativeSymbolPattern=regexp.MustCompile("^[A-Za-z_][A-Za-z0-9_]{0,127}$")
func godotNativeSymbolValid(s string)bool{return godotNativeSymbolPattern.MatchString(s)}
func godotNativeSymbolAllowed(dll,s string)bool{
 if !godotNativeSymbolValid(s){return false}
 switch dll{
 case godotGoZenDLL:return s=="gozen_library_init"
 case godotSpineDLL:return s=="spine_godot_library_init"
 case godotMediaVideoDLL:return strings.HasPrefix(s,"mediavideo_")||strings.HasPrefix(s,"media_video_")
 }
 return false
}

// Parse version tuples rather than comparing version strings lexically.
func godotNativeVersion(s string)(int,bool){
 parts:=strings.Split(s,".")
 if len(parts)<2||len(parts)>3||parts[0]!="4"{return 0,false}
 n:=0
 for _,p:=range parts[1:]{
  if len(p)==0||len(p)>2{return 0,false}
  for _,c:=range p{if c<'0'||c>'9'{return 0,false}}
  i,e:=strconv.Atoi(p);if e!=nil{return 0,false};n=n*100+i
 }
 if len(parts)==2{n*=100}
 return n,true
}

// Inspect descriptor path strings only. Do not follow them on disk.
// The exported Windows library is verified by its exact known basename
// at the already selected game's root, never by an arbitrary config path.
func godotExtensionPath(s string)(string,bool){
 if s==""||len(s)>2048||strings.Contains(s,"\\"){return "",false}
 t:=strings.TrimPrefix(s,"res://")
 if strings.ContainsRune(t,':'){return "",false}
 name,e:=godotVirtualPath([]byte(s))
 if e!=nil||strings.HasPrefix(name,"local://")||godotVirtualAliasProtected(name)&&!strings.HasSuffix(name,".dll"){return "",false}
 return name,true
}

func godotNativeDescriptor(name string,raw []byte,version string)(string,string,bool){
 if name==godotGoZenPath{
  v,ok:=godotNativeVersion(version)
  return godotGoZenDLL,"gozen_library_init",ok&&v>=300&&godotGoZenDescriptor(raw)
 }
 if len(raw)==0||len(raw)>32768||!utf8.Valid(raw)||bytes.IndexByte(raw,0)>=0{return "","",false}
 engine,ok:=godotNativeVersion(version);if !ok||engine<100{return "","",false}
 if strings.ContainsRune(name,':')||!strings.HasSuffix(name,".gdextension"){return "","",false}
 section:="";seen:=map[string]bool{};libraries:=map[string]string{};symbol:="";dll:=""
 minVersion,maxVersion:=100,9999
 for _,line:=range strings.Split(strings.TrimPrefix(string(raw),"\ufeff"),"\n"){
  line=strings.TrimSpace(line)
  if line==""||strings.HasPrefix(line,";")||strings.HasPrefix(line,"#"){continue}
  if strings.HasPrefix(line,"[")&&strings.HasSuffix(line,"]"){
   switch line{case "[configuration]","[libraries]","[icons]":section=line;default:return "","",false}
   continue
  }
  key,value,ok:=strings.Cut(line,"=");if !ok||section==""{return "","",false}
  key=strings.TrimSpace(key);value=strings.TrimSpace(value)
  if key==""||seen[section+":"+key]{return "","",false};seen[section+":"+key]=true
  if section=="[configuration]"{
   if key=="reloadable"{
    if value!="true"&&value!="false"{return "","",false};continue
   }
   v,e:=strconv.Unquote(value);if e!=nil{return "","",false}
   switch key{
   case "entry_symbol":symbol=v
   case "compatibility_minimum":minVersion,ok=godotNativeVersion(v);if !ok{return "","",false}
   case "compatibility_maximum":maxVersion,ok=godotNativeVersion(v);if !ok{return "","",false};if strings.Count(v,".")==1{maxVersion+=99}
   default:return "","",false
   }
   continue
  }
  v,e:=strconv.Unquote(value);if e!=nil{return "","",false}
  resource,ok:=godotExtensionPath(v);if !ok{return "","",false}
  if section=="[icons]"{continue}
  flags:=strings.Split(key,".")
  if len(flags)<2||len(flags)>6{return "","",false}
  switch flags[0]{case "windows","linux","linuxbsd","macos","ios","android","web","bsd":default:return "","",false}
  for _,tag:=range flags[1:]{if !godotNativeSymbolValid(tag){return "","",false}}
  // Do not accept an ambiguous alternate Windows release selector that
  // might match the x64 runtime before the verified exact selector.
  if flags[0]=="windows"{
   if key=="windows.release.x86_64"{dll=path.Base(resource)}else{
    debugOnly,otherArch:=false,false
    for _,tag:=range flags[1:]{if tag=="editor"||tag=="debug"{debugOnly=true};if tag=="x86_32"||tag=="arm64"||tag=="arm32"{otherArch=true}}
    if !debugOnly&&!otherArch{return "","",false}
   }
  }
  libraries[key]=path.Base(resource)
 }
 if engine<minVersion||engine>maxVersion||!godotNativeSymbolAllowed(dll,symbol){return "","",false}
 stem:=""
 switch dll{case godotSpineDLL:stem="libspine_godot.";case godotMediaVideoDLL:stem="libmediavideo.";default:return "","",false}
 for _,leaf:=range libraries{if !strings.HasPrefix(leaf,stem){return "","",false}}
 return dll,symbol,true
}

// The extension list must match the complete set of declared descriptors.
// No unknown or undeclared extensions are admitted; the translator neither
// loads these DLLs nor modifies the game's existing runtime.
func godotValidateNativeExtensions(root,version string,descriptors map[string][]byte,list []byte)(map[string]string,error){
 found:=map[string]string{}
 if len(descriptors)>8||len(list)>32768||!utf8.Valid(list)||bytes.IndexByte(list,0)>=0{return nil,godotErr("PCK_EXTENSION_METADATA_INVALIDA")}
 seen:=map[string]bool{}
 for _,line:=range strings.Split(strings.TrimPrefix(string(list),"\ufeff"),"\n"){
  line=strings.TrimSpace(line);if line==""{continue}
  if !strings.HasPrefix(line,"res://"){return nil,godotErr("PCK_EXTENSION_LISTA_NO_VERIFICADA")}
  name:=strings.TrimPrefix(line,"res://")
  if seen[name]||descriptors[name]==nil{return nil,godotErr("PCK_EXTENSION_LISTA_NO_VERIFICADA")}
  seen[name]=true
 }
 if len(seen)!=len(descriptors){return nil,godotErr("PCK_EXTENSION_LISTA_NO_VERIFICADA")}
 for name,raw:=range descriptors{
  dll,entry,ok:=godotNativeDescriptor(name,raw,version)
  if !ok{return nil,godotErr("PCK_EXTENSION_DESCRIPTOR_NO_ADMITIDO")}
  if found[dll]!=""{return nil,godotErr("PCK_EXTENSION_BIBLIOTECA_AMBIGUA")}
  if !godotNativeLibrary(filepath.Join(root,dll),entry){return nil,godotErr("PCK_EXTENSION_DLL_NO_VERIFICADA")}
  found[dll]=entry
 }
 return found,nil
}
