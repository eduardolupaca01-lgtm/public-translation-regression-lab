package main

import (
 "bytes"
 "encoding/binary"
)
const dialogueSlot=uintptr(0x64a430)
const dialogueVtable=uint32(0x554b4c)
const dialogueConstructor=uintptr(0x468d30)
var constructorSignature=[]byte{0x6a,0xff,0x68,0x00,0x76,0x53,0x00,0x64,0xa1,0x00,0x00,0x00,0x00,0x50,0x51,0x53}
type memoryReader func(uintptr,int)([]byte,bool)
type dialogue struct{raw []byte;object uint32}
func read32(read memoryReader, addr uintptr)(uint32,bool){
 b,ok:=read(addr,4);if !ok||len(b)!=4{return 0,false};return binary.LittleEndian.Uint32(b),true
}
func attached(read memoryReader)bool{
 b,ok:=read(dialogueConstructor,len(constructorSignature));return ok&&bytes.Equal(b,constructorSignature)
}
func currentDialogue(read memoryReader)(dialogue,bool){
 ptr,ok:=read32(read,dialogueSlot)
 if !ok||ptr<0x10000||ptr>0xfffff000{return dialogue{},false}
 addr:=uintptr(ptr);b,ok:=read(addr,0x138)
 if !ok||len(b)!=0x138||binary.LittleEndian.Uint32(b)!=dialogueVtable{return dialogue{},false}
 state:=binary.LittleEndian.Uint32(b[0x90:])
 if state>9||state==0||state==6{return dialogue{},false}
 size,cap:=binary.LittleEndian.Uint32(b[0x130:]),binary.LittleEndian.Uint32(b[0x134:])
 if size==0||size>2048||cap<size||cap>1<<20||cap<15{return dialogue{},false}
 var raw []byte
 if cap==15{raw=append([]byte(nil),b[0x120:0x120+size]...)}else{
  p:=binary.LittleEndian.Uint32(b[0x120:]);if p<0x10000||p>0xfffff000{return dialogue{},false}
  raw,ok=read(uintptr(p),int(size));if !ok||len(raw)!=int(size){return dialogue{},false}
 }
 if bytes.IndexByte(raw,0)>=0{return dialogue{},false}
 // Reject torn reads if the engine advances its dialog during capture.
 after,ok:=read(addr,0x138);if !ok||!bytes.Equal(b,after){return dialogue{},false}
 again,ok:=read32(read,dialogueSlot);if !ok||again!=ptr{return dialogue{},false}
 if cap>15{p:=binary.LittleEndian.Uint32(b[0x120:]);second,ok:=read(uintptr(p),int(size));if !ok||!bytes.Equal(raw,second){return dialogue{},false}}
 return dialogue{raw,ptr},true
}
