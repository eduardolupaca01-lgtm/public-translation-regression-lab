package main

import (
 "bytes"
 "debug/pe"
 "encoding/binary"
 "os"
 "strconv"
 "strings"
)
const godotGoZenPath="addons/gde_gozen/gozen.gdextension"
const godotGoZenDLL="libgozen.windows.template_release.x86_64.dll"

// Descriptor validation is not an assertion that arbitrary native code is
// safe. The translator never executes or modifies this DLL. Unknown
// extensions and unsupported runtime settings keep their original block.
func godotGoZenDescriptor(raw []byte)bool{
 if len(raw)==0||len(raw)>32768||bytes.IndexByte(raw,0)>=0{return false}
 section:="";seen:=map[string]bool{};release:=false
 for _,line:=range strings.Split(string(raw),"\n"){
  line=strings.TrimSpace(line)
  if line==""||strings.HasPrefix(line,";")||strings.HasPrefix(line,"#"){continue}
  if line=="[configuration]"||line=="[libraries]"{
   section=line
   continue
  }
  key,value,ok:=strings.Cut(line,"=");if !ok||section==""{return false}
  key=strings.TrimSpace(key);v,e:=strconv.Unquote(strings.TrimSpace(value));if e!=nil{return false}
  id:=section+key;if seen[id]{return false};seen[id]=true
  if section=="[configuration]"{
   if !(key=="entry_symbol"&&v=="gozen_library_init")&&!(key=="compatibility_minimum"&&v=="4.3"){return false}
   continue
  }
  parts:=strings.Split(key,".");if len(parts)!=3{return false}
  platform,mode,arch:=parts[0],parts[1],parts[2]
  if mode!="debug"&&mode!="release"{return false}
  ext:=""
  switch platform{
  case "windows":ext="dll";if arch!="x86_64"&&arch!="arm64"{return false}
  case "linux":ext="so";if arch!="x86_64"&&arch!="arm64"{return false}
  case "macos":ext="dylib";if arch!="x86_64"&&arch!="arm64"{return false}
  case "android":ext="so";if arch!="arm32"&&arch!="arm64"{return false}
  case "web":ext="wasm";if arch!="wasm32"{return false}
  default:return false
  }
  want:="res://addons/gde_gozen/bin/libgozen."+platform+".template_"+mode+"."+arch+"."+ext
  if v!=want{return false}
  if key=="windows.release.x86_64"{release=true}
 }
 return seen["[configuration]entry_symbol"]&&seen["[configuration]compatibility_minimum"]&&release
}
func godotGoZenLibrary(filename string)bool{return godotNativeLibrary(filename,"gozen_library_init")}

func godotNativeLibrary(filename,entrySymbol string)bool{
 if !godotNativeSymbolValid(entrySymbol){return false}
 if !godotFile(filename){return false}
 st,e:=os.Stat(filename);if e!=nil||st.Size()<512||st.Size()>128<<20{return false}
 f,e:=pe.Open(filename);if e!=nil{return false};defer f.Close()
 opt,ok:=f.OptionalHeader.(*pe.OptionalHeader64)
 if !ok||f.Machine!=pe.IMAGE_FILE_MACHINE_AMD64||f.Characteristics&0x2000==0||opt.NumberOfRvaAndSizes<1{return false}
 // Read the export directory structurally; never load the library.
 read:=func(rva uint32,n int)[]byte{
  for _,section:=range f.Sections{
   if rva<section.VirtualAddress{continue}
   off:=uint64(rva-section.VirtualAddress)
   if off>=uint64(section.Size)||n<0||uint64(n)>uint64(section.Size)-off{continue}
   data:=make([]byte,n);if _,e:=section.ReadAt(data,int64(off));e==nil{return data}
  }
  return nil
 }
 dir:=opt.DataDirectory[0];if dir.VirtualAddress==0||dir.Size<40{return false}
 data:=read(dir.VirtualAddress,40);if len(data)!=40{return false}
 u:=binary.LittleEndian
 n,table:=u.Uint32(data[24:]),u.Uint32(data[32:])
 if n==0||n>4096{return false}
 names:=read(table,int(n)*4);if len(names)!=int(n)*4{return false}
 for i:=uint32(0);i<n;i++{
  rva:=u.Uint32(names[i*4:])
  name:=read(rva,len(entrySymbol)+1)
  if bytes.Equal(name,[]byte(entrySymbol+"\x00")){return true}
 }
 return false
}
