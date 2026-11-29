package main

// PCK v1, Godot 3.x: 88-byte header, padded paths, 32-byte entries
// and absolute file offsets (including when the PCK is embedded).
// Based on official 3.0/3.6 loader and exporter; read-only.
import (
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "io"
 "os"
 "path"
 "strings"
 "unicode/utf8"
)

func godotClassicPackInventory(f *os.File,offset int64,d godotDetection,requireProject bool)error{
 return godotClassicPackInventoryVisit(f,offset,d,requireProject,nil)
}
func godotClassicPackInventoryVisit(f *os.File,offset int64,d godotDetection,requireProject bool,visit godotPackTextVisitor)error{
 st,e:=f.Stat();if e!=nil||offset<0||st.Size()-offset<88||d.Files==0||d.Files>250000{return godotErr("PCK_V1_INVALIDO")}
 end:=uint64(st.Size())
 u:=binary.LittleEndian
 if offset>0&&st.Size()>=12{
  var tail [12]byte
  if _,e=f.ReadAt(tail[:],st.Size()-12);e==nil&&string(tail[8:])=="GDPC"&&u.Uint64(tail[:])==uint64(st.Size()-12-offset){end-=12}
 }
 start:=uint64(offset)+88
 if start>end{return godotErr("PCK_V1_INVALIDO")}
 cap:=end-start;if cap>godotMaxDirectory{cap=godotMaxDirectory}
 rd:=io.NewSectionReader(f,int64(start),int64(cap))
 seen:=map[string]bool{}
 var earliest uint64=end
 var projectOffset,projectSize uint64
 var expected [16]byte
 for i:=uint32(0);i<d.Files;i++{
  var n uint32
  if binary.Read(rd,u,&n)!=nil||n<4||n>8192||n%4!=0{return godotErr("PCK_V1_DIRECTORIO_INVALIDO")}
  raw:=make([]byte,int(n));if _,e=io.ReadFull(rd,raw);e!=nil{return godotErr("PCK_V1_DIRECTORIO_INVALIDO")}
  raw=bytes.TrimRight(raw,"\x00")
  if !utf8.Valid(raw)||bytes.IndexByte(raw,0)>=0{return godotErr("PCK_RUTA_INVALIDA")}
  name:=strings.TrimPrefix(string(raw),"res://")
  if name==""||name=="."||name==".."||path.Clean(name)!=name||strings.HasPrefix(name,"/")||strings.HasPrefix(name,"../")||strings.ContainsAny(name,"\\:\x00"){return godotErr("PCK_RUTA_INVALIDA")}
  lower:=strings.ToLower(name)
  // Virtual resource names in PCKs preserve case, even on Windows.
  // Reserved installation paths below remain case-insensitive.
  if seen[name]{return godotErr("PCK_RUTA_DUPLICADA_EXACTA")};seen[name]=true
  if lower=="override.cfg"||lower=="project.godot"||lower=="engine.cfg"||lower=="engine.cfb"||lower=="ia_godot_bridge"||strings.HasPrefix(lower,"ia_godot_bridge/")||lower==strings.ToLower(godotSide)||strings.HasPrefix(lower,strings.ToLower(godotSide)+"/"){return godotErr("PCK_COLISION_PROPIEDAD")}
  if godotManagedResource(lower)||strings.HasSuffix(lower,".gdnlib")||strings.HasSuffix(lower,".gdns")||strings.HasSuffix(lower,".gdextension"){return godotErr("PCK_RUNTIME_NO_ADMITIDO")}
  var entry [32]byte;if _,e=io.ReadFull(rd,entry[:]);e!=nil{return godotErr("PCK_V1_DIRECTORIO_INVALIDO")}
  ofs,size:=u.Uint64(entry[:8]),u.Uint64(entry[8:16])
  if ofs<start||ofs>end||size>end-ofs{return godotErr("PCK_V1_DATOS_INVALIDOS")}
  if ofs<earliest{earliest=ofs}
  if visit!=nil{
   var checksum [16]byte;copy(checksum[:],entry[16:])
   if e=visit(f,name,ofs,size,checksum);e!=nil{return e}
  }
  if lower=="project.binary"{
   if name!="project.binary"||size<8||size>godotMaxProject{return godotErr("PCK_PROYECTO_INVALIDO")}
   projectOffset,projectSize=ofs,size;copy(expected[:],entry[16:])
  }
 }
 consumed,e:=rd.Seek(0,io.SeekCurrent)
 if e!=nil||start+uint64(consumed)>earliest{return godotErr("PCK_V1_DATOS_SOLAPADOS")}
 if projectSize==0{
  if requireProject{return godotErr("PCK_PROYECTO_AUSENTE")}
  return nil
 }
 raw:=make([]byte,int(projectSize))
 if _,e=f.ReadAt(raw,int64(projectOffset));e!=nil||md5.Sum(raw)!=expected{return godotErr("PCK_PROYECTO_INTEGRO_NO_VERIFICADO")}
 return godotProjectBinaryContract(raw)
}
