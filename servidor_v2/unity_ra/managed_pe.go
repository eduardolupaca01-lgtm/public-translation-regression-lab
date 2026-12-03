package unityra

import (
 "bytes"
 "debug/pe"
 "encoding/binary"
)

// A native DLL with a fabricated file name is not an experimental managed plugin.
func managedPEBytes(data []byte)bool{
 f,e:=pe.NewFile(bytes.NewReader(data));if e!=nil{return false};defer f.Close()
 var d pe.DataDirectory
 switch h:=f.OptionalHeader.(type){
 case *pe.OptionalHeader32:d=h.DataDirectory[14]
 case *pe.OptionalHeader64:d=h.DataDirectory[14]
 default:return false
 }
 if d.VirtualAddress==0||d.Size<72{return false}
 read:=func(rva,n uint32)[]byte{
  for _,s:=range f.Sections{
   if rva<s.VirtualAddress{continue}
   rel:=uint64(rva-s.VirtualAddress)
   if rel+uint64(n)>uint64(s.Size){continue}
   off:=uint64(s.Offset)+rel
   if off+uint64(n)<=uint64(len(data)){return data[off:off+uint64(n)]}
  }
  return nil
 }
 clr:=read(d.VirtualAddress,72);if len(clr)!=72||binary.LittleEndian.Uint32(clr)<72{return false}
 m:=binary.LittleEndian.Uint32(clr[8:]);size:=binary.LittleEndian.Uint32(clr[12:])
 if m==0||size<16{return false}
 return bytes.Equal(read(m,4),[]byte("BSJB"))
}
