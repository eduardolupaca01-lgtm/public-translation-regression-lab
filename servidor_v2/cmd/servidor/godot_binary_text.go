package main

import (
 "encoding/binary"
 "strings"
 "sort"
 "unicode/utf8"
)

// Read only documented, uncompressed little-endian Godot RSRC data. No
// ResourceLoader, script evaluation, object creation or external references.
// Return no text from an incomplete or unknown structure.
type godotBinaryTextReader struct{
 godotLocaleReader
 major,format uint32
 names []string
 budget int
}
func(r *godotBinaryTextReader) count(max uint32,shared bool)int{
 n:=r.u32();if shared{n&=0x7fffffff}
 if r.bad||n>max{r.bad=true;return 0};return int(n)
}
func(r *godotBinaryTextReader) name()string{
 n:=r.u32()
 if n&0x80000000!=0{
  n&=0x7fffffff;if n>1<<20{r.bad=true;return ""}
  b:=r.take(int(n));if !utf8.Valid(b){r.bad=true;return ""}
  s:=strings.TrimSuffix(string(b),"\x00");if strings.ContainsRune(s,0){r.bad=true;return ""};return s
 }
 if n>=uint32(len(r.names)){r.bad=true;return ""}
 return r.names[n]
}
func(r *godotBinaryTextReader) variant(depth int)any{
 if r.bad||depth>32||r.budget<=0{r.bad=true;return nil};r.budget--
 kind:=r.u32()
 if r.major<4&&kind>=42{r.bad=true;return nil}
 if r.major<3&&kind>=40{r.bad=true;return nil}
 switch kind{
 case 1,42,43:return nil
 case 2:return r.u32()!=0
 case 3:return int(int32(r.u32()))
 case 5,44:return r.str()
 case 40:return int64(r.u64())
 case 22:
  b:=r.take(4);if len(b)!=4{return nil}
  n:=int(binary.LittleEndian.Uint16(b))+int(binary.LittleEndian.Uint16(b[2:])&0x7fff)
  if r.format<3{n++}
  for i:=0;i<n&&!r.bad;i++{r.name()};return nil
 case 24:
  switch r.u32(){case 0:case 1:r.str();r.str();case 2,3:r.u32();default:r.bad=true};return nil
 case 26:
  n:=r.count(200000,true);out:=map[string]any{}
  for i:=0;i<n&&!r.bad;i++{k:=r.variant(depth+1);v:=r.variant(depth+1);if key,ok:=k.(string);ok{if _,dup:=out[key];dup{r.bad=true;return nil};out[key]=v}}
  return out
 case 30:
  n:=r.count(200000,true);if n>r.budget{r.bad=true;return nil}
  out:=make([]any,n);for i:=range out{out[i]=r.variant(depth+1);if r.bad{return nil}};return out
 case 34:
  n:=r.count(200000,false);out:=make([]string,n);for i:=range out{out[i]=r.str();if r.bad{return nil}};return out
 case 32:
  n:=r.count(uint32(godotPrepareFileLimit/4),false);b:=r.take(n*4);if r.bad{return nil}
  out:=make([]int,n);for i:=range out{out[i]=int(int32(binary.LittleEndian.Uint32(b[i*4:]))) };return out
 }
 sizes:=map[uint32]int{4:4,10:8,11:16,12:12,13:16,14:16,15:24,16:36,17:48,18:24,20:16,23:4,41:8,45:8,46:16,47:12,50:16,51:16,52:64}
 if n,ok:=sizes[kind];ok{r.take(n);return nil}
 widths:=map[uint32]int{31:1,33:4,35:12,36:16,37:8,48:8,49:8,53:16}
 if w,ok:=widths[kind];ok{n:=r.count(uint32(godotPrepareFileLimit/w),false)*w;r.take(n);if kind==31{r.take((-n)&3)};return nil}
 // Images/unknown Variant layouts must not be guessed.
 r.bad=true;return nil
}
func godotDisplayField(name string)bool{
 switch strings.ToLower(name){
 case "text","texts","dialog","dialogs","dialogue","dialogues","line","lines","message","messages","caption","captions","choice","choices","description","title","prompt","content","body","narration","subtitle","subtitles","tutorial","tooltip","tooltip_text","hint","bbcode","bbcode_text","english_text","text_en","english_description","description_en","japanese_text","text_ja","japanese_description","description_ja","choice_text","option_text","button_text","answer_text","reply_text","display_text","menu_text","label_text","dialogue_text","quest_description","skill_description","answers","replies","buttons","choice_label","option_label":return true
 }
 return (strings.HasPrefix(name,"popup/item_")||strings.HasPrefix(name,"item_")||strings.HasPrefix(name,"tab_"))&&(strings.HasSuffix(name,"/text")||strings.HasPrefix(name,"tab_")&&strings.HasSuffix(name,"/title"))
}
func godotDisplayValues(v any,depth int,out *[]string){
 if depth>32||len(*out)>=godotPrepareLimit{return}
 switch x:=v.(type){
 case string:if x!=""{*out=append(*out,x)}
 case []string:for _,value:=range x{godotDisplayValues(value,depth+1,out);if len(*out)>=godotPrepareLimit{break}}
 case []any:for _,value:=range x{godotDisplayValues(value,depth+1,out);if len(*out)>=godotPrepareLimit{break}}
 case map[string]any:
  // Deterministic iteration is unnecessary for dictionary internals, but
  // property names must be explicit display fields rather than identifiers.
  // Keep ordering stable for repeated installation/initial preparation.
  keys:=make([]string,0,len(x));for k:=range x{if godotDisplayField(k){keys=append(keys,k)}}
  sort.Strings(keys);for _,k:=range keys{godotDisplayValues(x[k],depth+1,out)}
 }
}
func godotPackedSceneDisplay(v any,out *[]string)bool{
 d,ok:=v.(map[string]any);if !ok{return false}
 names,a:=d["names"].([]string);values,b:=d["variants"].([]any);nodes,c:=d["nodes"].([]int);count,e:=d["node_count"].(int)
 if !a||!b||!c||!e||count<0||count>len(nodes)/7||count>100000{return false}
 i:=0
 for node:=0;node<count;node++{
  if len(nodes)-i<6{return false}
  props:=nodes[i+5];i+=6
  if props<0||props>(len(nodes)-i)/2{return false}
  for j:=0;j<props;j++{
   name,idx:=nodes[i],nodes[i+1];i+=2
   if idx<0||idx>=len(values){return false}
   if name>=0&&name<len(names)&&godotDisplayField(names[name]){godotDisplayValues(values[idx],0,out)}
  }
  if i>=len(nodes){return false};groups:=nodes[i];i++
  if groups<0||groups>len(nodes)-i{return false};i+=groups
 }
 return i==len(nodes)
}
func godotReadBinaryDisplay(raw []byte)([]string,bool){
 if len(raw)<100||len(raw)>godotPrepareFileLimit{return nil,false}
 r:=godotBinaryTextReader{godotLocaleReader:godotLocaleReader{raw:raw},budget:200000}
 if string(r.take(4))!="RSRC"||r.u32()!=0||r.u32()!=0{return nil,false}
 major,minor,format:=r.u32(),r.u32(),r.u32();r.major=major;r.format=format
 valid:=false;switch major{case 1:valid=minor<=1&&format==0;case 2:valid=minor<=1&&format==1;case 3:valid=minor<=6&&format>=1&&format<=3;case 4:valid=minor<=7&&format>=4&&format<=6}
 if !valid{return nil,false}
 rootClass:=r.str();if rootClass==""||r.u64()!=0{return nil,false}
 var flags uint32
 if major==4{
  flags=r.u32();if flags&^uint32(11)!=0{return nil,false}
  r.u64();if flags&8!=0{r.str()};r.take(44)
 }else{r.take(56)}
 n:=r.count(200000,false);r.names=make([]string,n)
 for i:=range r.names{r.names[i]=r.str();if r.bad{return nil,false}}
 ext:=r.count(200000,false)
 for i:=0;i<ext&&!r.bad;i++{r.str();r.str();if major==4&&flags&2!=0{r.u64()}}
 count:=r.count(200000,false);if r.bad||count==0{return nil,false}
 offsets:=make([]uint64,count)
 for i:=range offsets{r.str();offsets[i]=r.u64();if r.bad||offsets[i]>=uint64(len(raw)){return nil,false}}
 out:=[]string{}
 for i,offset:=range offsets{
  if r.bad||uint64(r.pos)!=offset{return nil,false}
  class:=r.str();if class==""||i==len(offsets)-1&&class!=rootClass{return nil,false}
  n:=r.count(200000,false)
  for j:=0;j<n&&!r.bad;j++{
   name:=r.name();v:=r.variant(0);if r.bad{return nil,false}
   if class=="PackedScene"&&name=="_bundled"{if !godotPackedSceneDisplay(v,&out){return nil,false}}else if class!="GDScript"&&class!="CSharpScript"&&class!="Script"&&godotDisplayField(name){godotDisplayValues(v,0,&out)}
  }
 }
 if string(r.take(4))!="RSRC"||r.bad||r.pos!=len(raw){return nil,false}
 return out,true
}
