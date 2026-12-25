package main

import (
 "bytes"
 "encoding/binary"
 "io"
 "os"
 "path"
 "sort"
 "strings"
)

type chimePriorityReport struct {
 Scripts int `json:"scripts_read"`
 Matched int `json:"catalog_matches"`
 Exact int `json:"exact_matches"`
 SceneNormalized int `json:"scene_normalized_matches"`
 Opening int `json:"opening_matches"`
 Multiline int `json:"multiline_matches"`
 Unmatched int `json:"catalog_unique_without_script_match"`
 Resources chimeCoverageReport `json:"resources"`
}
type chimeCoverageReport struct {
 Entries int `json:"archive_entries"`
 Extensions map[string]int `json:"extensions"`
 Catalogs int `json:"catalogs"`
 Scripts int `json:"scripts"`
 EnglishTextures int `json:"english_texture_candidates"`
 EnglishLayouts int `json:"english_layout_candidates"`
 EnglishObjects int `json:"english_object_candidates"`
 OtherFormats int `json:"other_formats"`
}
type chimeResourceItem struct{
 Path string `json:"path"`
 Bytes int64 `json:"bytes"`
 State string `json:"state"`
}
type chimeResourceAudit struct{
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 Coverage chimeCoverageReport `json:"coverage"`
 Resources []chimeResourceItem `json:"resources"`
}
func chimeEnglishResource(name string)bool{
 for _,part:=range strings.FieldsFunc(strings.ToLower(name),func(r rune)bool{return r=='_'||r=='.'||r=='-'||r=='/'}){if part=="en"{return true}}
 return false
}
func chimeAuditIndex(idx chimeIndex)chimeResourceAudit{
 a:=chimeResourceAudit{Schema:"ia-chime-resource-coverage-v1",Profile:"cfsi-mo-asb",Coverage:chimeCoverageReport{Entries:len(idx.entries),Extensions:map[string]int{}}}
 for _,x:=range idx.entries{
  ext:=strings.ToLower(path.Ext(x.name));a.Coverage.Extensions[ext]++
  state:="unclassified-not-translated"
  switch ext{
  case ".mo":
   a.Coverage.Catalogs++;state="alternate-language-catalog";if x.name=="locale/en.mo"{state="active-catalog-queued"}
  case ".asb":a.Coverage.Scripts++;state="script-reference-scan-not-directly-translated"
  case ".dds", ".uaz", ".orb":
   if chimeEnglishResource(x.name){
    switch ext{case ".dds":a.Coverage.EnglishTextures++;state="localized-image-ocr-pending";case ".uaz":a.Coverage.EnglishLayouts++;state="localized-layout-schema-pending";case ".orb":a.Coverage.EnglishObjects++;state="localized-object-schema-pending"}
   }else{state="graphical-resource-not-reviewed-for-text"}
  case ".bft":state="font-not-text"
  case ".sbi",".smsw":state="audio-resource"
  case ".hlsl",".fxo",".pso",".vso":state="shader-resource"
  case ".atlas",".skel",".pfx":state="animation-or-effect-not-reviewed-for-text"
  default:a.Coverage.OtherFormats++
  }
  a.Resources=append(a.Resources,chimeResourceItem{x.name,x.size,state})
 }
 return a
}
type chimeMOItem struct{ key,value string }
func chimeItems(source []byte)([]chimeMOItem,error){
 if _,e:=chimeReadMO(source);e!=nil{return nil,e}
 order:=chimeMOOrder(source);n:=int(order.Uint32(source[8:12]));kt,vt:=int(order.Uint32(source[12:16])),int(order.Uint32(source[16:20]))
 get:=func(t,i int)string{p:=t+i*8;l,o:=int(order.Uint32(source[p:p+4])),int(order.Uint32(source[p+4:p+8]));return string(source[o:o+l])}
 out:=make([]chimeMOItem,n);for i:=range out{out[i]=chimeMOItem{get(kt,i),get(vt,i)}};return out,nil
}
func chimeScriptRank(name string)int{
 switch{case name=="as/boot.asb"||strings.HasPrefix(name,"title/"):return 0
 case strings.HasPrefix(name,"event/script/scenario/"):return 1
 case strings.Contains(name,"/script/"):return 2
 default:return 3}
}
func chimeSceneKey(s string)string{
 if len(s)<4||s[:2]!="ev"||s[2]<'0'||s[2]>'9'||s[3]<'0'||s[3]>'9'{return ""}
 // A scene context prefix is added by the game. Its bytecode holds the
 // Japanese body, sometimes with physical line breaks not present in MO.
 // This matching is *only* for priority, never for editing script bytes.
 s=strings.NewReplacer("\r","","\n","").Replace(s[4:]);if len(s)<18{return ""};return s
}
type chimePriorityKey struct{index int;key string}
func chimePrioritize(q *chimeQueue,r io.ReaderAt,idx chimeIndex)(chimePriorityReport,error){
 report:=chimePriorityReport{Resources:chimeAuditIndex(idx).Coverage}
 items,e:=chimeItems(q.source);if e!=nil{return report,e}
 exact,normalized:=map[uint64][]chimePriorityKey{},map[uint64][]chimePriorityKey{}
 for i,it:=range items{
  if !chimeVisible(it.value){continue}
  if len(it.key)>=8{k:=binary.LittleEndian.Uint64([]byte(it.key)[:8]);exact[k]=append(exact[k],chimePriorityKey{i,it.key})}
  if s:=chimeSceneKey(it.key);s!=""{k:=binary.LittleEndian.Uint64([]byte(s)[:8]);normalized[k]=append(normalized[k],chimePriorityKey{i,s})}
 }
 scripts:=append([]chimeEntry(nil),idx.entries...)
 sort.SliceStable(scripts,func(i,j int)bool{a,b:=chimeScriptRank(scripts[i].name),chimeScriptRank(scripts[j].name);if a!=b{return a<b};return scripts[i].name<scripts[j].name})
 ranks:=map[string]int{};var total int64;sequence:=0
 for _,s:=range scripts{
  if !strings.HasSuffix(s.name,".asb"){continue}
  if s.size<4||s.size>8<<20||total+s.size>64<<20{continue}
  data:=make([]byte,int(s.size));if _,e=r.ReadAt(data,s.off);e!=nil{return report,e}
  if !bytes.HasPrefix(data,[]byte("ASB\x00")){continue}
  total+=s.size;report.Scripts++
  scan:=func(blob []byte,keys map[uint64][]chimePriorityKey,normalizedMatch bool){
   for p:=4;p+8<=len(blob);p++{
    for _,match:=range keys[binary.LittleEndian.Uint64(blob[p:p+8])]{
     it:=items[match.index];if !bytes.HasPrefix(blob[p:],[]byte(match.key)){continue}
     if _,ok:=ranks[it.value];ok{continue}
     ranks[it.value]=sequence;sequence++;report.Matched++;if normalizedMatch{report.SceneNormalized++}else{report.Exact++}
     if chimeScriptRank(s.name)==0||strings.HasPrefix(s.name,"event/script/scenario/rez_1_1_01"){report.Opening++}
     if strings.ContainsAny(it.value,"\r\n"){report.Multiline++}
    }
   }
  }
  scan(data,exact,false)
  // Normalize only the lookup view, not the underlying program or catalogue.
  clean:=make([]byte,0,len(data));for _,b:=range data{if b!='\r'&&b!='\n'{clean=append(clean,b)}}
  scan(clean,normalized,true)
 }
 report.Unmatched=max(0,q.counts.Unique-len(ranks))
 sort.SliceStable(q.tasks,func(i,j int)bool{
  a,oka:=ranks[q.tasks[i].Text];b,okb:=ranks[q.tasks[j].Text]
  if oka!=okb{return oka};if oka{return a<b};return q.tasks[i].ID<q.tasks[j].ID
 })
 return report,nil
}
func chimePrioritizeArchive(q *chimeQueue,path string)(chimePriorityReport,chimeResourceAudit,error){
 f,e:=os.Open(path);if e!=nil{return chimePriorityReport{},chimeResourceAudit{},e};defer f.Close()
 st,e:=f.Stat();if e!=nil{return chimePriorityReport{},chimeResourceAudit{},e}
 idx,e:=chimeReadIndex(f,st.Size());if e!=nil{return chimePriorityReport{},chimeResourceAudit{},e}
 report,e:=chimePrioritize(q,f,idx);return report,chimeAuditIndex(idx),e
}
