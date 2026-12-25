package main

import (
 "bytes"
 "encoding/binary"
 "os"
 "path/filepath"
 "sort"
 "testing"
)

func probeNeutralMO(order binary.ByteOrder)[]byte{
 keys:=[][]byte{[]byte(""),[]byte("a"),[]byte("b"),[]byte("c"),[]byte("d"),[]byte("e")}
 values:=[][]byte{[]byte("Content-Type: text/plain; charset=UTF-8\n"),[]byte("Options"),[]byte("Save"),[]byte("Menu"),[]byte("Keep %d\n%s"),[]byte("A name")}
 n:=len(keys)
 head:=make([]byte,28+16*n+4*11)
 for i,v:=range []uint32{0x950412de,0,uint32(n),28,uint32(28+8*n),11,uint32(28+16*n)}{order.PutUint32(head[i*4:],v)}
 for i:=0;i<n;i++{order.PutUint32(head[28+16*n+i*4:],uint32(i+1))}
 for j,rows:=range [][][]byte{keys,values}{for i,s:=range rows{p:=28+j*8*n+i*8;order.PutUint32(head[p:],uint32(len(s)));order.PutUint32(head[p+4:],uint32(len(head)));head=append(head,s...);head=append(head,0)}}
 return head
}
func probeValue(mo []byte,i int,order binary.ByteOrder)string{
 vo:=int(order.Uint32(mo[16:20]));sz:=int(order.Uint32(mo[vo+8*i:]));off:=int(order.Uint32(mo[vo+8*i+4:]));return string(mo[off:off+sz])
}
func TestChimeProbeOnlyChangesExactLabels(t *testing.T){
 for _,order:=range []binary.ByteOrder{binary.LittleEndian,binary.BigEndian}{
  source:=probeNeutralMO(order)
  orig:=append([]byte(nil),source...)
  out,n,e:=chimeProbeMO(source)
  if e!=nil||n!=3{t.Fatal(n,e)}
  if !bytes.Equal(source,orig){t.Fatal("MUTATED_INPUT")}
  if probeValue(out,1,order)!="Opciones"||probeValue(out,2,order)!="Guardar"||probeValue(out,3,order)!="Menú IA"||probeValue(out,4,order)!="Keep %d\n%s"||probeValue(out,5,order)!="A name"{t.Fatal("CATALOG_TRANSLATIONS")}
  vo:=int(order.Uint32(source[16:20]))
  for i,b:=range source{if i>=vo+8&&i<vo+32{continue};if b!=out[i]{t.Fatalf("OTHER_BYTE_CHANGED %d",i)}}
  a,e:=chimeReadMO(source);if e!=nil{t.Fatal(e)};b,e:=chimeReadMO(out);if e!=nil||a.KeyDigest!=b.KeyDigest{t.Fatal("KEY_DIGEST",e)}
  pack,e:=chimeProbeMakeArchive(out)
  if e!=nil||len(pack)>len(out)+48{t.Fatal("PACK",e)}
  idx,e:=chimeReadIndex(bytes.NewReader(pack),int64(len(pack)))
  if e!=nil||len(idx.entries)!=1{t.Fatal(e)}
  ent:=idx.entries[0]
  if !bytes.Equal(pack[ent.off:ent.off+ent.size],out){t.Fatal("PACK_ROUNDTRIP")}
 }
}
func TestChimeProbeInstallAndRemove(t *testing.T){
 root:=t.TempDir()
 src:=syntheticCFSI(probeNeutralMO(binary.LittleEndian))
 base:=filepath.Join(root,chimeProbeBase)
 if e:=os.WriteFile(base,src,0600);e!=nil{t.Fatal(e)}
 pack,info,e:=chimeProbeFromBase(base);if e!=nil||info.Changed!=3||info.RuntimeVerified{t.Fatal(info,e)}
 if e=chimeProbeInstall(root,pack);e!=nil{t.Fatal(e)}
 got,e:=os.ReadFile(base);if e!=nil||!bytes.Equal(got,src){t.Fatal("BASE_CHANGED")}
 // Model only: sorted file names, first resource wins. The actual native
 // game is intentionally not present in this CI.
 files:=[]string{chimeProbeBase,chimeProbeFilename};sort.Strings(files);if files[0]!=chimeProbeFilename{t.Fatal("ORDER")}
 exists,e:=chimeProbeExisting(root,pack);if e!=nil||!exists{t.Fatal(e)}
 if e=chimeProbeRemove(root,pack);e!=nil{t.Fatal(e)}
 if _,e=os.Stat(filepath.Join(root,chimeProbeFilename));!os.IsNotExist(e){t.Fatal("REMOVE")}
 if e=os.WriteFile(filepath.Join(root,chimeProbeFilename),[]byte("foreign"),0600);e!=nil{t.Fatal(e)}
 if e=chimeProbeInstall(root,pack);e==nil{t.Fatal("OVERWRITE_FOREIGN")}
 if e=chimeProbeRemove(root,pack);e==nil{t.Fatal("REMOVE_FOREIGN")}
 got,e=os.ReadFile(filepath.Join(root,chimeProbeFilename));if e!=nil||string(got)!="foreign"{t.Fatal("FOREIGN_CHANGED")}
 if e=os.WriteFile(filepath.Join(root,"00000001.cfsi"),[]byte("other"),0600);e!=nil{t.Fatal(e)}
 if e=chimeProbeDirectory(root);e==nil{t.Fatal("OTHER_PACK")}
}
