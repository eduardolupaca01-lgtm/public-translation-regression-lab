package unityra

import (
 "bytes"
 "encoding/binary"
 "errors"
 "fmt"
 "io"
 "path"
 "sort"
 "strings"
 "unicode/utf8"
)

type serialCursor struct {bundleCursor; order binary.ByteOrder}
func (c *serialCursor) num32()uint32{v:=c.take(4);if len(v)!=4{return 0};return c.order.Uint32(v)}
func (c *serialCursor) num64()uint64{v:=c.take(8);if len(v)!=8{return 0};return c.order.Uint64(v)}
func (c *serialCursor) align4(){c.take((4-c.p%4)%4)}

type serialObject struct {id int64; at,size uint64; class uint32; stripped bool}
type serialType struct{class uint32; stripped bool}
type TextAssetResult struct{Units []Unit; TextAssets, Unsupported, NonText int}

// ReadSerializedTextAssets reads the type and object tables of standard
// Windows player SerializedFile versions 17-22, then only class 49 payloads.
// It never searches arbitrary binary strings or executes the contained code.
func ReadSerializedTextAssets(r io.ReaderAt,size int64,resource string)(TextAssetResult,error){
 var result TextAssetResult
 if size<20||!validNodeName(resource){return result,errors.New("SERIALIZED_INVALID")}
 hlen:=int64(48);if size<hlen{hlen=size}
 h,e:=readAtBounded(r,0,uint64(hlen),uint64(size),48);if e!=nil{return result,e}
 if !serializedHeader(h,size){return result,errors.New("SERIALIZED_HEADER_INVALID")}
 v:=binary.BigEndian.Uint32(h[8:]);if v<17||v>22{return result,errors.New("SERIALIZED_VERSION_UNSUPPORTED")}
 head,meta,offset:=uint64(20),uint64(binary.BigEndian.Uint32(h)),uint64(binary.BigEndian.Uint32(h[12:]))
 if v==22{head=48;meta=uint64(binary.BigEndian.Uint32(h[20:]));offset=binary.BigEndian.Uint64(h[32:])}
 b,e:=readAtBounded(r,head,meta,uint64(size),maxBundleInfo);if e!=nil{return result,e}
 var order binary.ByteOrder=binary.LittleEndian;if h[16]==1{order=binary.BigEndian}
 c:=serialCursor{bundleCursor:bundleCursor{b:b},order:order}
 engine:=c.str(64);platform:=c.num32();treeFlag:=c.take(1)
 if c.err!=nil||!versionPattern.MatchString(engine)||(platform!=5&&platform!=19)||len(treeFlag)!=1||treeFlag[0]>1{return result,errors.New("SERIALIZED_PROFILE_UNSUPPORTED")}
 hasTree:=treeFlag[0]==1
 typeCount:=c.num32();if c.err!=nil||typeCount>100000||uint64(typeCount)*23>uint64(len(b)-c.p){return result,errors.New("SERIALIZED_TYPE_COUNT")}
 types:=make([]serialType,0,int(typeCount))
 for j:=uint32(0);j<typeCount;j++{
  id:=c.num32();stripped:=c.take(1);c.take(2)
  if c.err!=nil||len(stripped)!=1||stripped[0]>1{return result,errors.New("SERIALIZED_TYPE_INVALID")}
  if id==114{c.take(16)};c.take(16)
  if hasTree{
   nodes,stringsSize:=c.num32(),c.num32();stride:=uint64(24);if v>=19{stride=32}
   // RefTypeHash is present from format 19 (TypeTreeNodeWithTypeFlags).
   skip:=uint64(nodes)*stride+uint64(stringsSize)
   if c.err!=nil||nodes>1000000||skip>uint64(len(b)-c.p){return result,errors.New("SERIALIZED_TYPETREE_RANGE")}
   c.take(int(skip))
   if v>=21{deps:=c.num32();if c.err!=nil||uint64(deps)*4>uint64(len(b)-c.p){return result,errors.New("SERIALIZED_TYPE_DEPS")};c.take(int(deps)*4)}
  }
  if c.err!=nil{return result,errors.New("SERIALIZED_TYPE_TRUNCATED")}
  types=append(types,serialType{id,stripped[0]==1})
 }
 count:=c.num32();min:=uint64(20);if v==22{min=24}
 if c.err!=nil||count>100000||uint64(count)*min>uint64(len(b)-c.p){return result,errors.New("SERIALIZED_OBJECT_COUNT")}
 seen:=map[int64]bool{};objects:=make([]serialObject,0,int(count))
 for j:=uint32(0);j<count;j++{
  // Header length 20 or 48, both 4-byte aligned.
  c.align4();id:=int64(c.num64());var at uint64
  if v==22{at=c.num64()}else{at=uint64(c.num32())}
  n:=uint64(c.num32());typ:=c.num32()
  if c.err!=nil||id==0||seen[id]||uint64(typ)>=uint64(len(types))||at>uint64(size)-offset||n>uint64(size)-offset-at{return result,errors.New("SERIALIZED_OBJECT_RANGE")}
  seen[id]=true;objects=append(objects,serialObject{id,offset+at,n,types[typ].class,types[typ].stripped})
 }
 // No extraction if ranges are ambiguous. Zero-length objects are ignored.
 sorted:=append([]serialObject(nil),objects...);sort.Slice(sorted,func(i,j int)bool{return sorted[i].at<sorted[j].at})
 end:=offset
 for _,o:=range sorted{if o.size==0{continue};if o.at<end{return result,errors.New("SERIALIZED_OBJECT_OVERLAP")};end=o.at+o.size}
 for _,o:=range objects{
  if o.class!=49{result.NonText++;continue};result.TextAssets++
  if o.stripped||o.size>maxTextBytes+2048||o.size<8{result.Unsupported++;continue}
  raw,e:=readAtBounded(r,o.at,o.size,uint64(size),maxTextBytes+2048);if e!=nil{result.Unsupported++;continue}
  name,payload,e:=parseTextAsset(raw,order);if e!=nil{result.Unsupported++;continue}
  units,e:=textAssetCandidates(fmt.Sprintf("%s/@object/%d/",resource,o.id),name,payload)
  if e!=nil||len(units)>maxScanUnits-len(result.Units){result.Unsupported++;continue}
  result.Units=append(result.Units,units...)
 }
 return result,nil
}

