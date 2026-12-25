package main

import (
 "bytes"
 "encoding/binary"
 "io"
 "os"
 "sort"
 "strings"
)

type chimePriorityReport struct {
 Scripts int `json:"scripts_read"`
 Matched int `json:"catalog_matches"`
 Opening int `json:"opening_matches"`
 Multiline int `json:"multiline_matches"`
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
func chimePrioritize(q *chimeQueue,r io.ReaderAt,idx chimeIndex)(chimePriorityReport,error){
 var report chimePriorityReport
 items,e:=chimeItems(q.source);if e!=nil{return report,e}
 keys:=map[uint64][]int{}
 for i,it:=range items{if len(it.key)>=8&&chimeVisible(it.value){k:=binary.LittleEndian.Uint64([]byte(it.key)[:8]);keys[k]=append(keys[k],i)}}
 scripts:=append([]chimeEntry(nil),idx.entries...)
 sort.SliceStable(scripts,func(i,j int)bool{a,b:=chimeScriptRank(scripts[i].name),chimeScriptRank(scripts[j].name);if a!=b{return a<b};return scripts[i].name<scripts[j].name})
 ranks:=map[string]int{};var total int64;sequence:=0
 for _,s:=range scripts{
  if !strings.HasSuffix(s.name,".asb"){continue}
  if s.size<4||s.size>8<<20||total+s.size>64<<20{continue}
  data:=make([]byte,int(s.size));if _,e=r.ReadAt(data,s.off);e!=nil{return report,e}
  if !bytes.HasPrefix(data,[]byte("ASB\x00")){continue}
  total+=s.size;report.Scripts++
  for p:=4;p+8<=len(data);p++{
   for _,i:=range keys[binary.LittleEndian.Uint64(data[p:p+8])]{
    it:=items[i];if !bytes.HasPrefix(data[p:],[]byte(it.key)){continue}
    if _,ok:=ranks[it.value];ok{continue}
    ranks[it.value]=sequence;sequence++;report.Matched++
    if chimeScriptRank(s.name)==0||strings.HasPrefix(s.name,"event/script/scenario/rez_1_1_01"){report.Opening++}
    if strings.ContainsAny(it.value,"\r\n"){report.Multiline++}
   }
  }
 }
 // Start with real scene order. Keep the unreferenced remainder in original
 // catalogue order instead of starving long dialogue behind every UI label.
 sort.SliceStable(q.tasks,func(i,j int)bool{
  a,oka:=ranks[q.tasks[i].Text];b,okb:=ranks[q.tasks[j].Text]
  if oka!=okb{return oka};if oka{return a<b};return q.tasks[i].ID<q.tasks[j].ID
 })
 return report,nil
}
func chimePrioritizeArchive(q *chimeQueue,path string)(chimePriorityReport,error){
 f,e:=os.Open(path);if e!=nil{return chimePriorityReport{},e};defer f.Close()
 st,e:=f.Stat();if e!=nil{return chimePriorityReport{},e}
 idx,e:=chimeReadIndex(f,st.Size());if e!=nil{return chimePriorityReport{},e}
 return chimePrioritize(q,f,idx)
}
