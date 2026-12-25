package main

// A deliberately limited, reversible presentation probe. No game execution,
// process hooks, OPUS, original resource modifications, or external downloads.
// The verified 1.0.2 native loader sorts CFSI names ascending and its resource
// insertion keeps the first entry. Real presentation still needs Windows QA.
import (
 "bytes"
 "crypto/sha256"
 "encoding/binary"
 "encoding/hex"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "strings"
)

const chimeProbeFilename = "0.cfsi"
const chimeProbeExeSHA = "d520c734c30c21c06f4610f2a1d78f0ac2f26b4c2e7468195f9d4560a2227d3f"
const chimeProbeBase = "00000000.cfsi"

// Exact generic UI labels only, not names or prose. English remains the
// selected language: :locale/en.mo is the existing lookup path.
var chimeProbeLabels = map[string]string{
 "Save":"Guardar", "Load":"Cargar", "Options":"Opciones", "Quit":"Salir",
 "Back":"Atrás", "Cancel":"Cancelar", "Menu":"Menú IA", "Backlog":"Registro",
 "Help":"Ayuda", "Skip":"Saltar", "Auto":"Auto", "BGM":"BGM",
}

type chimeProbeReport struct {
 Entries int
 Changed int
 CandidateBytes int
 CandidateSHA string
 OriginalCatalogSHA string
 RuntimeVerified bool
}

func chimeSHA(b []byte)string {h:=sha256.Sum256(b);return hex.EncodeToString(h[:])}

// Append only new UTF-8 values, update exactly the changed translation
// descriptors. Original keys, header, ordering, hash slots, original strings,
// and every other descriptor are byte-identical. No full-catalog reordering.
func chimeProbeMO(blob []byte)([]byte,int,error){
 before,e:=chimeReadMO(blob);if e!=nil{return nil,0,e}
 var order binary.ByteOrder=binary.LittleEndian
 if bytes.Equal(blob[:4],[]byte{0x95,0x04,0x12,0xde}){order=binary.BigEndian}
 n,vo:=int(order.Uint32(blob[8:12])),int(order.Uint32(blob[16:20]))
 out:=append([]byte(nil),blob...)
 altered:=0
 for i:=1;i<n;i++{
  pos:=vo+8*i
  length,off:=int(order.Uint32(blob[pos:pos+4])),int(order.Uint32(blob[pos+4:pos+8]))
  old:=string(blob[off:off+length])
  target,ok:=chimeProbeLabels[old]
  if !ok||target==old{continue}
  if int64(len(out)+len(target)+1)>chimeMaxCatalog{return nil,0,chimeErr("PROBE_MO_LIMIT")}
  order.PutUint32(out[pos:pos+4],uint32(len(target)))
  order.PutUint32(out[pos+4:pos+8],uint32(len(out)))
  out=append(out,[]byte(target)...);out=append(out,0)
  altered++
 }
 if altered==0{return nil,0,chimeErr("PROBE_NO_LABELS")}
 after,e:=chimeReadMO(out)
 if e!=nil||before.Keys!=after.Keys||before.KeyDigest!=after.KeyDigest{return nil,0,chimeErr("PROBE_MO_VERIFY")}
 return out,altered,nil
}

func chimeProbeMakeArchive(mo []byte)([]byte,error){
 if _,e:=chimeReadMO(mo);e!=nil{return nil,e}
 // One folder, one file, offset zero, size, then 16-byte alignment.
 head:=[]byte{1,7}
 head=append(head,[]byte("locale/")...)
 head=append(head,1,5)
 head=append(head,[]byte("en.mo")...)
 var entry [8]byte
 binary.LittleEndian.PutUint32(entry[4:],uint32(len(mo)))
 head=append(head,entry[:]...)
 for len(head)%16!=0{head=append(head,0)}
 data:=append(head,mo...)
 for len(data)%16!=0{data=append(data,0)}
 idx,e:=chimeReadIndex(bytes.NewReader(data),int64(len(data)))
 if e!=nil||len(idx.entries)!=1||idx.entries[0].name!="locale/en.mo"{return nil,chimeErr("PROBE_CFSI_VERIFY")}
 x:=idx.entries[0]
 if !bytes.Equal(data[x.off:x.off+x.size],mo){return nil,chimeErr("PROBE_CFSI_VERIFY")}
 return data,nil
}