func parseTextAsset(b []byte,order binary.ByteOrder)(string,[]byte,error){
 c:=serialCursor{bundleCursor:bundleCursor{b:b},order:order}
 n:=c.num32();if n==0||n>1024{return "",nil,errors.New("TEXTASSET_NAME_RANGE")}
 name:=string(c.take(int(n)));c.align4()
 if c.err!=nil||!utf8.ValidString(name)||!validNodeName(name)||path.Base(name)!=name{return "",nil,errors.New("TEXTASSET_NAME_INVALID")}
 n=c.num32();if n>maxTextBytes{return "",nil,errors.New("TEXTASSET_PAYLOAD_LIMIT")}
 data:=c.take(int(n));if c.err!=nil||len(b)-c.p>3{return "",nil,errors.New("TEXTASSET_LAYOUT_UNSUPPORTED")}
 if !bytes.Equal(b[c.p:],make([]byte,len(b)-c.p)){return "",nil,errors.New("TEXTASSET_TRAILING")}
 return name,data,nil
}

func textAssetCandidates(prefix,name string,b []byte)([]Unit,error){
 low:=strings.ToLower(name)
 stem:=strings.TrimSuffix(low,path.Ext(low))
 // Imported TextAssets often lose their original extension. The strict
 // schema checks remain mandatory; never infer language from Latin letters.
 choices:=[]string{}
 switch low{
 case "en","ja","en-us","ja-jp","english","japanese":choices=append(choices,"locales/"+name+".json")
 case "en.json","ja.json","en-us.json","ja-jp.json","english.json","japanese.json":choices=append(choices,"locales/"+name)
 }
 ext:=strings.ToLower(path.Ext(name))
 if ext==".csv"||ext==".uxml"{choices=append(choices,name)}
 if ext==""{choices=append(choices,name+".csv",name+".uxml")}
 for _,pre:=range []string{"dialog","scenario","messages"}{if strings.HasPrefix(stem,pre)&&(ext==""||ext==".txt"){n:=name;if ext==""{n+=".txt"};choices=append(choices,"dialogues/"+n);break}}
 for _,candidate:=range choices{if u,e:=StructuredCandidates(prefix+candidate,b);e==nil{return u,nil}}
 return nil,errors.New("TEXTASSET_SCHEMA_UNSUPPORTED")
}

// A bounded virtual ReaderAt for a bundle node. Only blocks intersecting a
// request are decompressed; one block is cached and never written to disk.
type bundleNodeReader struct{
 directory BundleDirectory
 file io.ReaderAt
 total int64
 node BundleNode
 spend func(int64)bool
 cacheIndex int
 cached []byte
}
func (r *bundleNodeReader) ReadAt(p []byte,off int64)(int,error){
 if off<0||uint64(off)>r.node.Size||uint64(len(p))>r.node.Size-uint64(off){return 0,io.EOF}
 if len(p)==0{return 0,nil}
 from:=r.node.Offset+uint64(off);end:=from+uint64(len(p));done:=0
 blocks:=r.directory.blocks
 index:=sort.Search(len(blocks),func(i int)bool{return blocks[i].logicalOffset+uint64(blocks[i].plain)>from})
 for ;index<len(blocks)&&from<end;index++{
  b:=blocks[index]
  if from<b.logicalOffset{return done,errors.New("NODE_BLOCK_GAP")}
  if index!=r.cacheIndex||r.cached==nil{
   if b.plain>maxBundleBlock||b.compressed>maxBundleBlock||b.flags & ^uint16(0x7f)!=0{return done,errors.New("BLOCK_UNSUPPORTED")}
   if !r.spend(int64(b.compressed)){return done,errors.New("SCAN_BUDGET_EXHAUSTED")}
   packed,e:=readAtBounded(r.file,b.fileOffset,uint64(b.compressed),uint64(r.total),maxBundleBlock);if e!=nil{return done,e}
   plain,e:=decodeBundleBlock(packed,int(b.plain),uint32(b.flags&63),maxBundleBlock);if e!=nil{return done,e}
   r.cached=plain;r.cacheIndex=index
  }
  hi:=end;if be:=b.logicalOffset+uint64(b.plain);hi>be{hi=be}
  done+=copy(p[done:],r.cached[from-b.logicalOffset:hi-b.logicalOffset]);from=hi
 }
 if done!=len(p){return done,io.ErrUnexpectedEOF};return done,nil
}

type budgetReader struct{r io.ReaderAt;spend func(int64)bool}
func (b budgetReader) ReadAt(p []byte,off int64)(int,error){if !b.spend(int64(len(p))){return 0,errors.New("SCAN_BUDGET_EXHAUSTED")};return b.r.ReadAt(p,off)}
