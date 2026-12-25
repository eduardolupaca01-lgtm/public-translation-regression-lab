package main

import (
 "bytes"
 "encoding/binary"
 "os"
 "path/filepath"
 "testing"
)

func TestChimeStableKeepsAllDescriptors(t *testing.T){
 for _,order:=range []binary.ByteOrder{binary.LittleEndian,binary.BigEndian}{
  source:=probeNeutralMO(order)
  old:=append([]byte(nil),source...)
  fixed,n,e:=chimeStableMO(source);if e!=nil||n!=1{t.Fatal(n,e)}
  if len(fixed)!=len(source)||!bytes.Equal(old,source){t.Fatal("SOURCE_OR_LENGTH")}
  vo:=int(order.Uint32(source[16:20]))
  size,off:=int(order.Uint32(source[vo+8:])),int(order.Uint32(source[vo+12:]))
  if string(fixed[off:off+size])!="Ajustes"{t.Fatal("LABEL")}
  for i,b:=range source{if i>=off&&i<off+size{continue};if fixed[i]!=b{t.Fatal("OTHER_BYTE",i)}}
  if probeValue(fixed,2,order)!="Save"||probeValue(fixed,3,order)!="Menu"||probeValue(fixed,4,order)!="Keep %d\n%s"{t.Fatal("OTHER_VALUE")}
  before,_:=chimeReadMO(source);after,e:=chimeReadMO(fixed)
  if e!=nil||before!=after{t.Fatal("MO_INVENTORY",e)}
 }
}
func TestChimeStableRejectsAliasedValue(t *testing.T){
 source:=probeNeutralMO(binary.LittleEndian)
 order:=binary.LittleEndian;vo:=int(order.Uint32(source[16:20]))
 copy(source[vo+16:vo+24],source[vo+8:vo+16])
 if _,_,e:=chimeStableMO(source);e==nil{t.Fatal("ALIAS_NOT_REJECTED")}
}
func TestChimeSwitchMigrationAndOriginal(t *testing.T){
 root:=t.TempDir();source:=syntheticCFSI(probeNeutralMO(binary.LittleEndian))
 path:=filepath.Join(root,chimeProbeBase)
 if e:=os.WriteFile(path,source,0600);e!=nil{t.Fatal(e)}
 v,e:=chimeVariants(root);if e!=nil||v.Changed!=3||v.StableChanged!=1{t.Fatal(v.Changed,e)}
 if len(v.Stable)!=len(v.Original)||len(v.Stable)==0{t.Fatal("SIZE")}
 if e=chimeProbeInstall(root,v.Legacy);e!=nil{t.Fatal(e)}
 for _,mode:=range []string{"fixed","stable","identity","fixed","original"}{
  if e=chimeSelectPack(root,mode,v);e!=nil{t.Fatal(mode,e)}
  got,e:=chimeOwnedPack(root,v);want:=mode;if mode=="original"{want="none"}
  if e!=nil||got!=want{t.Fatal(got,want,e)}
  b,e:=os.ReadFile(path);if e!=nil||!bytes.Equal(b,source){t.Fatal("BASE_CHANGED")}
 }
 p:=filepath.Join(root,chimeProbeFilename)
 if e=os.WriteFile(p,[]byte("unknown"),0600);e!=nil{t.Fatal(e)}
 if e=chimeSelectPack(root,"stable",v);e==nil{t.Fatal("FOREIGN_CHANGED")}
 if b,e:=os.ReadFile(p);e!=nil||string(b)!="unknown"{t.Fatal("FOREIGN_CHANGED")}
}