func chimeProbeFromBase(path string)([]byte,chimeProbeReport,error){
 var report chimeProbeReport
 if !chimeRegular(path){return nil,report,chimeErr("PROBE_BASE_MISSING")}
 f,e:=os.Open(path);if e!=nil{return nil,report,e};defer f.Close()
 st,e:=f.Stat();if e!=nil{return nil,report,e}
 idx,e:=chimeReadIndex(f,st.Size());if e!=nil{return nil,report,e}
 for _,x:=range idx.entries{
  if x.name!="locale/en.mo"{continue}
  if x.size<28||x.size>chimeMaxCatalog{return nil,report,chimeErr("PROBE_MO_LIMIT")}
  source:=make([]byte,int(x.size))
  if _,e=f.ReadAt(source,x.off);e!=nil{return nil,report,e}
  m,e:=chimeReadMO(source);if e!=nil{return nil,report,e}
  out,n,e:=chimeProbeMO(source);if e!=nil{return nil,report,e}
  pack,e:=chimeProbeMakeArchive(out);if e!=nil{return nil,report,e}
  report=chimeProbeReport{Entries:m.Keys,Changed:n,CandidateBytes:len(pack),CandidateSHA:chimeSHA(pack),OriginalCatalogSHA:chimeSHA(source)}
  return pack,report,nil
 }
 return nil,report,chimeErr("PROBE_NO_EN_MO")
}

// Fail closed on any other numbered CFSI, even if it is an official patch.
// The loader order and English catalogue were analyzed only in the supplied
// single-base profile. Never overwrite another mod or touch original data.
func chimeProbeDirectory(root string)error{
 entries,e:=os.ReadDir(root);if e!=nil{return e}
 for _,x:=range entries{
  n:=strings.ToLower(x.Name())
  if strings.HasPrefix(n,"0")&&strings.HasSuffix(n,".cfsi")&&n!=chimeProbeBase&&n!=chimeProbeFilename{
   return chimeErr("PROBE_OTHER_NUMBERED_PACK")
  }
  if n==chimeProbeFilename&&x.Name()!=chimeProbeFilename{return chimeErr("PROBE_CASE_COLLISION")}
 }
 return nil
}

func chimeProbeCheckExe(exe string)error{
 if !strings.EqualFold(filepath.Base(exe),"ReZERO-TPT.exe")||!chimeRegular(exe){return chimeErr("PROBE_SELECT_REZERO_TPT")}
 f,e:=os.Open(exe);if e!=nil{return e};defer f.Close()
 st,e:=f.Stat();if e!=nil||st.Size()<1||st.Size()>64<<20{return chimeErr("PROBE_EXE_SIZE")}
 h:=sha256.New()
 if _,e=io.Copy(h,io.LimitReader(f,64<<20));e!=nil{return e}
 if hex.EncodeToString(h.Sum(nil))!=chimeProbeExeSHA{return chimeErr("PROBE_EXE_VERSION_NOT_VERIFIED")}
 return chimeProbeDirectory(filepath.Dir(exe))
}

func chimeProbeExisting(root string,data []byte)(bool,error){
 target:=filepath.Join(root,chimeProbeFilename)
 st,e:=os.Lstat(target)
 if os.IsNotExist(e){return false,nil}
 if e!=nil{return false,e}
 if !st.Mode().IsRegular()||st.Size()!=int64(len(data)){return false,chimeErr("PROBE_FOREIGN_PACK")}
 b,e:=os.ReadFile(target)
 if e!=nil||!bytes.Equal(b,data){return false,chimeErr("PROBE_FOREIGN_PACK")}
 return true,nil
}

func chimeProbeInstall(root string,data []byte)error{
 if e:=chimeProbeDirectory(root);e!=nil{return e}
 exists,e:=chimeProbeExisting(root,data)
 if e!=nil{return e};if exists{return nil}
 // Atomic no-clobber publication via a hard link to our own fully written
 // temporary file. No link to game files, no overwrite. Unsupported FS fails.
 tmp,e:=os.CreateTemp(root,".ia-chime-probe-*.tmp")
 if e!=nil{return e}
 name:=tmp.Name();defer os.Remove(name)
 if _,e=tmp.Write(data);e!=nil{tmp.Close();return e}
 if e=tmp.Sync();e!=nil{tmp.Close();return e}
 if e=tmp.Close();e!=nil{return e}
 target:=filepath.Join(root,chimeProbeFilename)
 if e=os.Link(name,target);e!=nil{return fmt.Errorf("IA_CHIME_PROBE_PUBLISH: %w",e)}
 return nil
}
func chimeProbeRemove(root string,data []byte)error{
 exists,e:=chimeProbeExisting(root,data);if e!=nil{return e}
 if !exists{return nil}
 return os.Remove(filepath.Join(root,chimeProbeFilename))
}
