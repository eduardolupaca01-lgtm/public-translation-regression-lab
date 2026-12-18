//go:build windows && amd64

package main

import "bytes"

// The three verified menu paths share the same literal-selection parser.
// Break *after* it writes NUL and increments EBX, before the display
// label is copied or converted. The script cursor, branch metadata and
// selection index never change. This works for both the main selection
// handler and the separate window constructor used by some titles.
const choiceRVA uint32=0x1265d5
const choiceCountReturn uint32=0x126748
const choiceBuildReturn uint32=0x1267d3
type choiceEdit struct{
 id string
 addr uint32
 before []byte
}
func(d *debugger) verifyChoices()bool{
 if !d.verify(){return false}
 checks:=[]struct{r uint32;b []byte}{
  // Native scratch buffer allocation, NUL and length, then line marker.
  {0x1262c0,[]byte{0x55,0x8b,0xec,0x83,0xec,0x34,0x53,0x56,0x8b,0xf2}},
  {0x12645a,[]byte{0x68,0x00,0x10,0x00,0x00,0x8d,0x55,0xf0}},
  {0x12647a,[]byte{0xe8,0xe1,0x04,0xfb,0xff,0x8b,0x7d,0xf0}},
  {0x1265cb,[]byte{0x8b,0x45,0x18,0x43,0x8b,0x55,0xf4,0xc6,0x07,0}},
  {choiceRVA,[]byte{0x0f,0xb7,0x4e,0x01,0x83,0xc6,0x03,0x89,0x08,0x83,0xfb,0x01}},
  {0x126606,[]byte{0x80,0x7d,0x24,0x00,0x74,0x7c,0x8b,0x4d,0xd0}},
  {0x12663d,[]byte{0x80,0x7d,0x20,0x00,0x8d,0x78,0x24,0x8d,0x48,0x20,0x8b,0xd7,0x74,0x1e}},
  // Native copy/convert owns its actual label allocation and length.
  {0x12664b,[]byte{0xff,0x75,0xf0,0xe8,0x6d,0x58,0xfc,0xff}},
  {0x12666e,[]byte{0x53,0xe8,0xec,0x02,0xfb,0xff,0x8b,0x0f,0x8b,0x55,0xf0,0x53}},
  {0x126685,[]byte{0x89,0x59,0x28,0x8b,0x4d,0x08,0x8d,0x55,0xf0,0x89,0x31}},
  // Two passes: count only, then create records. The build pass pushes 1.
  {0x126726,[]byte{0x6a,0x00,0xff,0x75,0x1c}},
  {0x126743,[]byte{0xe8,0x78,0xfb,0xff,0xff}},
  {0x1267b3,[]byte{0x6a,0x01,0xff,0x75,0x1c}},
  {0x1267ce,[]byte{0xe8,0xed,0xfa,0xff,0xff}},
  // Three separate callers of the shared select-group parser.
  {0x61f33,[]byte{0xe8,0x78,0x47,0x0c,0x00}},
  {0x1273ac,[]byte{0xe8,0xff,0xf2,0xff,0xff}},
  {0x127575,[]byte{0xe8,0x36,0xf1,0xff,0xff}},
 }
 for _,v:=range checks{if !bytes.Equal(d.read(d.base+v.r,len(v.b)),v.b){return false}}
 return true
}
func(d *debugger) choiceEnter(c *wowContext)(choiceEdit,bool){
 d.status.ChoiceHits++
 var no choiceEdit
 skip:=func(why string)(choiceEdit,bool){d.status.ChoiceGuards++;d.status.ChoiceLastGuard=why;return no,false}
 if d.disabled||!d.status.ChoiceVerified||c.Ebp<0x10034||c.Ebp>0xffffffd8{return skip("frame")}
 // One contiguous read covers the verified parser's local variables
 // and arguments. The first pass must remain entirely read-only.
 frame:=d.read(c.Ebp-0x34,0x5c)
 if len(frame)!=0x5c{return skip("frame")}
 ret:=u32(frame,0x38)
 build:=u32(frame,0x58)
 if ret==d.base+choiceCountReturn&&build==0{d.status.ChoiceCountPass++;return no,false}
 if ret!=d.base+choiceBuildReturn||build!=1{return skip("caller")}
 parent:=u32(frame,0x34)
 if parent<=c.Ebp||parent>0xfffffff0{return skip("parent-frame")}
 caller:=d.read(parent+4,12)
 if len(caller)!=12{return skip("parent-frame")}
 switch u32(caller,0){
 case d.base+0x61f38:d.status.ChoiceMenuWindow++
 case d.base+0x1273b1:d.status.ChoiceMenuMain++
 case d.base+0x12757a:d.status.ChoiceMenuOther++
 default:return skip("parent-caller")
 }
 // [EBP-10] is the temporary buffer, [-18] capacity, [-20]
 // native allocation handle. EDI still points to its last written NUL.
 addr:=u32(frame,0x24);capacity:=u32(frame,0x1c)
 if addr<0x10000||capacity<0x1000||capacity>0x100000||capacity%0x1000!=0||u32(frame,0x14)==0||
  c.Ebx<2||c.Ebx>maxSource+1||c.Edi<addr||c.Edi-addr!=c.Ebx-1||
  u32(frame,0x30)!=c.Esi||u32(frame,0x4c)!=c.Eax||u32(frame,0x28)!=c.Edx||
  u32(frame,4)!=u32(caller,8)||d.privateSpan(addr)<int(c.Ebx){return skip("buffer")}
 raw:=d.read(addr,int(c.Ebx))
 if !choiceSource(raw){return skip("literal")}
 // Reconstruct only the original literal. Verify its exact bytecode
 // spelling immediately before the current line marker; dynamic print
 // expressions, controls and unrecognised sources remain untouched.
 quoted:=choiceLiteral(raw)
 if len(quoted)==0||c.Esi<uint32(len(quoted))+0x10000{return skip("source-literal")}
 original:=append(append([]byte{},quoted...),0x0a)
 if !bytes.Equal(d.read(c.Esi-uint32(len(quoted)),len(original)),original){return skip("source-literal")}
 id:=choiceKey(raw[:len(raw)-1])
 if d.catalog!=nil&&!d.catalog[id]{d.status.ChoiceUnknown++;return no,false}
 v,ok:=d.findResult(id,true);if !ok{return no,false}
 body,ok:=decodeBody(v)
 if !ok||!choiceTarget(body)||v.Hex!=""||bytes.Equal(body,raw[:len(raw)-1]){d.rejectText(id);return no,false}
 // Native buffer is at least 4 KiB. Source/target length <=1025 incl
 // NUL. The native parser computes all further sizing from EBX or its
 // own converter. No external allocation or extra return hook needed.
 n:=max(len(raw),len(body)+1)
 if uint32(n)>capacity||d.privateSpan(addr)<n{d.choiceFallback(id);return no,false}
 before:=d.read(addr,n)
 if len(before)!=n||!bytes.Equal(before[:len(raw)],raw){d.choiceFallback(id);return no,false}
 target:=make([]byte,n);copy(target,body)
 if !d.write(addr,target){
  if !d.write(addr,before){d.status.Failed++;d.disabled=true}
  d.choiceFallback(id);return no,false
 }
 c.Ebx=uint32(len(body)+1)
 return choiceEdit{id:id,addr:addr,before:before},true
}
func(d *debugger) rollbackChoice(p choiceEdit)bool{
 if p.id==""{return true}
 return d.write(p.addr,p.before)
}
func(d *debugger) choiceFallback(id string){
 if d.choiceFailed==nil{d.choiceFailed=map[string]bool{}}
 if !d.choiceFailed[id]{d.choiceFailed[id]=true;d.status.ChoiceFallback++}
}
