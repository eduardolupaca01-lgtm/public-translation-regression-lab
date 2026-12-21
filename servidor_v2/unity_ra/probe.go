// Package unityra implements the independent, read-only Unity RA inspection.
package unityra

import (
 "bytes"
 "debug/pe"
 "encoding/binary"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "regexp"
 "sort"
 "strconv"
 "strings"
)

type Report struct {
 State, Code, Version, Architecture, Backend, Family string
 Evidence, Warnings []string
 // Recognition is never an installation authorization.
 Installable bool
 // Transitional .NET 4.x compatibility evidence; never a runtime certificate.
 TransitionalMono4,TransitionalMono35 bool
}

func (r Report) Summary() string {
 fields := []string{"[UNITY_RA_"+r.Code+"] Estado: "+r.State}
 for _, item := range []struct{ label, value string }{
  {"Versión",r.Version},{"Arquitectura",r.Architecture},{"Backend",r.Backend},{"Familia",r.Family},
 } { if item.value!="" { fields=append(fields,item.label+": "+item.value) } }
 for _, e:=range r.Evidence { fields=append(fields,"Evidencia: "+e) }
 for _, w:=range r.Warnings { fields=append(fields,"Aviso: "+w) }
 if !r.Installable { fields=append(fields,"La detección por sí sola no autoriza la instalación; se requiere un adaptador autorizado y verificado.") }
 return strings.Join(fields,"\r\n")
}

func safeStat(path string) (os.FileInfo,error) {
 abs,e:=filepath.Abs(path);if e!=nil{return nil,e}
 for p:=abs;;p=filepath.Dir(p) {
  st,e:=os.Lstat(p);if e!=nil{return nil,e}
  if st.Mode()&os.ModeSymlink!=0 || st.Mode()&os.ModeIrregular!=0 || reparseInfo(st) {return nil,fmt.Errorf("unsafe path")}
  if filepath.Dir(p)==p {break}
 }
 return os.Lstat(abs)
}

func isRegular(path string) bool {
 st,e:=safeStat(path);return e==nil&&st.Mode().IsRegular()
}

func isDirectory(path string) bool {
 st,e:=safeStat(path);return e==nil&&st.IsDir()
}

func header(path string,n int) []byte {
 if !isRegular(path){return nil}
 f,e:=os.Open(path);if e!=nil{return nil};defer f.Close()
 b:=make([]byte,n);k,e:=io.ReadFull(f,b)
 if e!=nil&&e!=io.EOF&&e!=io.ErrUnexpectedEOF{return nil};return b[:k]
}

func architecture(path string) string {
 if !isRegular(path){return ""}
 f,e:=pe.Open(path);if e!=nil{return ""};defer f.Close()
 if len(f.Sections)==0{return ""}
 switch f.Machine {
 case pe.IMAGE_FILE_MACHINE_I386:
  if _,ok:=f.OptionalHeader.(*pe.OptionalHeader32);ok{return "x86"}
 case pe.IMAGE_FILE_MACHINE_AMD64:
  if _,ok:=f.OptionalHeader.(*pe.OptionalHeader64);ok{return "x64"}
 case pe.IMAGE_FILE_MACHINE_ARM64:
  if _,ok:=f.OptionalHeader.(*pe.OptionalHeader64);ok{return "arm64"}
 }
 return ""
}

var versionPattern=regexp.MustCompile("^(?:[1-9][0-9]{0,3})\\.[0-9]{1,3}\\.[0-9]{1,4}(?:[abfp][0-9]{1,5})?(?:c[0-9]{1,5})?$")

func versionAt(b []byte,offset int) string {
 if offset>=len(b){return ""}
 end:=bytes.IndexByte(b[offset:],0)
 if end<=0||end>48{return ""}
 s:=string(b[offset:offset+end]);if !versionPattern.MatchString(s){return ""}
 return s
}

func family(version string) string {
 major,_:=strconv.Atoi(strings.Split(version,".")[0])
 switch {
 case major>=1&&major<=5:return "legacy"
 case major>=2017&&major<=2018:return "transitional"
 case major>=2019&&major<=2023:return "modern"
 case major>=6000:return "unity-6-and-later"
 default:return "unclassified"
 }
}

