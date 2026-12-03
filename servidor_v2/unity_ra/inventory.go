package unityra

import (
 "context"
 "encoding/binary"
 "errors"
 "fmt"
 "io"
 "io/fs"
 "os"
 "path"
 "path/filepath"
 "sort"
 "strings"
)

const maxScanFiles=100000
const maxScanUnits=100000
const maxScanInput=128<<20

type Inventory struct{
 State string
 Files, Bundles, Nodes, Serialized, TextAssets, Catalogs int
 Units []Unit
 Issues map[string]int
 Formats map[string]int
 readBytes int64
}

func (i *Inventory) issue(code string){i.Issues[code]++}
func (i Inventory) Summary()string{
 lines:=[]string{fmt.Sprintf("[UNITY_RA_RESOURCE_%s] Archivos: %d | Paquetes: %d | Entradas: %d | Serializados: %d | TextAsset: %d | Catálogos: %d | Textos candidatos: %d",strings.ToUpper(i.State),i.Files,i.Bundles,i.Nodes,i.Serialized,i.TextAssets,i.Catalogs,len(i.Units))}
 for _,m:=range []map[string]int{i.Formats,i.Issues}{
  keys:=make([]string,0,len(m));for k:=range m{keys=append(keys,k)};sort.Strings(keys);for _,k:=range keys{lines=append(lines,fmt.Sprintf("%s: %d",k,m[k]))}
 }
 lines=append(lines,"Inventario de solo lectura. Incluye TextAsset en perfiles reconocidos; no incluye todos los objetos serializados ni textos creados durante la partida. No es una traducción.")
 lines=append(lines,"Un inventario parcial o sin candidatos no bloquea por sí solo la instalación; la captura durante la partida requiere probar el adaptador.")
 return strings.Join(lines,"\r\n")
}

func serializedHeader(b []byte,size int64)bool{
 if len(b)<20||size<20{return false}
 meta,full,v,offset:=uint64(binary.BigEndian.Uint32(b)),uint64(binary.BigEndian.Uint32(b[4:])),binary.BigEndian.Uint32(b[8:]),uint64(binary.BigEndian.Uint32(b[12:]))
 head:=uint64(20)
 if v==22{
  if len(b)<48{return false};meta=uint64(binary.BigEndian.Uint32(b[20:]));full=binary.BigEndian.Uint64(b[24:]);offset=binary.BigEndian.Uint64(b[32:]);head=48
 }
 return v>=9&&v<=22&&b[16]<=1&&full==uint64(size)&&meta>0&&offset>=head&&offset<=full&&meta<=offset-head
}
func textExtension(name string)bool{
 switch strings.ToLower(path.Ext(name)){case ".csv",".json",".uxml",".txt":return true};return false
}
func isCatalog(name string)bool{
 b:=strings.ToLower(path.Base(name));return (b=="catalog.json"||strings.HasPrefix(b,"catalog_")&&strings.HasSuffix(b,".json")||b=="settings.json")&&hasDir(name,"aa","addressables")
}
func possibleBundle(name string,h []byte)bool{
 if len(h)>=8&&string(h[:8])=="UnityFS\x00"{return true}
 switch strings.ToLower(path.Ext(name)){case ".unity3d",".bundle",".assetbundle",".ab":return true}
 return strings.HasPrefix(string(h),"UnityWeb\x00")||strings.HasPrefix(string(h),"UnityRaw\x00")
}
func (i *Inventory) addCandidates(name string,b []byte){
 units,e:=StructuredCandidates(name,b)
 if e!=nil{i.issue("TEXT_SCHEMA_OR_ENCODING_UNSUPPORTED");return}
 if len(units)>maxScanUnits-len(i.Units){i.issue("TOTAL_UNIT_LIMIT");return}
 i.Units=append(i.Units,units...);i.Formats[strings.ToLower(path.Ext(name))]++
}
func (i *Inventory) addSerialized(r io.ReaderAt,size int64,name string){
 i.Serialized++
 // The full object table is checked before extraction; only TextAsset
 // objects in supported Windows profiles are read.
 a,e:=ReadSerializedTextAssets(r,size,name)
 if e!=nil{i.issue("SERIALIZED_PROFILE_UNSUPPORTED_OR_INVALID");return}
 i.Formats["SerializedFile-TextAsset"]++
 i.TextAssets+=a.TextAssets
 if a.Unsupported>0{i.Issues["TEXTASSET_SCHEMA_OR_LAYOUT_UNSUPPORTED"]+=a.Unsupported}
 if a.NonText>0{i.Issues["SERIALIZED_OTHER_OBJECTS_PENDING"]+=a.NonText}
 if len(a.Units)>maxScanUnits-len(i.Units){i.issue("TOTAL_UNIT_LIMIT");return}
 i.Units=append(i.Units,a.Units...)
}
func (i *Inventory) spend(n int64)bool{
 if n<0||n>maxScanInput-i.readBytes{i.issue("TOTAL_INPUT_LIMIT");return false}
 i.readBytes+=n;return true
}

