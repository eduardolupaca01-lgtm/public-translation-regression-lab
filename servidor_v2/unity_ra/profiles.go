package unityra

import (
 "archive/zip"
 "bytes"
 "crypto/sha256"
 "debug/pe"
 _ "embed"
 "encoding/json"
 "encoding/hex"
 "errors"
 "fmt"
 "io"
 "path"
 "regexp"
 "sort"
 "strings"
)

const maxAdapterArchive=128<<20
const maxAdapterFile=64<<20
const maxAdapterExpanded=256<<20
const maxAdapterEntries=2048

// ProfilePin is release policy, not information supplied by a game or
// an installation receipt. Approval requires an exact reviewed archive
// and acceptance evidence for the exact engine version/backend/ABI.
type ProfilePin struct{
 ID, Version, Backend, Arch, Loader, ArchiveSHA256, AcceptanceSHA256 string
}

// Empty until a genuine Windows game acceptance run and loader/adapter
// binaries have been independently reviewed. No synthetic fixture may
// populate this list. Keep previous accepted pins for restoration.
//go:embed certified_profiles.json
var releaseCatalog []byte
var releasePins=readReleasePins(releaseCatalog)

func readReleasePins(raw []byte)[]ProfilePin{
 var pins []ProfilePin
 d:=json.NewDecoder(bytes.NewReader(raw));d.DisallowUnknownFields()
 if d.Decode(&pins)!=nil||pins==nil||len(pins)>8{return nil}
 var extra any;if d.Decode(&extra)!=io.EOF{return nil}
 ids:=map[string]bool{};profiles:=map[string]bool{}
 for _,p:=range pins{
  key:=p.Version+"|"+p.Backend+"|"+p.Arch
  if !validPin(p)||strings.HasPrefix(p.ID,"ra08-")||ids[p.ID]||profiles[key]{return nil};ids[p.ID]=true;profiles[key]=true
 }
 return pins
}
func certifiedAdapter(a *AdapterPackage)error{
 if a==nil{return errors.New("ADAPTER_NOT_AVAILABLE")}
 p,e:=CertifiedProfileByID(a.pin.ID);if e!=nil{return e}
 if p!=a.pin{return errors.New("ADAPTER_PROFILE_NOT_CERTIFIED")}
 return nil
}

func CandidateLoader(r Report)string{
 if r.State!="candidate-detected"||r.Architecture!="x86"&&r.Architecture!="x64"{return "unsupported"}
 switch r.Backend{
 case "Mono":
  if r.Family=="legacy"{return "mono-legacy-review"}
  return "bepinex5-mono"
 case "IL2CPP":return "bepinex6-il2cpp"
 }
 return "unsupported"
}
func validDigest(s string)bool{
 if len(s)!=64||strings.ToLower(s)!=s{return false};_,e:=hex.DecodeString(s);return e==nil
}
var profileID=regexp.MustCompile("^[a-z0-9][a-z0-9-]{0,63}$")
func validPin(p ProfilePin)bool{
 if strings.HasPrefix(p.ID,"ra08-"){return IsExperimentalPin(p)}
 if !profileID.MatchString(p.ID)||!versionPattern.MatchString(p.Version)||!validDigest(p.ArchiveSHA256)||!validDigest(p.AcceptanceSHA256){return false}
 if p.Arch!="x86"&&p.Arch!="x64"{return false}
 return p.Backend=="Mono"&&(p.Loader=="bepinex5-mono"||p.Loader=="mono-legacy-review")||p.Backend=="IL2CPP"&&p.Loader=="bepinex6-il2cpp"
}
func matchesPin(r Report,p ProfilePin)bool{
 return validPin(p)&&r.State=="candidate-detected"&&((!IsExperimentalPin(p)&&r.Version==p.Version)||(IsExperimentalPin(p)&&experimentalVersion.MatchString(r.Version)))&&r.Backend==p.Backend&&r.Architecture==p.Arch&&CandidateLoader(r)==p.Loader
}
func resolveProfile(r Report,pins []ProfilePin)(ProfilePin,error){
 var found ProfilePin
 for _,p:=range pins{if matchesPin(r,p){if found.ID!=""{return ProfilePin{},errors.New("PROFILE_AMBIGUOUS")};found=p}}
 if found.ID==""{return ProfilePin{},errors.New("PROFILE_NOT_CERTIFIED")};return found,nil
}
func CertifiedProfiles()([]ProfilePin,error){
 if releasePins==nil{return nil,errors.New("PROFILE_CATALOG_INVALID")}
 out:=make([]ProfilePin,len(releasePins));copy(out,releasePins);return out,nil
}
func CertifiedProfile(r Report)(ProfilePin,error){return resolveProfile(r,releasePins)}
func CertifiedProfileByID(id string)(ProfilePin,error){
 var found ProfilePin
 for _,p:=range releasePins{if p.ID==id&&validPin(p){if found.ID!=""{return ProfilePin{},errors.New("PROFILE_AMBIGUOUS")};found=p}}
 if found.ID==""{return ProfilePin{},errors.New("PROFILE_NOT_CERTIFIED")};return found,nil
}
func ArchiveName(p ProfilePin)string{return "unity-ra/"+p.ID+".zip"}

