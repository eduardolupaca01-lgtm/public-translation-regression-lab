package main

import (
 "bytes"
 "crypto/sha256"
 "encoding/binary"
 "encoding/hex"
 "errors"
 "os"
 "sort"
 "strings"
)

const profile="mages-sc3-native-v1"
const maxSource=16384
const englishSHA="1cc9ecf37b5dd0d6607d396336ab58370a15f57b58b7574a5e78149ee6db1ec1"
const cozSHA="574d8fad95f586ae79f7bb2a010cf4b7528f442b3fa401cbfb58a5c18b7a0788"
const baseSHA="c80d5e67ad8d4c899c7b39b29d67f6d8f251a9618b6af73105982559baf195a5"
func key(s string)string{h:=sha256.Sum256([]byte(s));return hex.EncodeToString(h[:])}
type token struct{kind byte; raw []byte}
func tokenize(b []byte)([]token,int,bool){
 var out []token
 for p:=0;p<len(b)&&p<maxSource;{
  start:=p;c:=b[p];p++
  if c==255{return out,p,true}
  kind:=c
  switch {
  case c>=128:
   if p>=len(b)||int(c-128)*256+int(b[p])>=2895{return nil,0,false}
   p++;kind=128
  case c==12||c==17||c==18||c==19:p+=2
  case c==4||c==21:
   for p<len(b)&&b[p]!=0{q:=b[p];if q&128!=0{p+=2+int((q>>5)&3)}else{p+=2}}
   p++
  case c==0||c==1||c==2||c==3||c==5||c==8||c==9||c==10||c==11||c==14||c==15||c==24||c==25||c==26||c==30||c==31:
  default:return nil,0,false
  }
  if p>len(b)||p>maxSource{return nil,0,false}
  out=append(out,token{kind,b[start:p]})
 }
 return nil,0,false
}
// Skeleton includes all commands, their payloads and exact speaker bytes.
// Glyph groups outside the speaker can change length, but not cross commands.
func skeleton(ts []token)[]byte{
 var out []byte; speaker,run:=false,false
 for _,t:=range ts{
  if t.kind==128&&!speaker{
   if !run{out=append(out,128);run=true};continue
  }
  run=false;out=append(out,t.raw...)
  if t.kind==1{speaker=true};if t.kind==2{speaker=false}
 }
 return out
}
func validTarget(src,dst []byte)bool{
 if len(dst)<2||len(dst)>maxSource||len(dst)>len(src)*4+64{return false}
 a,n,ok:=tokenize(src);if !ok||n!=len(src){return false}
 b,m,ok:=tokenize(dst);return ok&&m==len(dst)&&bytes.Equal(skeleton(a),skeleton(b))
}
type record struct{raw []byte; id string}
type catalog map[uint32][]record
func loadCatalog(path string)(catalog,error){
 st,e:=os.Lstat(path)
 if e!=nil||!st.Mode().IsRegular()||st.Size()>32<<20{return nil,errors.New("IA_MAGES_MPK_INVALIDO")}
 b,e:=os.ReadFile(path);if e!=nil||key(string(b))!=englishSHA{return nil,errors.New("IA_MAGES_MPK_CAMBIADO")}
 return parseCatalog(b)
}
func parseCatalog(b []byte)(catalog,error){
 bad:=errors.New("IA_MAGES_SC3_INVALIDO")
 if len(b)<64||string(b[:4])!="MPK\x00"||binary.LittleEndian.Uint32(b[4:])!=0x20000{return nil,bad}
 count:=int(binary.LittleEndian.Uint32(b[8:]));if count<1||count>1024||64+256*count>len(b){return nil,bad}
 type span struct{a,z uint64};var spans []span;out:=catalog{}
 for i:=0;i<count;i++{
  r:=b[64+256*i:64+256*(i+1)];fid:=binary.LittleEndian.Uint32(r[4:]);off:=binary.LittleEndian.Uint64(r[8:]);n:=binary.LittleEndian.Uint64(r[16:])
  if fid!=uint32(i)||binary.LittleEndian.Uint32(r)!=0||n!=binary.LittleEndian.Uint64(r[24:])||off<uint64(64+256*count)||off%2048!=0||off>uint64(len(b))||n>uint64(len(b))-off||n<12{return nil,bad}
  spans=append(spans,span{off,off+n})
  name:=string(bytes.TrimRight(r[32:],"\x00")); if !strings.HasSuffix(name,".SCX"){return nil,bad}
  if !strings.HasPrefix(name,"SG")&&name!="_TIPS.SCX"&&name!="_MAIL.SCX"&&name!="_ATCH.SCX"{continue}
  s:=b[off:off+n];if string(s[:4])!="SC3\x00"{return nil,bad}
  a,z:=int(binary.LittleEndian.Uint32(s[4:])),int(binary.LittleEndian.Uint32(s[8:]));if a<12||z<a||z>len(s)||(z-a)%4!=0{return nil,bad}
  ptr:=make([]int,(z-a)/4);unique:=map[int]bool{len(s):true}
  for j:=range ptr{p:=int(binary.LittleEndian.Uint32(s[a+j*4:]));if p<z||p>=len(s){return nil,bad};ptr[j]=p;unique[p]=true}
  order:=make([]int,0,len(unique));for p:=range unique{order=append(order,p)};sort.Ints(order)
  ends:=map[int]int{};for j:=0;j+1<len(order);j++{ends[order[j]]=order[j+1]}
  recs:=make([]record,len(ptr))
  for j,p:=range ptr{
   data:=s[p:ends[p]];ts,used,ok:=tokenize(data);if !ok{return nil,bad}
   speaker,lexical,dialog:=false,false,false
   for _,t:=range ts{
    if t.kind==1{speaker=true};if t.kind==2{speaker=false};if t.kind==3{dialog=true}
    if t.kind==128&&!speaker{idx:=int(t.raw[0]-128)*256+int(t.raw[1]);if idx>=11&&idx<=62||idx>=138&&idx<=189{lexical=true}}
   }
   if lexical&&(!strings.HasPrefix(name,"SG")||dialog){raw:=data[:used];recs[j]=record{raw,key(string(raw))}}
  }
  out[fid]=recs
 }
 sort.Slice(spans,func(i,j int)bool{return spans[i].a<spans[j].a})
 for i:=1;i<len(spans);i++{if spans[i-1].z>spans[i].a{return nil,bad}}
 return out,nil
}
