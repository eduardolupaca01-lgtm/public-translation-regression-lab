package main

// V0.3 diagnostic path: no relocation, no new glyphs, no change to table,
// offset, hash or catalog size. Every changed byte has a verified descriptor.
// This isolates the presentation problem reported with the V0.2 append method.
import (
 "bytes"
 "encoding/binary"
 "fmt"
 "os"
 "path/filepath"
)

const chimeEntryName = "Chime IA.exe"
const chimeRevision3 = "native-opus-v0.10"

var chimeStableLabels = map[string]string{
 "Options":"Ajustes", "Cancel":"Anular", "Help":"Guia",
 "Load":"Leer", "Backlog":"Archivo",
}
type chimeRange struct { start, end int }
type chimeVariantSet struct {
 SourceSHA string
 Entries, Changed, StableChanged int
 Original, Stable, Legacy, Fixed, Full []byte
}
func chimeOverlap(a,b chimeRange)bool{return a.start<b.end&&b.start<a.end}
func chimeStableMO(blob []byte)([]byte,int,error){
 before,e:=chimeReadMO(blob);if e!=nil{return nil,0,e}
 var order binary.ByteOrder=binary.LittleEndian
 if bytes.Equal(blob[:4],[]byte{0x95,0x04,0x12,0xde}){order=binary.BigEndian}
 n,ko,vo,hn,ho:=int(order.Uint32(blob[8:12])),int(order.Uint32(blob[12:16])),int(order.Uint32(blob[16:20])),int(order.Uint32(blob[20:24])),int(order.Uint32(blob[24:28]))
 occupied:=[]chimeRange{{0,28},{ko,ko+8*n},{vo,vo+8*n}}
 if hn>0{occupied=append(occupied,chimeRange{ho,ho+4*hn})}
 keyRanges,valRanges:=make([]chimeRange,n),make([]chimeRange,n)
 readRange:=func(t,i int)chimeRange{
  p:=t+8*i;l,o:=int(order.Uint32(blob[p:p+4])),int(order.Uint32(blob[p+4:p+8]))
  return chimeRange{o,o+l+1}
 }
 for i:=0;i<n;i++{keyRanges[i]=readRange(ko,i);valRanges[i]=readRange(vo,i)}
 out:=append([]byte(nil),blob...)
 changed:=0
 for i:=1;i<n;i++{
  r:=valRanges[i];old:=string(blob[r.start:r.end-1]);target,ok:=chimeStableLabels[old]
  if !ok||len(target)!=len(old)||target==old{continue}
  valid:=true
  for _,c:=range []byte(target){if c<32||c>126{valid=false}}
  // Preserve the original NUL terminator too; refuse aliased or overlapping
  // strings and any string whose bytes intersect the MO metadata.
  for _,x:=range occupied{if chimeOverlap(r,x){valid=false}}
  for _,x:=range keyRanges{if chimeOverlap(r,x){valid=false}}
  for j,x:=range valRanges{if i!=j&&chimeOverlap(r,x){valid=false}}
  if !valid{continue}
  copy(out[r.start:r.end-1],target);changed++
 }
 if changed==0{return nil,0,chimeErr("STABLE_NO_SAFE_LABELS")}
 after,e:=chimeReadMO(out)
 if e!=nil||before.KeyDigest!=after.KeyDigest||len(out)!=len(blob){return nil,0,chimeErr("STABLE_REVERIFY")}
 return out,changed,nil
}
func chimeSourceMO(path string)([]byte,error){
 if !chimeRegular(path){return nil,chimeErr("SOURCE_MISSING")}
 f,e:=os.Open(path);if e!=nil{return nil,e};defer f.Close()
 st,e:=f.Stat();if e!=nil{return nil,e}
 idx,e:=chimeReadIndex(f,st.Size());if e!=nil{return nil,e}
 for _,x:=range idx.entries{if x.name=="locale/en.mo"{
  if x.size<28||x.size>chimeMaxCatalog{return nil,chimeErr("SOURCE_LIMIT")}
  b:=make([]byte,int(x.size));if _,e=f.ReadAt(b,x.off);e!=nil{return nil,e}
  if _,e=chimeReadMO(b);e!=nil{return nil,e};return b,nil
 }}
 return nil,chimeErr("SOURCE_NO_EN_MO")
}
func chimeVariants(root string)(chimeVariantSet,error){
 var v chimeVariantSet
 source,e:=chimeSourceMO(filepath.Join(root,chimeProbeBase));if e!=nil{return v,e}
 m,e:=chimeReadMO(source);if e!=nil{return v,e}
 if e=chimeNativeSequentialMO(source);e!=nil{return v,e}
 stable,ns,e:=chimeStableMO(source);if e!=nil{return v,e}
 v.Stable,e=chimeProbeMakeArchive(stable);if e!=nil{return v,e}
 fixed,n,e:=chimeOrderedMO(source);if e!=nil{return v,e}
 v.Fixed,e=chimeProbeMakeArchive(fixed);if e!=nil{return v,e}
 v.Original,e=chimeProbeMakeArchive(source);if e!=nil{return v,e}
 old,_,e:=chimeProbeMO(source);if e!=nil{return v,e}
 v.Legacy,e=chimeProbeMakeArchive(old);if e!=nil{return v,e}
 v.SourceSHA=chimeSHA(source);v.Entries=m.Keys;v.Changed=n;v.StableChanged=ns
 return v,nil
}
// Only a byte-exact known IA package may be replaced or removed. A failed
// publication leaves the stock game intact, not a partially written package.
func chimeOwnedPack(root string,v chimeVariantSet)(string,error){
 p:=filepath.Join(root,chimeProbeFilename)
 st,e:=os.Lstat(p);if os.IsNotExist(e){return "none",nil};if e!=nil{return "",e}
 if !st.Mode().IsRegular()||st.Size()>chimeMaxCatalog+64{return "",chimeErr("FOREIGN_PACK")}
 b,e:=os.ReadFile(p);if e!=nil{return "",e}
 for _,x:=range []struct{name string;data []byte}{{"fixed",v.Fixed},{"stable",v.Stable},{"identity",v.Original},{"v02",v.Legacy}}{
  if bytes.Equal(b,x.data){return x.name,nil}
 }
 if owned:=chimeActivePack(root,v);len(owned)>0&&bytes.Equal(b,owned){return "full",nil}
 return "",chimeErr("FOREIGN_PACK")
}
func chimeSelectPack(root,mode string,v chimeVariantSet)error{
 if e:=chimeProbeDirectory(root);e!=nil{return e}
 current,e:=chimeOwnedPack(root,v);if e!=nil{return e}
 var desired []byte
 switch mode{case "full":desired=v.Full;if len(desired)==0{return chimeErr("FULL_EMPTY")};case "fixed":desired=v.Fixed;case "stable":desired=v.Stable;case "identity":desired=v.Original;case "original":default:return chimeErr("BAD_MODE")}
 if (current==mode&&mode!="full")||(current=="none"&&mode=="original"){return nil}
 if current!="none"{
  known:=map[string][]byte{"fixed":v.Fixed,"stable":v.Stable,"identity":v.Original,"v02":v.Legacy}
  if current=="full"{known[current]=chimeActivePack(root,v)}
  if e=chimeProbeRemove(root,known[current]);e!=nil{return e}
 }
 if mode=="original"{return nil}
 if mode=="full"{
  dir,e:=chimeLocalDir(root,true);if e!=nil{return e}
  if e=chimeAtomic(filepath.Join(dir,"activo-"+v.SourceSHA+".cfsi"),desired);e!=nil{return e}
 }
 if e=chimeProbeInstall(root,desired);e!=nil{return fmt.Errorf("IA_CHIME_STABLE_PUBLISH: %w",e)}
 return nil
}