type adapterFile struct{Name, SHA256 string; Size int64}
type AdapterPackage struct{pin ProfilePin; files []adapterFile; archive *zip.Reader; raw []byte; entries map[string]*zip.File}

func safeAdapterName(s string)bool{
 if len(s)>220||!validNodeName(s){return false}
 for _,part:=range strings.Split(s,"/"){
  if strings.HasSuffix(part,".")||strings.HasSuffix(part," "){return false}
  for _,c:=range part{if c<32||c>126||strings.ContainsRune("<>:\"\\|?*",c){return false}}
  stem:=strings.ToUpper(strings.TrimSpace(strings.SplitN(part,".",2)[0]))
  if stem=="CON"||stem=="PRN"||stem=="AUX"||stem=="NUL"||stem=="CONIN$"||stem=="CONOUT$"||len(stem)==4&&(strings.HasPrefix(stem,"COM")||strings.HasPrefix(stem,"LPT"))&&stem[3]>='0'&&stem[3]<='9'{return false}
 }
 return true
}
func adapterPathAllowed(name string,p ProfilePin)bool{
 switch name{case "winhttp.dll","doorstop_config.ini",".doorstop_version":return true}
 if strings.HasPrefix(name,"BepInEx/core/"){return true}
 if strings.HasPrefix(name,"BepInEx/plugins/UnityRA/"){return true}
 if strings.HasPrefix(name,"dotnet/")&&p.Backend=="IL2CPP"{return true}
 return false
}
func pluginPath(p ProfilePin)string{
 if p.Backend=="Mono"{return "BepInEx/plugins/UnityRA/UnityRA.Mono.dll"}
 return "BepInEx/plugins/UnityRA/UnityRA.IL2CPP.dll"
}
func peArchBytes(b []byte)string{
 f,e:=pe.NewFile(bytes.NewReader(b));if e!=nil{return ""};defer f.Close()
 if len(f.Sections)==0{return ""}
 if f.Machine==pe.IMAGE_FILE_MACHINE_I386{if _,ok:=f.OptionalHeader.(*pe.OptionalHeader32);ok{return "x86"}}
 if f.Machine==pe.IMAGE_FILE_MACHINE_AMD64{if _,ok:=f.OptionalHeader.(*pe.OptionalHeader64);ok{return "x64"}}
 return ""
}
func (a *AdapterPackage) read(name string)([]byte,error){
 f:=a.entries[name];if f==nil||f.UncompressedSize64>maxAdapterFile{return nil,errors.New("ADAPTER_ENTRY_MISSING")}
 r,e:=f.Open();if e!=nil{return nil,e};defer r.Close()
 b,e:=io.ReadAll(io.LimitReader(r,maxAdapterFile+1));if e!=nil||uint64(len(b))!=f.UncompressedSize64{return nil,errors.New("ADAPTER_ENTRY_SIZE")};return b,nil
}

