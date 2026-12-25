package main
import("bytes";"encoding/binary";"testing")
func TestChimeScenePriorityAndPrivateSlots(t *testing.T){
 src:=probeNeutralMO(binary.LittleEndian)
 // Append one long key and point the last descriptor at it. The sorted
 // keys remain a,b,c,d,zz..., and the parser accepts disjoint fixture data.
 at:=len(src);key:="zz_scene_key";src=append(src,[]byte(key)...);src=append(src,0)
 binary.LittleEndian.PutUint32(src[28+5*8:],uint32(len(key)));binary.LittleEndian.PutUint32(src[28+5*8+4:],uint32(at))
 q,e:=chimeQueueFromMO(src);if e!=nil{t.Fatal(e)}
 {
  data:=append([]byte("ASB\x00"),[]byte(key)...)
  r,e:=chimePrioritize(q,bytes.NewReader(data),chimeIndex{entries:[]chimeEntry{{"event/script/scenario/rez_1_1_01_a0.asb",0,int64(len(data))}}})
  if e!=nil||r.Scripts!=1||r.Matched!=1||r.Opening!=1||q.tasks[0].Text!="A name"{t.Fatal(r,e)}
 }
 p,slots,changed,e:=chimeReservedPack(src,map[string]string{"A name":"Un nombre"})
 if e!=nil||len(p)==0||len(slots)==0||changed!=1{t.Fatal(len(p),len(slots),changed,e)}
 for _,s:=range slots{b:=s.bytes(s.Initial);if bytes.IndexByte(b,0)!=len(s.Initial)||!bytes.HasSuffix(b,append([]byte(s.Marker),0)){t.Fatal("slot")};if s.bytes(string(make([]byte,s.Size)))!=nil{t.Fatal("invalid target")}}
 t.Log("CHIME21_SCENE_PRIORITY_AND_RESERVED_SINGULAR_MO")
}