// Only fixed parser categories may enter the copyable diagnostic. Never
// include an OS error string, absolute path, bundle name or game text.
func bundleDirectoryIssue(e error)string{
 if errors.Is(e,io.EOF)||errors.Is(e,io.ErrUnexpectedEOF){return "BUNDLE_READ_TRUNCATED"}
 if e==nil{return "BUNDLE_DIRECTORY_REASON_OTHER"}
 switch e.Error(){
 case "BUNDLE_HEADER_TRUNCATED","BUNDLE_SIGNATURE_UNSUPPORTED","BUNDLE_VERSION_UNSUPPORTED","BUNDLE_HEADER_INVALID","BUNDLE_FLAGS_UNSUPPORTED","BUNDLE_PADDING_VERSION_UNSUPPORTED","BUNDLE_INFO_RANGE","BUNDLE_DATA_PADDING_RANGE","BUNDLE_BLOCK_COUNT","BUNDLE_BLOCK_RANGE","BUNDLE_DATA_SIZE_MISMATCH","BUNDLE_NODE_COUNT","BUNDLE_NODE_INVALID","BUNDLE_INFO_TRAILING","RANGE_OR_LIMIT","SCAN_BUDGET_EXHAUSTED","BUNDLE_INFO_COMPRESSION_UNSUPPORTED","BUNDLE_INFO_DECOMPRESSION_LIMIT","BUNDLE_INFO_UNCOMPRESSED_SIZE_MISMATCH","BUNDLE_INFO_LZ4_LENGTH","BUNDLE_INFO_LZ4_LITERAL_RANGE","BUNDLE_INFO_LZ4_OFFSET","BUNDLE_INFO_LZ4_MATCH_RANGE","BUNDLE_INFO_LZ4_OUTPUT_SIZE":
  return e.Error()
 default:return "BUNDLE_DIRECTORY_REASON_OTHER"
 }
}