// The local snapshot is kept solely as exact ownership evidence for a crashed
// session. It is never used to translate a different catalogue.
func chimeLocalDir(root string,create bool)(string,error){
 for _,part:=range []string{"IA Traductora",".local","CHIME"}{
  root=filepath.Join(root,part)
  if create{if e:=os.Mkdir(root,0700);e!=nil&&!os.IsExist(e){return "",e}}
  s,e:=os.Lstat(root);if e!=nil||!s.IsDir()||s.Mode()&os.ModeSymlink!=0{return "",chimeErr("LOCAL_PATH")}
 }
 return root,nil
}
func chimeActivePack(root string,v chimeVariantSet)[]byte{
 dir,e:=chimeLocalDir(root,false);if e!=nil{return nil}
 p:=filepath.Join(dir,"activo-"+v.SourceSHA+".cfsi")
 st,e:=os.Lstat(p);if e!=nil||!st.Mode().IsRegular()||st.Size()>chimeMaxCatalog+64{return nil}
 b,e:=os.ReadFile(p);if e!=nil{return nil}
 idx,e:=chimeReadIndex(bytes.NewReader(b),int64(len(b)))
 if e!=nil||len(idx.entries)!=1||idx.entries[0].name!="locale/en.mo"{return nil}
 x:=idx.entries[0];mo:=b[x.off:x.off+x.size]
 if chimeNativeSequentialMO(mo)!=nil{return nil}
 // Original archive has padding; extract the MO using its actual descriptor.
 ix,e:=chimeReadIndex(bytes.NewReader(v.Original),int64(len(v.Original)));if e!=nil||len(ix.entries)!=1{return nil}
 y:=ix.entries[0];a,e:=chimeReadMO(v.Original[y.off:y.off+y.size]);if e!=nil{return nil}
 target,e:=chimeReadMO(mo);if e!=nil||target.KeyDigest!=a.KeyDigest||target.Keys!=a.Keys{return nil}
 return b
}