// Inspect never launches the selected game or any worker, scans only explicit
// file markers, and performs no writes. Version strings are candidate evidence,
// not proof of runtime ABI compatibility.
func Inspect(exe string) Report {
 r:=Report{State:"not-detected",Code:"INVALID_EXE"}
 if !strings.EqualFold(filepath.Ext(exe),".exe")||!isRegular(exe){return r}
 r.Architecture=architecture(exe)
 if r.Architecture=="" {r.Code="PE_INVALID_OR_UNSUPPORTED";return r}
 root:=filepath.Dir(exe)
 data:=filepath.Join(root,strings.TrimSuffix(filepath.Base(exe),filepath.Ext(exe))+"_Data")
 if !isDirectory(data){r.Code="DATA_DIRECTORY_MISSING_OR_UNSAFE";return r}
 join:=func(parts ...string) string {return filepath.Join(append([]string{data},parts...)...)}
 hasPlayer:=isRegular(filepath.Join(root,"UnityPlayer.dll"))
 versionSources:=[]struct{name string; offsets []int}{
  {"globalgamemanagers",[]int{20,48}},{"mainData",[]int{20}},{"data.unity3d",[]int{18}},
 }
 versions:=map[string]bool{}
 marker:=false
 for _,s:=range versionSources {
  b:=header(join(s.name),128)
  if len(b)>0 {marker=true}
  for _,off:=range s.offsets {if v:=versionAt(b,off);v!="" {versions[v]=true;r.Evidence=append(r.Evidence,fmt.Sprintf("%s header +%d: %s",s.name,off,v))}}
 }
 if !marker&&!hasPlayer {r.Code="UNITY_MARKERS_MISSING";return r}
 r.State="incomplete-detection"
 if hasPlayer {
  r.Evidence=append(r.Evidence,"UnityPlayer.dll")
  if architecture(filepath.Join(root,"UnityPlayer.dll"))!=r.Architecture {
   r.Code="PLAYER_ARCH_MISMATCH";return r
  }
 }
 found:=make([]string,0,len(versions));for v:=range versions {found=append(found,v)};sort.Strings(found)
 if len(found)>1 {r.Code="VERSION_CONFLICT";return r}
 if len(found)==1 {r.Version=found[0];r.Family=family(r.Version)}
 monoEngine:=isRegular(join("Managed","UnityEngine.dll"))||isRegular(join("Managed","UnityEngine.CoreModule.dll"))
 monoRuntime:=false
 for _,dir:=range []string{root,data} {
  for _,rel:=range []string{"mono.dll","Mono/mono.dll","Mono/EmbedRuntime/mono.dll","MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll","MonoBleedingEdge/EmbedRuntime/mono-2.0-sgen.dll"}{
   if isRegular(filepath.Join(dir,filepath.FromSlash(rel))){monoRuntime=true}
  }
 }
 gameAssembly:=filepath.Join(root,"GameAssembly.dll")
 meta:=join("il2cpp_data","Metadata","global-metadata.dat")
 hasAssembly:=isRegular(gameAssembly);hasMeta:=isRegular(meta)
 if monoEngine {r.Evidence=append(r.Evidence,"Managed UnityEngine assembly")}
 if monoRuntime {r.Evidence=append(r.Evidence,"Mono runtime marker")}
 if hasAssembly {r.Evidence=append(r.Evidence,"GameAssembly.dll")}
 if hasMeta {r.Evidence=append(r.Evidence,"IL2CPP metadata")}
 if monoRuntime&&(hasAssembly||hasMeta) {r.Code="BACKEND_CONFLICT";return r}
 switch {
 case hasAssembly||hasMeta:
  r.Backend="IL2CPP"
  b:=header(meta,8)
  if !hasAssembly||len(b)!=8||binary.LittleEndian.Uint32(b[:4])!=0xfab11baf||binary.LittleEndian.Uint32(b[4:])==0 {r.Code="IL2CPP_METADATA_INCOMPLETE";return r}
  if architecture(gameAssembly)!=r.Architecture {r.Code="IL2CPP_ARCH_MISMATCH";return r}
 case monoEngine&&monoRuntime:r.Backend="Mono"
 case monoEngine||monoRuntime:r.Backend="Mono";r.Code="MONO_EVIDENCE_INCOMPLETE";return r
 default:r.Code="BACKEND_UNKNOWN";return r
 }
 if r.Version==""{r.Code="VERSION_UNKNOWN";return r}
 if r.Family=="unclassified" {r.Code="VERSION_UNCLASSIFIED";return r}
 inspectTransitional(data,&r)
 r.State="candidate-detected";r.Code="PROFILE_CANDIDATE"
 if r.Architecture=="arm64"{r.Warnings=append(r.Warnings,"Windows ARM64: fuera de los perfiles x86/x64 iniciales.")}
 return r
}