// Inventory resources only from the selected executable's physical _Data
// directory. No user saves, executable launches, network or writes.
func ScanResources(ctx context.Context,exe string)Inventory{
 i:=Inventory{State:"blocked",Issues:map[string]int{},Formats:map[string]int{}}
 if Inspect(exe).State!="candidate-detected"{i.issue("DETECTION_INCOMPLETE");return i}
 root:=filepath.Join(filepath.Dir(exe),strings.TrimSuffix(filepath.Base(exe),filepath.Ext(exe))+"_Data")
 i.State="surveyed"
 stop:=fmt.Errorf("inventory budget")
 err:=filepath.WalkDir(root,func(filename string,d fs.DirEntry,walkErr error)error{
  if ctx.Err()!=nil{i.issue("SCAN_CANCELLED_OR_TIMEOUT");return stop}
  if walkErr!=nil{i.issue("WALK_ERROR");return nil}
  rel,e:=filepath.Rel(root,filename);if e!=nil{i.issue("PATH_ERROR");return nil}
  if rel=="."{return nil};name:=filepath.ToSlash(rel)
  if d.Type()&os.ModeSymlink!=0||d.Type()&os.ModeIrregular!=0{i.issue("UNSAFE_ENTRY");if d.IsDir(){return fs.SkipDir};return nil}
  if d.IsDir(){
   switch strings.ToLower(d.Name()){case "managed","plugins","mono","monobleedingedge","il2cpp_data":return fs.SkipDir;case "save","saves","savedata","logs","cache","persistentdata":i.issue("PRIVATE_DIRECTORY_EXCLUDED");return fs.SkipDir}
   return nil
  }
  i.Files++;if i.Files>maxScanFiles{i.issue("FILE_COUNT_LIMIT");return stop}
  if len(i.Units)>=maxScanUnits||i.readBytes>=maxScanInput{i.issue("SCAN_BUDGET_EXHAUSTED");return stop}
  st,e:=safeStat(filename);if e!=nil||!st.Mode().IsRegular(){i.issue("UNSAFE_ENTRY");return nil}
  f,e:=os.Open(filename);if e!=nil{i.issue("FILE_OPEN_FAILED");return nil}
  defer f.Close()
  // Recheck identity to avoid reading a file swapped after inspection.
  opened,e:=f.Stat();if e!=nil||!os.SameFile(st,opened)||opened.Size()!=st.Size(){i.issue("FILE_CHANGED");return nil}
  head:=make([]byte,48);n,e:=f.ReadAt(head,0);if e!=nil&&e!=io.EOF{i.issue("FILE_READ_FAILED");return nil};head=head[:n]
  if possibleBundle(name,head){
   i.Bundles++
   // Charge each bounded metadata read, not an assumed 16 MiB per bundle.
   // Node/block readers retain their existing charges and size limits.
   b,e:=ReadUnityFSDirectory(budgetReader{r:f,spend:i.spend},st.Size())
   if e!=nil{
    i.issue("BUNDLE_DIRECTORY_UNSUPPORTED_OR_INVALID")
    i.issue(bundleDirectoryIssue(e))
    if i.Issues["TOTAL_INPUT_LIMIT"]>0{return stop}
    return nil
   }
   i.Nodes+=len(b.Nodes);i.Formats["UnityFS-directory"]++
   for _,node:=range b.Nodes{
    if ctx.Err()!=nil{i.issue("SCAN_CANCELLED_OR_TIMEOUT");return stop}
    if node.Flags&4!=0||strings.HasPrefix(path.Base(node.Name),"CAB-")&&!strings.Contains(path.Base(node.Name),"."){
     reader:=&bundleNodeReader{directory:b,file:f,total:st.Size(),node:node,spend:i.spend,cacheIndex:-1}
     if node.Size>uint64(^uint64(0)>>1){i.issue("SERIALIZED_NODE_LIMIT");continue}
     i.addSerialized(reader,int64(node.Size),name+"/@bundle/"+node.Name);continue
    }
    if !textExtension(node.Name){continue}
    if node.Size>maxTextBytes{i.issue("BUNDLE_TEXT_LIMIT");continue}
    // Charge actual intersecting compressed block sizes, not just node bytes.
    charge:=int64(0);for _,block:=range b.blocks{if node.Offset<block.logicalOffset+uint64(block.plain)&&node.Offset+node.Size>block.logicalOffset{charge+=int64(block.compressed)}}
    if !i.spend(charge){return stop}
    raw,e:=b.ReadNode(f,st.Size(),node,maxTextBytes);if e!=nil{i.issue("BUNDLE_NODE_READ_FAILED");continue}
    i.addCandidates(name+"/@bundle/"+node.Name,raw)
   }
   return nil
  }
  if serializedHeader(head,st.Size()){i.addSerialized(budgetReader{r:f,spend:i.spend},st.Size(),name);return nil}
  if isCatalog(name){i.Catalogs++;i.issue("ADDRESSABLES_CATALOG_METADATA_ONLY");return nil}
  if !textExtension(name){return nil}
  // Restrict loose text to StreamingAssets or legacy Raw. No settings, code
  // or user data outside the game's shipped data directory are harvested.
  if !hasDir(name,"streamingassets","raw"){return nil}
  if st.Size()>maxTextBytes{i.issue("TEXT_FILE_LIMIT");return nil}
  if !i.spend(st.Size()){return stop}
  raw,e:=io.ReadAll(io.LimitReader(f,maxTextBytes+1))
  if e!=nil||int64(len(raw))!=st.Size(){i.issue("FILE_CHANGED_OR_READ_FAILED");return nil}
  i.addCandidates(name,raw)
  return nil
 })
 if err!=nil&&err!=stop{i.issue("WALK_ABORTED")}
 if len(i.Issues)>0{i.State="partial"}
 return i
}
