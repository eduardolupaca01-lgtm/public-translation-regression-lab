package main

import("bytes";"strings")

// Exact ordinary (non-plural) catalogue entries only. The inspected native
// gettext wrapper constructs the displayed string up to the first NUL.
// Reserve a private, bounded suffix; this never changes keys or original CFSI.
type chimeSlot struct{ID int; Key,Source,Initial string; Size int; Marker string}
func (s chimeSlot) bytes(target string)[]byte{
 if len(target)>=s.Size-len(s.Marker)||strings.ContainsRune(target,0){return nil}
 b:=make([]byte,s.Size+1);copy(b,target);copy(b[s.Size-len(s.Marker):],s.Marker);return b
}
func chimeReservedPack(source []byte,targets map[string]string)([]byte,[]chimeSlot,int,error){
 items,e:=chimeItems(source);if e!=nil{return nil,nil,0,e}
 // Any real plural catalogue is not the verified singular-only profile.
 for _,it:=range items{if strings.ContainsRune(it.key,0)||strings.ContainsRune(it.value,0){return nil,nil,0,chimeErr("LIVE_PLURAL_PROFILE")}}
 padded:=map[string]string{};var slots []chimeSlot;changed:=0
 for i,it:=range items{
  if i==0||!chimeVisible(it.value){continue}
  dst:=it.value;if t,ok:=targets[it.value];ok{if !chimeValidTarget(it.value,t){return nil,nil,0,chimeErr("FULL_TARGET_INVALID")};dst=t}
  if dst!=it.value{changed++}
  if len(it.value)>8192||len(dst)>8192{padded[it.value]=dst;continue}
  marker:="IA_CHIME_V06_SLOT_"+chimeSHA([]byte(it.value))[:24]
  n:=max(256,max(len(it.value)*4,len(dst)+64)+len(marker))
  if n>32768{padded[it.value]=dst;continue}
  s:=chimeSlot{i,it.key,it.value,dst,n,marker};b:=s.bytes(dst);if b==nil{return nil,nil,0,chimeErr("LIVE_SLOT_SIZE")}
  padded[it.value]=string(b[:len(b)-1]);slots=append(slots,s)
 }
 mo,_,e:=chimeOrderedTargets(source,padded,false);if e!=nil{return nil,nil,0,e}
 check,e:=chimeItems(mo);if e!=nil{return nil,nil,0,e}
 for _,s:=range slots{b:=s.bytes(s.Initial);if check[s.ID].key!=s.Key||!bytes.Equal([]byte(check[s.ID].value),b[:len(b)-1]){return nil,nil,0,chimeErr("LIVE_SLOT_VERIFY")}}
 p,e:=chimeProbeMakeArchive(mo);return p,slots,changed,e
}
