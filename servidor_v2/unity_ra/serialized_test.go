package unityra

import (
 "bytes"
 "context"
 "encoding/binary"
 "path/filepath"
 "testing"
)

func serializedFixture(format uint32,order binary.ByteOrder,assetName string,payload []byte,withTree bool)[]byte{
 meta,obj:=new(bytes.Buffer),new(bytes.Buffer)
 w:=func(buf *bytes.Buffer,v any){if e:=binary.Write(buf,order,v);e!=nil{panic(e)}}
 pad:=func(buf *bytes.Buffer){for buf.Len()%4!=0{buf.WriteByte(0)}}
 w(obj,uint32(len(assetName)));obj.WriteString(assetName);pad(obj);w(obj,uint32(len(payload)));obj.Write(payload);pad(obj)
 meta.WriteString("2021.3.1f1\x00");w(meta,uint32(19));if withTree{meta.WriteByte(1)}else{meta.WriteByte(0)}
 w(meta,uint32(1));w(meta,uint32(49));meta.WriteByte(0);w(meta,int16(-1));meta.Write(make([]byte,16))
 if withTree{
  // One type-tree node, no string buffer: enough to exercise skipping.
  w(meta,uint32(1));w(meta,uint32(0));stride:=24;if format>=19{stride=32};meta.Write(make([]byte,stride))
  if format>=21{w(meta,uint32(0))}
 }
 w(meta,uint32(1));pad(meta);w(meta,int64(101));if format==22{w(meta,uint64(0))}else{w(meta,uint32(0))}
 w(meta,uint32(obj.Len()));w(meta,uint32(0))
 // No script/external/ref entries, empty user-information.
 w(meta,uint32(0));w(meta,uint32(0));if format>=20{w(meta,uint32(0))};meta.WriteByte(0)
 headSize:=20;if format==22{headSize=48}
 offset:=(headSize+meta.Len()+15)&^15;total:=offset+obj.Len()
 b:=make([]byte,total);binary.BigEndian.PutUint32(b[8:],format);if order==binary.BigEndian{b[16]=1}
 if format==22{binary.BigEndian.PutUint32(b[20:],uint32(meta.Len()));binary.BigEndian.PutUint64(b[24:],uint64(total));binary.BigEndian.PutUint64(b[32:],uint64(offset))}else{binary.BigEndian.PutUint32(b,uint32(meta.Len()));binary.BigEndian.PutUint32(b[4:],uint32(total));binary.BigEndian.PutUint32(b[12:],uint32(offset))}
 copy(b[headSize:],meta.Bytes());copy(b[offset:],obj.Bytes());return b
}
func TestRA02TextAssets(t *testing.T){
 for _,v:=range []uint32{17,18,19,20,21,22}{for _,order:=range []binary.ByteOrder{binary.LittleEndian,binary.BigEndian}{for _,tree:=range []bool{false,true}{
  b:=serializedFixture(v,order,"localization",[]byte("Key,Japanese (ja)\nstart,始める\n"),tree)
  s,e:=ReadSerializedTextAssets(bytes.NewReader(b),int64(len(b)),"resources.assets")
  if e!=nil||s.TextAssets!=1||s.Unsupported!=0||len(s.Units)!=1||s.Units[0].Text!="始める"||s.Units[0].Resource!="resources.assets/@object/101/localization.csv"{t.Fatalf("v%d %+v %v",v,s,e)}
 }}}
}
func TestRA02TextAssetBundleAndStandalone(t *testing.T){
 exe,d:=game(t,true,"2021.3.1f1",false)
 data:=serializedFixture(22,binary.LittleEndian,"ja",[]byte("{\"start\":\"始める\"}"),false)
 put(t,filepath.Join(d,"resources.assets"),data)
 put(t,filepath.Join(d,"StreamingAssets","aa","contents.bundle"),fixtureBundle("CAB-abcdef",data,7,true,true,0))
 got:=ScanResources(context.Background(),exe)
 if got.TextAssets!=2||got.Serialized!=2||len(got.Units)!=2||got.Units[0].Resource==got.Units[1].Resource{t.Fatalf("%+v",got)}
}
func TestRA02TextAssetRejects(t *testing.T){
 b:=serializedFixture(22,binary.LittleEndian,"../outside",[]byte("Key,English(en)\na,Hello\n"),false)
 r,e:=ReadSerializedTextAssets(bytes.NewReader(b),int64(len(b)),"resources.assets")
 if e!=nil||r.Unsupported!=1||len(r.Units)!=0{t.Fatalf("%+v %v",r,e)}
 b=serializedFixture(22,binary.LittleEndian,"configuration",[]byte("{\"password\":\"secret\"}"),false)
 r,e=ReadSerializedTextAssets(bytes.NewReader(b),int64(len(b)),"resources.assets")
 if e!=nil||r.Unsupported!=1||len(r.Units)!=0{t.Fatalf("%+v %v",r,e)}
 if _,e=ReadSerializedTextAssets(bytes.NewReader(b[:len(b)-1]),int64(len(b)-1),"resources.assets");e==nil{t.Fatal("truncated serialized file accepted")}
}
