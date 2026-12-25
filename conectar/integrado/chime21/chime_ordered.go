package main

// Re:ZERO's MO loader reads a single span from the first string offset to
// the last string end, then advances by each length+1 in descriptor order.
// Standard gettext allows disjoint strings; this loader does not. Validate
// both the standard MO and the native sequential layout before publication.
import (
 "bytes"
 "encoding/binary"
)

func chimeMOOrder(blob []byte)binary.ByteOrder{
 if bytes.Equal(blob[:4],[]byte{0x95,0x04,0x12,0xde}){return binary.BigEndian}
 return binary.LittleEndian
}
func chimeNativeSequentialMO(blob []byte)error{
 if _,e:=chimeReadMO(blob);e!=nil{return e}
 order:=chimeMOOrder(blob)
 n:=int(order.Uint32(blob[8:12]))
 for _,t:=range []int{int(order.Uint32(blob[12:16])),int(order.Uint32(blob[16:20]))}{
  pos:=int(order.Uint32(blob[t+4:t+8]))
  for i:=0;i<n;i++{
   p:=t+8*i;l,off:=int(order.Uint32(blob[p:p+4])),int(order.Uint32(blob[p+4:p+8]))
   if off!=pos||pos+l>=len(blob)||blob[pos+l]!=0{return chimeErr("MO_NATIVE_NONCONTIGUOUS")}
   pos+=l+1
  }
 }
 return nil
}
func chimeOrderedMO(blob []byte)([]byte,int,error){return chimeOrderedTargets(blob,chimeProbeLabels,true)}
func chimeOrderedTargets(blob []byte,targets map[string]string,requireChanged bool)([]byte,int,error){
 before,e:=chimeReadMO(blob);if e!=nil{return nil,0,e}
 order:=chimeMOOrder(blob)
 n,ko,vo,hn,ho:=int(order.Uint32(blob[8:12])),int(order.Uint32(blob[12:16])),int(order.Uint32(blob[16:20])),int(order.Uint32(blob[20:24])),int(order.Uint32(blob[24:28]))
 kt,vt:=28,28+8*n
 ht:=vt+8*n
 if int64(ht)+4*int64(hn)>chimeMaxCatalog{return nil,0,chimeErr("ORDERED_TABLE_LIMIT")}
 out:=make([]byte,ht+4*hn)
 hashOffset:=0;if hn>0{hashOffset=ht;copy(out[ht:],blob[ho:ho+4*hn])}
 for i,v:=range []uint32{0x950412de,0,uint32(n),uint32(kt),uint32(vt),uint32(hn),uint32(hashOffset)}{order.PutUint32(out[4*i:4*i+4],v)}
 changed:=0
 for _,pair:=range [][2]int{{ko,kt},{vo,vt}}{
  for i:=0;i<n;i++{
   p:=pair[0]+8*i;l,off:=int(order.Uint32(blob[p:p+4])),int(order.Uint32(blob[p+4:p+8]))
   value:=blob[off:off+l]
   if pair[0]==vo&&i>0{
    if target,ok:=targets[string(value)];ok&&target!=string(value){value=[]byte(target);changed++}
   }
   if int64(len(out))+int64(len(value))+1>chimeMaxCatalog{return nil,0,chimeErr("ORDERED_MO_LIMIT")}
   p=pair[1]+8*i
   order.PutUint32(out[p:p+4],uint32(len(value)));order.PutUint32(out[p+4:p+8],uint32(len(out)))
   out=append(out,value...);out=append(out,0)
  }
 }
 if changed==0&&requireChanged{return nil,0,chimeErr("ORDERED_NO_LABELS")}
 after,e:=chimeReadMO(out);if e!=nil||after.KeyDigest!=before.KeyDigest||after.Keys!=before.Keys{return nil,0,chimeErr("ORDERED_REVERIFY")}
 if e=chimeNativeSequentialMO(out);e!=nil{return nil,0,e}
 // Verify every value, including unmodified values and the header.
 read:=func(b []byte,t,i int)[]byte{p:=t+8*i;l,off:=int(order.Uint32(b[p:p+4])),int(order.Uint32(b[p+4:p+8]));return b[off:off+l]}
 for i:=0;i<n;i++{
  expect:=read(blob,vo,i)
  if i!=0{if target,ok:=targets[string(expect)];ok{expect=[]byte(target)}}
  if !bytes.Equal(expect,read(out,vt,i)){return nil,0,chimeErr("ORDERED_VALUE_VERIFY")}
 }
 return out,changed,nil
}
