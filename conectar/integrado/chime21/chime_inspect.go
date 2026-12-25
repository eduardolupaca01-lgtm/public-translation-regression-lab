package main

// Motor 21: read-only, bounded CFSI + GNU MO inspection. The executable is
// never started, and no game files, names, scripts or media are changed.
import (
 "bufio"
 "bytes"
 "compress/gzip"
 "crypto/sha256"
 "debug/pe"
 "encoding/binary"
 "encoding/hex"
 "encoding/json"
 "errors"
 "io"
 "os"
 "path/filepath"
 "sort"
 "strings"
 "unicode/utf8"
)

const chimeMaxIndex int64 = 64 << 20
const chimeMaxCatalog int64 = 64 << 20

type chimeEntry struct { name string; off, size int64 }
type chimeIndex struct { folders int; base int64; entries []chimeEntry }
type chimeMO struct {
 Bytes int `json:"bytes"`
 Keys int `json:"keys"`
 Empty int `json:"empty"`
 Multiline int `json:"multiline"`
 KeyDigest string `json:"key_digest"`
}
type chimeFont struct {
 GlyphEntries int `json:"glyph_entries"`
 SpanishCodepoints int `json:"spanish_codepoints"`
 SpanishExpected int `json:"spanish_expected"`
 RenderVerified bool `json:"render_verified"`
}
type chimeInventory struct {
 Schema string `json:"schema"`
 Motor int `json:"motor"`
 State string `json:"state"`
 Folders int `json:"folders"`
 Entries int `json:"entries"`
 ASB int `json:"asb_verified"`
 Fonts int `json:"bft_fonts"`
 FontProfiles map[string]chimeFont `json:"font_profiles"`
 Catalogs map[string]chimeMO `json:"catalogs"`
 SameKeys bool `json:"catalog_keys_agree"`
 RuntimeVerified bool `json:"runtime_verified"`
}
func chimeErr(s string) error {return errors.New("IA_CHIME_"+s)}
func chimeNameOK(s string) bool {
 if s==""||strings.HasPrefix(s,"/")||strings.ContainsAny(s,"\\:"){return false}
 for _,p:=range strings.Split(s,"/"){if p==""||p=="."||p==".."{return false}}
 for _,c:=range []byte(s){if c<32||c>126{return false}}
 return true
}
func chimeReadIndex(r io.ReaderAt, size int64) (chimeIndex,error) {
 var out chimeIndex
 if size<16{return out,chimeErr("CFSI_SIZE")}
 reader:=bufio.NewReader(io.NewSectionReader(r,0,min(size,chimeMaxIndex)))
 var pos int64
 take:=func(n int)([]byte,error){
  if n<0||pos+int64(n)>min(size,chimeMaxIndex){return nil,chimeErr("CFSI_INDEX_LIMIT")}
  b:=make([]byte,n);_,e:=io.ReadFull(reader,b);if e!=nil{return nil,chimeErr("CFSI_TRUNCATED")};pos+=int64(n);return b,nil
 }
 count:=func()(int,error){b,e:=take(1);if e!=nil{return 0,e};if b[0]!=252{return int(b[0]),nil};b,e=take(2);if e!=nil{return 0,e};return int(binary.LittleEndian.Uint16(b)),nil}
 name:=func()(string,error){b,e:=take(1);if e!=nil{return "",e};b,e=take(int(b[0]));return string(b),e}
 n,e:=count();if e!=nil{return out,e};if n==0{return out,chimeErr("CFSI_EMPTY")};out.folders=n
 seen:=map[string]bool{}
 for i:=0;i<n;i++{
  dir,e:=name();if e!=nil{return out,e}
  if dir!=""&&(!strings.HasSuffix(dir,"/")||!chimeNameOK(strings.TrimSuffix(dir,"/"))){return out,chimeErr("CFSI_PATH")}
  files,e:=count();if e!=nil{return out,e}
  if files>200000-len(out.entries){return out,chimeErr("CFSI_ENTRY_LIMIT")}
  for j:=0;j<files;j++{
   leaf,e:=name();if e!=nil{return out,e};path:=dir+leaf
   if strings.Contains(leaf,"/")||!chimeNameOK(path)||seen[strings.ToLower(path)]{return out,chimeErr("CFSI_PATH_OR_DUPLICATE")}
   seen[strings.ToLower(path)]=true
   b,e:=take(8);if e!=nil{return out,e}
   out.entries=append(out.entries,chimeEntry{path,int64(binary.LittleEndian.Uint32(b))*16,int64(binary.LittleEndian.Uint32(b[4:]))})
  }
 }
 out.base=(pos+15)&^15
 if out.base>size||len(out.entries)==0{return out,chimeErr("CFSI_DATA_BASE")}
 for i:=range out.entries{
  x:=&out.entries[i];x.off+=out.base
  if x.off>size||x.size>size-x.off{return out,chimeErr("CFSI_ENTRY_BOUNDS")}
 }
 sorted:=append([]chimeEntry(nil),out.entries...)
 sort.Slice(sorted,func(i,j int)bool{return sorted[i].off<sorted[j].off})
 end:=out.base
 for _,x:=range sorted{if x.size==0{continue};if x.off<end{return out,chimeErr("CFSI_OVERLAP")};end=x.off+x.size}
 return out,nil
}
func chimeReadMO(blob []byte)(chimeMO,error){
 var result chimeMO
 if len(blob)<28||int64(len(blob))>chimeMaxCatalog{return result,chimeErr("MO_SIZE")}
 var order binary.ByteOrder
 switch {case bytes.Equal(blob[:4],[]byte{0xde,0x12,0x04,0x95}):order=binary.LittleEndian;case bytes.Equal(blob[:4],[]byte{0x95,0x04,0x12,0xde}):order=binary.BigEndian;default:return result,chimeErr("MO_MAGIC")}
 u:=func(p int)int64{return int64(order.Uint32(blob[p:p+4]))}
 rev,n,ko,vo,hn,ho:=u(4),u(8),u(12),u(16),u(20),u(24)
 total:=int64(len(blob))
 if rev!=0||n<1||n>500000||ko<28||vo<28||ko+8*n>total||vo+8*n>total||
 !(ko+8*n<=vo||vo+8*n<=ko){return result,chimeErr("MO_TABLE")}
 if hn>0 {if ho<28||ho+4*hn>total{return result,chimeErr("MO_HASH")};for i:=int64(0);i<hn;i++{if u(int(ho+4*i))>n{return result,chimeErr("MO_HASH_SLOT")}}}
 val:=func(t,i int64)([]byte,error){l,o:=u(int(t+8*i)),u(int(t+8*i+4));if o>=total||l>=total-o||blob[o+l]!=0{return nil,chimeErr("MO_STRING_BOUNDS")};b:=blob[o:o+l];if !utf8.Valid(b){return nil,chimeErr("MO_UTF8")};return b,nil}
 h:=sha256.New()
 var prev []byte
 for i:=int64(0);i<n;i++{
  k,e:=val(ko,i);if e!=nil{return result,e};v,e:=val(vo,i);if e!=nil{return result,e}
  if i==0 {
   if len(k)!=0||!bytes.Contains(bytes.ToLower(v),[]byte("charset=utf-8")){return result,chimeErr("MO_HEADER")}
  }else{
   if bytes.Compare(prev,k)>=0{return result,chimeErr("MO_KEY_ORDER")}
   result.Keys++;if len(v)==0{result.Empty++};if bytes.Contains(v,[]byte("\n")){result.Multiline++}
  }
  prev=k
  var length [4]byte;binary.LittleEndian.PutUint32(length[:],uint32(len(k)));h.Write(length[:]);h.Write(k)
 }
 result.Bytes=len(blob);result.KeyDigest=hex.EncodeToString(h.Sum(nil))
 return result,nil
}
func chimeReadBFT(blob []byte)(chimeFont,error){
 var result chimeFont
 if len(blob)<6||blob[4]!=0x1f||blob[5]!=0x8b{return result,chimeErr("BFT_PROFILE")}
 size:=int64(binary.LittleEndian.Uint32(blob))
 if size<16||size>32<<20{return result,chimeErr("BFT_SIZE")}
 z,e:=gzip.NewReader(bytes.NewReader(blob[4:]));if e!=nil{return result,chimeErr("BFT_GZIP")};defer z.Close()
 data,e:=io.ReadAll(io.LimitReader(z,size+1));if e!=nil||int64(len(data))!=size||!bytes.Equal(data[:2],[]byte("BF")){return result,chimeErr("BFT_HEADER")}
 n:=int64(binary.LittleEndian.Uint32(data[12:16]))
 if n<1||n>100000||16+16*n>size{return result,chimeErr("BFT_TABLE")}
 found:=map[rune]bool{}
 var prev rune=-1
 for i:=int64(0);i<n;i++{p:=16+16*i;c:=rune(data[p])|rune(data[p+1])<<8|rune(data[p+2])<<16;if !utf8.ValidRune(c)||c<=prev{return result,chimeErr("BFT_CODEPOINTS")};found[c]=true;prev=c}
 spanish:="áéíóúüñÁÉÍÓÚÜÑ¿¡"
 result.GlyphEntries=int(n);result.SpanishExpected=utf8.RuneCountInString(spanish)
 for _,c:=range spanish{if found[c]{result.SpanishCodepoints++}}
 return result,nil
}
func chimeRegular(p string)bool {s,e:=os.Lstat(p);return e==nil&&s.Mode().IsRegular()}
func chimeInspectArchive(p string)(chimeInventory,error){
 result:=chimeInventory{Schema:"ia-chime-cfsi-diagnostic-v1",Motor:21,State:"read-only",Catalogs:map[string]chimeMO{},FontProfiles:map[string]chimeFont{},SameKeys:true}
 if !chimeRegular(p){return result,chimeErr("CFSI_MISSING")}
 f,e:=os.Open(p);if e!=nil{return result,e};defer f.Close();st,e:=f.Stat();if e!=nil{return result,e}
 idx,e:=chimeReadIndex(f,st.Size());if e!=nil{return result,e};result.Folders=idx.folders;result.Entries=len(idx.entries)
 first:="";var moTotal int64
 for _,x:=range idx.entries{
  ext:=strings.ToLower(filepath.Ext(x.name))
  switch ext{
  case ".asb":
   if x.size<4{return result,chimeErr("ASB_SIZE")}
   var magic [4]byte;if _,e=f.ReadAt(magic[:],x.off);e!=nil||string(magic[:])!="ASB\x00"{return result,chimeErr("ASB_PROFILE")}
   result.ASB++
  case ".bft":
   result.Fonts++
   if x.name=="font/en32.bft"||x.name=="font/en40.bft"{
    if x.size>32<<20{return result,chimeErr("BFT_LIMIT")}
    buf:=make([]byte,int(x.size));if _,e=f.ReadAt(buf,x.off);e!=nil{return result,chimeErr("BFT_READ")}
    font,e:=chimeReadBFT(buf);if e!=nil{return result,e};result.FontProfiles[x.name]=font
   }
  case ".mo":
   moTotal+=x.size
   if len(result.Catalogs)>=64||x.size>chimeMaxCatalog||moTotal>128<<20{return result,chimeErr("MO_LIMIT")}
   buf:=make([]byte,int(x.size));if _,e=f.ReadAt(buf,x.off);e!=nil{return result,chimeErr("MO_READ")}
   mo,e:=chimeReadMO(buf);if e!=nil{return result,e}
   if first==""{first=mo.KeyDigest}else if first!=mo.KeyDigest{result.SameKeys=false}
   result.Catalogs[x.name]=mo
  }
 }
 if result.Catalogs["locale/en.mo"].Keys==0||result.ASB==0||!result.SameKeys{return result,chimeErr("PROFILE_NOT_VERIFIED")}
 result.State="resources-verified-runtime-pending"
 return result,nil
}
func chimeInspect(exe string)(string,error){
 if !chimeRegular(exe)||!strings.EqualFold(filepath.Ext(exe),".exe"){return "",chimeErr("SELECT_ORIGINAL_EXE")}
 s,e:=os.Stat(exe);if e!=nil||s.Size()>64<<20{return "",chimeErr("EXE_SIZE")}
 pef,e:=pe.Open(exe);if e!=nil{return "",chimeErr("PE")};machine:=pef.FileHeader.Machine;pef.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_AMD64{return "",chimeErr("PE_ARCH")}
 b,e:=os.ReadFile(exe);if e!=nil{return "",e}
 for _,marker:=range []string{":locale/%s.mo","gettext","AngelScript"}{if !bytes.Contains(b,[]byte(marker)){return "",chimeErr("EXE_MARKERS")}}
 info,e:=chimeInspectArchive(filepath.Join(filepath.Dir(exe),"00000000.cfsi"));if e!=nil{return "",e}
 raw,e:=json.Marshal(info);return string(raw),e
}