// VerifyAdapter is used only with the release pin selected from compiled
// policy, never a pin taken from the ZIP or a game-side manifest.
func VerifyAdapter(p ProfilePin,raw []byte)(*AdapterPackage,error){
 if !validPin(p)||len(raw)==0||len(raw)>maxAdapterArchive||sha(raw)!=p.ArchiveSHA256{return nil,errors.New("ADAPTER_ARCHIVE_SHA")}
 // Copy the bytes: callers cannot change the verified archive later.
 raw=append([]byte(nil),raw...)
 z,e:=zip.NewReader(bytes.NewReader(raw),int64(len(raw)));if e!=nil||len(z.File)>maxAdapterEntries{return nil,errors.New("ADAPTER_ZIP_INVALID")}
 a:=&AdapterPackage{pin:p,archive:z,raw:raw,entries:map[string]*zip.File{}}
 type prefix struct{name string;file bool};seen:=map[string]prefix{}
 total:=uint64(0)
 for _,f:=range z.File{
  n:=f.Name
  if !safeAdapterName(n)||!adapterPathAllowed(n,p)||!f.Mode().IsRegular()||f.UncompressedSize64==0||f.UncompressedSize64>maxAdapterFile{return nil,errors.New("ADAPTER_ENTRY_INVALID")}
  if a.entries[n]!=nil{return nil,errors.New("ADAPTER_DUPLICATE_ENTRY")}
  parts:=strings.Split(n,"/")
  for j:=range parts{s:=strings.Join(parts[:j+1],"/");entry:=prefix{s,j==len(parts)-1};key:=strings.ToLower(s);if old,ok:=seen[key];ok&&old!=entry{return nil,errors.New("ADAPTER_PATH_COLLISION")};seen[key]=entry}
  total+=f.UncompressedSize64;if total>maxAdapterExpanded{return nil,errors.New("ADAPTER_EXPANSION_LIMIT")}
  a.entries[n]=f
 }
 required:=[]string{"winhttp.dll","doorstop_config.ini",pluginPath(p)}
 if p.Backend=="Mono"{required=append(required,"BepInEx/core/BepInEx.dll")}else{required=append(required,"BepInEx/core/BepInEx.Unity.IL2CPP.dll")}
 for _,n:=range required{if a.entries[n]==nil{return nil,errors.New("ADAPTER_INCOMPLETE")}}
 proxy,e:=a.read("winhttp.dll");if e!=nil||peArchBytes(proxy)!=p.Arch{return nil,errors.New("ADAPTER_PROXY_ARCH")}
 plug,e:=a.read(pluginPath(p));if e!=nil||peArchBytes(plug)==""{return nil,errors.New("ADAPTER_PLUGIN_PE")}
 if IsExperimentalPin(p)&&!managedPEBytes(plug){return nil,errors.New("ADAPTER_PLUGIN_NOT_MANAGED")}
 for name,f:=range a.entries{
  r,e:=f.Open();if e!=nil{return nil,e};h:=sha256.New()
  n,e:=io.Copy(h,io.LimitReader(r,maxAdapterFile+1));ce:=r.Close()
  if e!=nil||ce!=nil||uint64(n)!=f.UncompressedSize64{return nil,errors.New("ADAPTER_ENTRY_READ")}
  a.files=append(a.files,adapterFile{name,hex.EncodeToString(h.Sum(nil)),n})
 }
 // Loader activation last; restoration removes it first.
 sort.Slice(a.files,func(i,j int)bool{if a.files[j].Name=="winhttp.dll"{return a.files[i].Name!="winhttp.dll"};if a.files[i].Name=="winhttp.dll"{return false};return a.files[i].Name<a.files[j].Name})
 return a,nil
}
func (p *AdapterPackage) Summary()string{return fmt.Sprintf("Perfil %s | %s | %s | %d archivos verificados",p.pin.ID,p.pin.Loader,p.pin.Arch,len(p.files))}
func (p *AdapterPackage) ReceiptID()string{return p.pin.ID}
func permittedRoot(name string)bool{
 // Foreign loaders and proxy DLLs must never be silently replaced.
 switch strings.ToLower(name){case "bepinex","melonloader","mods","plugins","ipa","doorstop_config.ini",".doorstop_version","winhttp.dll","version.dll","dinput8.dll","dxgi.dll","d3d11.dll","dotnet","winmm.dll":return false}
 return true
}
func relParent(name string)string{return path.Dir(name)}
