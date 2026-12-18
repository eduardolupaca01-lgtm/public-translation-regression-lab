//go:build windows && amd64
package main

import("bytes";"encoding/binary";"unsafe")

// This exact English HD interpreter has an existing temporary string path:
// [object+0x28] movable allocation handle, [+0x2c] locked buffer,
// [+0x30] temporary text cursor. The script PC [+0x20] stays in Seen.
// The engine normally uses these fields for variable-length name expansion.
// Use its own allocator and normal cleanup, never an external allocation
// masquerading as a game allocation. No executable code is changed.
const allocRVA uint32=0xd6960
const freeRVA uint32=0xd6c40
const allocTagRVA uint32=0x21e950
const postTextRVA uint32=0xe9fa5

type expansion struct{
 original wowContext
 id string
 raw,body,tail []byte
 frameAddr uint32
 frameOld []byte
 cleaning bool
}
func(d *debugger) verifyExpansion()bool{
 if !d.verify(){return false}
 checks:=[]struct{r uint32;b []byte}{
  {0xe99a1,[]byte{0x8d,0x77,0x20}},
  {0xe9caa,[]byte{0x83,0x7f,0x28,0,0x74,0x15}},
  {0xe9720,[]byte{0x80,0x38,0,0x75,0x16,0x8d,0x56,0x2c,0x8d,0x4e,0x28,0xe8,0x10,0xd5,0xfe,0xff}},
  {0xe9730,[]byte{0xc7,0x46,0x30,0,0,0,0}},
  {0xebde4,[]byte{0x8d,0x46,1,0x50,0xe8,0x73,0xab,0xfe,0xff}},
  {allocRVA,[]byte{0x55,0x8b,0xec,0x51}},
  {0xd696b,[]byte{0x53,0x56,0x57,0x89,0x55,0xfc,0x8b,0xd9}},
  {freeRVA,[]byte{0x56,0x8b,0xf1,0x57,0x8b,0xfa,0x83,0x3e,0}},
  {postTextRVA,[]byte{0x8b,0x5c,0x24,0x0c}},
 }
 for _,v:=range checks{if !bytes.Equal(d.read(d.base+v.r,len(v.b)),v.b){return false}}
 return true
}
func getFullContext(h uintptr)(wowContext,bool){
 c:=wowContext{Flags:0x1003f}
 ok,_,_:=kernel32.NewProc("Wow64GetThreadContext").Call(h,uintptr(unsafe.Pointer(&c)))
 return c,ok!=0
}
func u32(b []byte,i int)uint32{return binary.LittleEndian.Uint32(b[i:])}
func put32(b []byte,i int,v uint32){binary.LittleEndian.PutUint32(b[i:],v)}
func(d *debugger) sameScript(e expansion)bool{
 return bytes.Equal(d.read(e.original.Edx,len(e.raw)+len(suffix)),append(append([]byte{},e.raw...),e.tail...))
}
func(d *debugger) validInterpreter(obj uint32)bool{
 if obj<d.base{return false}
 rva:=obj-d.base
 if rva!=0x576f90{return false} // exact object passed to 0x4e9930 by the two verified call sites
 var m memoryInfo
 addr:=uintptr(obj+0x20)
 n,_,_:=kernel32.NewProc("VirtualQueryEx").Call(d.handle,addr,uintptr(unsafe.Pointer(&m)),unsafe.Sizeof(m))
 return n==unsafe.Sizeof(m)&&m.State==0x1000&&m.Type==0x1000000&&m.AllocationBase==uintptr(d.base)&&(m.Protect==4||m.Protect==8)&&addr>=m.Base&&addr-m.Base+20<=m.RegionSize
}
func(d *debugger) beginExpansion(tid uint32,h uintptr,c *wowContext,id string,raw,body,tail []byte)bool{
 if !d.status.ExpansionVerified||d.expansionDisabled||!validText(body)||!knownTail(tail)||c.Edi>0xffffffc8||c.Esi!=c.Edi+0x20||c.Esp<0x1000c{return false}
 if _,ok:=d.expansions[tid];ok{return false}
 // The verified interpreter's single active object lies in the writable .data
 // section of the image. Do not permit writes to any other image address.
 if !d.validInterpreter(c.Edi){return false}
 if !bytes.Equal(d.read(d.base+0x16f174c,4),make([]byte,4)){return false}
 state:=d.read(c.Esi,20)
 if len(state)!=20||u32(state,0)!=c.Edx||!bytes.Equal(state[4:],make([]byte,16)){return false}
 full,ok:=getFullContext(h)
 if !ok||full.Eip!=c.Eip||full.Esp!=c.Esp||full.Esi!=c.Esi||full.Edi!=c.Edi||full.Edx!=c.Edx{return false}
 // The original hook serves as a verified return breakpoint. A normal
 // x86 call frame below ESP contains only return address and two args.
 addr:=full.Esp-12
 if d.privateSpan(addr)<12{return false}
 old:=d.read(addr,12);if len(old)!=12{return false}
 frame:=make([]byte,12);put32(frame,0,d.base+hookRVA);put32(frame,4,uint32(len(body)+1));put32(frame,8,d.base+allocTagRVA)
 if !d.write(addr,frame){d.write(addr,old);return false}
 e:=expansion{original:full,id:id,raw:append([]byte{},raw...),body:append([]byte{},body...),tail:append([]byte{},tail...),frameAddr:addr,frameOld:old}
 if d.expansions==nil{d.expansions=map[uint32]expansion{}}
 d.expansions[tid]=e
 full.Eip=d.base+allocRVA;full.Esp=addr;full.Ecx=full.Edi+0x28;full.Edx=full.Edi+0x2c
 full.EFlags|=0x10000;full.DR6&^=1;*c=full
 return true
}
// Recover the original interpreter context and all saved x86 registers.
// A successful expansion continues at the normal common post-text path.
func(d *debugger) resumeExpansion(e expansion,expanded bool)wowContext{
 c:=e.original
 if expanded{c.Eip=d.base+postTextRVA}
 c.EFlags|=0x10000;c.DR6&^=1
 return c
}
func(d *debugger) expansionReturn(tid uint32,c *wowContext)(bool,bool){
 e,ok:=d.expansions[tid];if !ok{return false,false}
 expect:=e.original.Esp-8
 if e.cleaning{expect=e.original.Esp}
 if c.Esp!=expect{return false,false} // not our native routine's return
 delete(d.expansions,tid)
 state:=d.read(e.original.Esi,20)
 consistent:=len(state)==20&&u32(state,0)==e.original.Edx&&u32(state,4)==0&&u32(state,16)==0&&d.sameScript(e)
 if e.cleaning{
  d.expansionDisabled=true
  d.status.ExpansionFallback++
  // Cleanup is the same verified routine used by the engine. If a
  // partial allocation survived, clear only our intermediate fields.
  if consistent&&(u32(state,8)!=0||u32(state,12)!=0){d.write(e.original.Esi+8,make([]byte,12))}
  *c=d.resumeExpansion(e,false);return true,false
 }
 if consistent{
  handle,ptr:=u32(state,8),u32(state,12)
  body:=append(append([]byte{},e.body...),0)
  if handle!=0&&ptr!=0&&d.privateSpan(ptr)>=len(body)&&d.write(ptr,body){
   next:=append([]byte{},state...)
   put32(next,0,e.original.Edx+uint32(len(e.raw)))
   put32(next,16,ptr)
   // Commit PC+cursor together. The interpreter's normal expansion
   // branch draws and frees the game-allocated buffer itself.
   if d.write(e.original.Esi,next){
    *c=d.resumeExpansion(e,true)
    return true,true
   }
   // Roll back the fields before freeing the new allocation.
   d.write(e.original.Esi,state)
  }
  if handle!=0||ptr!=0{
   // Invoke the game's own free routine if validation/commit failed.
   // Never let the temporary-state branch see a null cursor with a handle.
   addr:=e.original.Esp-4
   frame:=make([]byte,4);put32(frame,0,d.base+hookRVA)
   if d.privateSpan(addr)>=4&&d.write(addr,frame){
    e.cleaning=true;d.expansions[tid]=e
    x:=e.original;x.Eip=d.base+freeRVA;x.Esp=addr;x.Ecx=x.Edi+0x28;x.Edx=x.Edi+0x2c
    x.EFlags|=0x10000;x.DR6&^=1;*c=x
    return true,false
   }
   d.write(e.original.Esi+8,make([]byte,12))
  }
 }
 d.expansionDisabled=true;d.status.ExpansionFallback++
 *c=d.resumeExpansion(e,false)
 return true,false
}
