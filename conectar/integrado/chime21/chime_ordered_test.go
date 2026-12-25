package main
import("bytes";"encoding/binary";"testing")
func TestChimeNativeRejectsAppendOnlyAndAcceptsOrdered(t *testing.T){
 for _,order:=range []binary.ByteOrder{binary.LittleEndian,binary.BigEndian}{
  source:=probeNeutralMO(order)
  if e:=chimeNativeSequentialMO(source);e!=nil{t.Fatal("STOCK",e)}
  appended,_,e:=chimeProbeMO(source);if e!=nil{t.Fatal(e)}
  if e=chimeNativeSequentialMO(appended);e==nil{t.Fatal("APPEND_WRONGLY_ACCEPTED")}
  fixed,n,e:=chimeOrderedMO(source);if e!=nil||n!=3{t.Fatal(n,e)}
  if e=chimeNativeSequentialMO(fixed);e!=nil{t.Fatal("NATIVE_LAYOUT",e)}
  if probeValue(fixed,1,order)!="Opciones"||probeValue(fixed,2,order)!="Guardar"||probeValue(fixed,3,order)!="Menú IA"||probeValue(fixed,4,order)!="Keep %d\n%s"||probeValue(fixed,5,order)!="A name"{t.Fatal("VALUES")}
  a,_:=chimeReadMO(source);b,_:=chimeReadMO(fixed);if a.KeyDigest!=b.KeyDigest{t.Fatal("KEYS")}
  hn,ho:=int(order.Uint32(source[20:24])),int(order.Uint32(source[24:28]))
  nh,no:=int(order.Uint32(fixed[20:24])),int(order.Uint32(fixed[24:28]))
  if nh!=hn||!bytes.Equal(source[ho:ho+4*hn],fixed[no:no+4*nh]){t.Fatal("HASH")}
 }
}
