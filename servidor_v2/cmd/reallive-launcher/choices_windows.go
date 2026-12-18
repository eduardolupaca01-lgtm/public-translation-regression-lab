//go:build windows && amd64
package main

import "bytes"

// The exact verified native menu constructor allocates and copies each
// literal label into its own option object. Change only the input of that
// copy and the subsequent display length, NOT its index or branch data.
// Scratch memory contains only data and is never used as a game-owned
// allocation. It stays alive for the lifetime of the debuggee.
const choiceRVA uint32=0x61fde
const choiceLengthRVA uint32=0x62006
type choiceCopy struct{
 id string
 object,frame,oldLength,newLength uint32
 buffer []byte
}
func(d *debugger) verifyChoices()bool{
 if !d.verify(){return false}
 checks:=[]struct{r uint32;b []byte}{
  {0x61dd0,[]byte{0x55,0x8b,0xec,0x81,0xec,0x20,0x08,0,0}},
  {0x61fd3,[]byte{0x8b,0x30,0x8d,0x5a,0x0c,0x8b,0x78,0xfc,0x8d,0x4a,0x08,0x68}},
  {0x61fe3,[]byte{0x56,0x8b,0xd3,0xe8,0x75,0x49,0x07,0,0x8b,0x0b,0x8b,0xd7,0x56,0xe8,0x3b,0xfc,0x06,0}},
  {0x62004,[]byte{0x8b,0,0x89,0x42,0x10,0x8b,0x85,0x70,0xf8,0xff,0xff}},
  {0x12d9c4,[]byte{0xe8,0x07,0x44,0xf3,0xff}},
  {0xeaad2,[]byte{0xe8,0xf9,0x72,0xf7,0xff}},
  {0x1265cb,[]byte{0x8b,0x45,0x18,0x43,0x8b,0x55,0xf4,0xc6,0x07,0}},
 }
 for _,v:=range checks{if !bytes.Equal(d.read(d.base+v.r,len(v.b)),v.b){return false}}
 tag:=d.read(d.base+choiceRVA+1,4)
 return len(tag)==4&&u32(tag,0)==d.base+0x219b94
}
func(d *debugger) choiceBuffer(tid uint32)uint32{
 if p:=d.choiceScratch[tid];p!=0{return p}
 if len(d.choiceScratch)>=64{return 0}
 p,_,_:=kernel32.NewProc("VirtualAllocEx").Call(d.handle,0,4096,0x3000,4)
 if p<0x10000||p>0xfffff000{return 0}
 if d.choiceScratch==nil{d.choiceScratch=map[uint32]uint32{}}
 d.choiceScratch[tid]=uint32(p);return uint32(p)
}
func(d *debugger) choiceEnter(tid uint32,c *wowContext)(choiceCopy,bool){
 d.status.ChoiceHits++
 var no choiceCopy
 skip:=func(why string)(choiceCopy,bool){d.status.ChoiceGuards++;d.status.ChoiceLastGuard=why;return no,false}
 if d.disabled||!d.status.ChoiceVerified||c.Eax<0x10004||c.Esi<2||c.Esi>maxSource+1||c.Edx>0xffffffeb||c.Ebp<0x10000||c.Ebp>0xfffffff8||c.Ecx!=c.Edx+8||c.Ebx!=c.Edx+12{return skip("registers")}
 caller:=d.read(c.Ebp+4,4)
 if len(caller)!=4||(u32(caller,0)!=d.base+0x12d9c9&&u32(caller,0)!=d.base+0xeaad7){return skip("caller")}
 src:=d.read(c.Eax-4,8)
 if len(src)!=8||u32(src,0)!=c.Edi||u32(src,4)!=c.Esi||d.privateSpan(c.Edi)<int(c.Esi)||d.privateSpan(c.Edx+8)<12{return skip("source-memory")}
 if !bytes.Equal(d.read(c.Edx+8,8),make([]byte,8)){return skip("destination")}
 raw:=d.read(c.Edi,int(c.Esi))
 if !choiceSource(raw){return skip("literal")}
 id:=choiceKey(raw[:len(raw)-1])
 if d.catalog!=nil&&!d.catalog[id]{d.status.ChoiceUnknown++;return no,false}
 v,ok:=d.findResult(id,true);if !ok{return no,false}
 body,ok:=decodeBody(v)
 if !ok||!choiceTarget(body)||v.Hex!=""||bytes.Equal(body,raw[:len(raw)-1]){d.rejectText(id);return no,false}
 // Do not risk reading beyond an allocation even if the second breakpoint
 // cannot be delivered. Reserve at least the original size, NUL-pad.
 n:=max(len(body)+1,len(raw));p:=d.choiceBuffer(tid)
 if p==0||d.privateSpan(p)<n{d.choiceFallback(id);return no,false}
 buffer:=make([]byte,n);copy(buffer,body)
 if !d.write(p,buffer)||!bytes.Equal(d.read(c.Edi,len(raw)),raw){d.choiceFallback(id);return no,false}
 copyState:=choiceCopy{id:id,object:c.Edx,frame:c.Ebp,oldLength:c.Esi,newLength:uint32(len(body)+1),buffer:buffer}
 c.Edi=p;c.Esi=uint32(n);c.DR[1]=d.base+choiceLengthRVA
 return copyState,true
}
func(d *debugger) choiceFinish(p choiceCopy,c *wowContext)bool{
 // The game has performed both allocation and copy. Its own length field
 // is written by the very next instruction; the original record is intact.
 if c.Edx!=p.object||c.Ebp!=p.frame||c.Eax!=p.oldLength{return false}
 obj:=d.read(c.Edx+8,8)
 if len(obj)!=8||u32(obj,0)==0||d.privateSpan(u32(obj,4))<len(p.buffer)||!bytes.Equal(d.read(u32(obj,4),len(p.buffer)),p.buffer){return false}
 c.Eax=p.newLength
 return true
}
func(d *debugger) choiceFallback(id string){
 if d.choiceFailed==nil{d.choiceFailed=map[string]bool{}}
 if !d.choiceFailed[id]{d.choiceFailed[id]=true;d.status.ChoiceFallback++}
}
