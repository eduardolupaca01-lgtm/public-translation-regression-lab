package unityra

import (
 "bytes"
 "debug/pe"
 "encoding/binary"
 "path/filepath"
 "strings"
)

// Read the CLI metadata root, not the native PE timestamp or a string search.
// Unity 2017 can contain either CLR 2.0/.NET 3.5 or CLR 4.x/.NET 4.6.
func clrMetadataVersion(path string) string {
 st,e:=safeStat(path);if e!=nil||!st.Mode().IsRegular()||st.Size()>64<<20{return ""}
 f,e:=pe.Open(path);if e!=nil{return ""};defer f.Close()
 var d pe.DataDirectory
 switch h:=f.OptionalHeader.(type){case *pe.OptionalHeader32:d=h.DataDirectory[14];case *pe.OptionalHeader64:d=h.DataDirectory[14];default:return ""}
 if d.VirtualAddress==0||d.Size<72{return ""}
 read:=func(rva,n uint32)[]byte{
  if n==0||n>256{return nil}
  for _,s:=range f.Sections{if rva<s.VirtualAddress{continue};rel:=uint64(rva-s.VirtualAddress);if rel+uint64(n)>uint64(s.Size){continue}
   got:=make([]byte,n);if _,e:=s.ReadAt(got,int64(rel));e==nil{return got}}
  return nil
 }
 cli:=read(d.VirtualAddress,72);if len(cli)!=72||binary.LittleEndian.Uint32(cli)<72{return ""}
 addr:=binary.LittleEndian.Uint32(cli[8:]);size:=binary.LittleEndian.Uint32(cli[12:])
 h:=read(addr,16);if size<16||len(h)!=16||string(h[:4])!="BSJB"{return ""}
 n:=binary.LittleEndian.Uint32(h[12:]);if n==0||n>128||uint64(addr)+16+uint64(n)>0xffffffff||size<16+n{return ""}
 ver:=read(addr+16,n);if len(ver)!=int(n){return ""}
 return string(bytes.TrimRight(ver,"\x00"))
}

func inspectTransitional(data string,r *Report){
 if r.Backend!="Mono"||r.Family!="transitional"{return}
 managed:=filepath.Join(data,"Managed")
 version:=clrMetadataVersion(filepath.Join(managed,"mscorlib.dll"))
 mono4:=strings.HasPrefix(version,"v4.")
 mono2:=strings.HasPrefix(version,"v2.")
 if !mono4&&!mono2{r.Warnings=append(r.Warnings,"UNITY_RA_MONO_CLR_UNVERIFIED: no se pudo verificar mscorlib.");return}
 if mono4{r.Evidence=append(r.Evidence,"Managed mscorlib CLR 4.x")}else{r.Evidence=append(r.Evidence,"Managed mscorlib CLR 2.0 / .NET 3.5")}
 for _,name:=range []string{"System.dll","System.Core.dll","UnityEngine.dll","UnityEngine.CoreModule.dll","UnityEngine.TextRenderingModule.dll","UnityEngine.IMGUIModule.dll"}{
  v:=clrMetadataVersion(filepath.Join(managed,name))
  if !strings.HasPrefix(v,"v2.")&&(!mono4||!strings.HasPrefix(v,"v4.")){r.Warnings=append(r.Warnings,"UNITY_RA_TRANSITIONAL_MODULE_UNVERIFIED: "+name);return}
 }
 r.TransitionalMono4=mono4;r.TransitionalMono35=mono2
 r.Evidence=append(r.Evidence,"Contrato experimental Mono y módulos Unity requeridos presente")
}
