package main

// Official Godot 1.x/2.x PCK v0. No decryption, extraction, or execution.
import(
 "bufio"
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "io"
 "os"
 "path"
 "strings"
 "unicode/utf8"
)

// The original v0 exporter writes a uint64 pack length and GDPC magic
// at the end of the executable. Require an exact, bounded footer for
// embedded legacy packs. External packs keep their original contract.
func godotLegacyExactFooter(f *os.File,off,size int64)bool{
 if off<=0||size<100||off>size-100{return false}
 var tail [12]byte
 _,e:=f.ReadAt(tail[:],size-12)
 return e==nil&&string(tail[8:])=="GDPC"&&binary.LittleEndian.Uint64(tail[:])==uint64(size-12-off)
}

func godotLegacyPackInventory(f *os.File,off int64,d godotDetection,required bool)error{
 return godotLegacyPackInventoryVisit(f,off,d,required,nil)
}
func godotLegacyPackInventoryVisit(f *os.File,off int64,d godotDetection,required bool,visit godotPackTextVisitor)error{
 st,e:=f.Stat();if e!=nil||off<0||st.Size()-off<88||!godotAncientPack(d)||d.Files==0||d.Files>250000{return godotErr("PCK_V0_INVALIDO")}
 end:=uint64(st.Size());u:=binary.LittleEndian
 if off>0{
  if !godotLegacyExactFooter(f,off,st.Size()){return godotErr("PCK_V0_FOOTER_INVALIDO")}
  end-=12
 }
 start:=uint64(off)+88
 if start>end{return godotErr("PCK_V0_INVALIDO")}
 cap:=end-start;if cap>godotMaxDirectory{cap=godotMaxDirectory}
 rd:=io.NewSectionReader(f,int64(start),int64(cap))
 seen:=map[string]bool{}
 earliest:=end
 var cfgName string
 var cfgOfs,cfgSize uint64
 var cfgMD5 [16]byte
 for i:=uint32(0);i<d.Files;i++{
  var n uint32
  // Old loader reads exactly sl bytes, not necessarily a padded length.
  if binary.Read(rd,u,&n)!=nil||n==0||n>8192{return godotErr("PCK_V0_DIRECTORIO_INVALIDO")}
  raw:=make([]byte,int(n));if _,e=io.ReadFull(rd,raw);e!=nil{return godotErr("PCK_V0_DIRECTORIO_INVALIDO")}
  raw=bytes.TrimRight(raw,"\x00")
  if !utf8.Valid(raw)||bytes.IndexByte(raw,0)>=0{return godotErr("PCK_RUTA_INVALIDA")}
  name:=strings.TrimPrefix(string(raw),"res://");lower:=strings.ToLower(name)
  if name==""||name=="."||name==".."||path.Clean(name)!=name||strings.HasPrefix(name,"/")||strings.HasPrefix(name,"../")||strings.ContainsAny(name,"\\:\x00"){return godotErr("PCK_RUTA_INVALIDA")}
  // Virtual resource names in PCKs preserve case, even on Windows.
  // Reserved installation paths below remain case-insensitive.
  if seen[name]{return godotErr("PCK_RUTA_DUPLICADA_EXACTA")};seen[name]=true
  if lower=="override.cfg"||lower=="project.godot"||lower=="project.binary"||lower==godotHook||strings.HasPrefix(lower,godotHook+"/")||lower==strings.ToLower(godotSide)||strings.HasPrefix(lower,strings.ToLower(godotSide)+"/"){return godotErr("PCK_COLISION_PROPIEDAD")}
  if godotManagedResource(lower)||strings.HasSuffix(lower,".gdns")||strings.HasSuffix(lower,".gdnlib")||strings.HasSuffix(lower,".gdextension"){return godotErr("PCK_RUNTIME_NO_ADMITIDO")}
  var entry [32]byte;if _,e=io.ReadFull(rd,entry[:]);e!=nil{return godotErr("PCK_V0_DIRECTORIO_INVALIDO")}
  ofs,size:=u.Uint64(entry[:8]),u.Uint64(entry[8:16])
  if ofs<start||ofs>end||size>end-ofs{return godotErr("PCK_V0_DATOS_INVALIDOS")}
  if ofs<earliest{earliest=ofs}
  if visit!=nil{
   var checksum [16]byte;copy(checksum[:],entry[16:])
   if e=visit(f,name,ofs,size,checksum);e!=nil{return e}
  }
  if lower=="engine.cfb"||lower=="engine.cfg"{
   if !required||cfgName!=""||name!=lower||size==0||size>godotMaxProject{return godotErr("PCK_V0_CONFIG_AMBIGUA")}
   cfgName,cfgOfs,cfgSize=lower,ofs,size;copy(cfgMD5[:],entry[16:])
  }
 }
 consumed,e:=rd.Seek(0,io.SeekCurrent)
 if e!=nil||start+uint64(consumed)>earliest{return godotErr("PCK_V0_DATOS_SOLAPADOS")}
 if !required{return nil}
 if cfgName==""{return godotErr("PCK_PROYECTO_AUSENTE")}
 raw:=make([]byte,int(cfgSize));if _,e=f.ReadAt(raw,int64(cfgOfs));e!=nil||md5.Sum(raw)!=cfgMD5{return godotErr("PCK_PROYECTO_INTEGRO_NO_VERIFICADO")}
 if cfgName=="engine.cfb"{return godotBinaryConfigContract(raw,"application/main_scene")}
 return godotLegacyTextConfig(raw)
}
func godotLegacyTextConfig(raw []byte)error{
 if len(raw)==0||len(raw)>godotMaxProject||!utf8.Valid(raw)||bytes.IndexByte(raw,0)>=0{return godotErr("PCK_V0_CONFIG_INVALIDA")}
 low:=strings.ToLower(string(raw))
 if strings.Contains(low,"iagodotbridge")||strings.Contains(low,godotHook)||strings.Contains(low,"main_loop_type"){return godotErr("PCK_CONFIG_NO_ADMITIDA")}
 scanner:=bufio.NewScanner(bytes.NewReader(raw));scanner.Buffer(make([]byte,4096),1<<20)
 section:="";found:=false
 for scanner.Scan(){
  line:=strings.TrimSpace(scanner.Text())
  if line==""||strings.HasPrefix(line,";")||strings.HasPrefix(line,"#"){continue}
  if strings.HasPrefix(line,"[")&&strings.HasSuffix(line,"]"){section=strings.ToLower(strings.TrimSpace(line[1:len(line)-1]));continue}
  key,value,ok:=strings.Cut(line,"=")
  if ok&&section=="application"&&strings.EqualFold(strings.TrimSpace(key),"main_scene"){
   if found{return godotErr("PCK_V0_CONFIG_AMBIGUA")}
   value=strings.TrimSpace(value)
   if !strings.HasPrefix(value,"\"res://")||!strings.HasSuffix(value,"\"")||len(value)<10{return godotErr("PCK_V0_CONFIG_INVALIDA")}
   found=true
  }
 }
 if scanner.Err()!=nil||!found{return godotErr("PCK_V0_CONFIG_INVALIDA")}
 return nil
}
