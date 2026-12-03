package unityra

import (
 "bytes"
 "encoding/binary"
 "errors"
 "fmt"
 "io"
 "path"
 "regexp"
 "strings"
 "unicode/utf8"
)

const maxBundleInfo=16<<20
const maxBundleBlock=16<<20
const maxBundleNodes=100000

// Only unambiguous Unity 6 revisions enable the 0x200 alignment flag.
// Earlier or stripped revisions may use that bit differently.
var unity6PaddingRevision=regexp.MustCompile("^6000\\.[0-9]{1,3}\\.[0-9]{1,4}f[0-9]{1,5}$")

type BundleNode struct { Name string; Offset, Size uint64; Flags uint32 }
type bundleBlock struct { plain, compressed uint32; flags uint16; fileOffset, logicalOffset uint64 }
type BundleDirectory struct { Format uint32; Engine string; Nodes []BundleNode; blocks []bundleBlock }

// LZ4 raw block decoder: exact output size, bounded lengths and overlapping
// back references. No dictionary or frame support; malformed blocks fail.
func decodeBundleBlock(src []byte, expected int, mode uint32, limit int)([]byte,error){
 if expected<0||expected>limit{return nil,errors.New("DECOMPRESSION_LIMIT")}
 if mode==0{if len(src)!=expected{return nil,errors.New("UNCOMPRESSED_SIZE_MISMATCH")};return src,nil}
 if mode!=2&&mode!=3{return nil,errors.New("COMPRESSION_UNSUPPORTED")}
 out:=make([]byte,0,expected); pos:=0
 length:=func(n int)(int,error){
  if n!=15{return n,nil}
  for {if pos>=len(src){return 0,io.ErrUnexpectedEOF};x:=int(src[pos]);pos++;n+=x;if n>expected{return 0,errors.New("LZ4_LENGTH")};if x!=255{return n,nil}}
 }
 for pos<len(src){
  token:=src[pos];pos++;n,e:=length(int(token>>4));if e!=nil{return nil,e}
  if n>expected-len(out)||n>len(src)-pos{return nil,errors.New("LZ4_LITERAL_RANGE")}
  out=append(out,src[pos:pos+n]...);pos+=n
  if pos==len(src){break}
  if len(src)-pos<2{return nil,io.ErrUnexpectedEOF}
  off:=int(binary.LittleEndian.Uint16(src[pos:]));pos+=2
  if off==0||off>len(out){return nil,errors.New("LZ4_OFFSET")}
  n,e=length(int(token&15));if e!=nil{return nil,e};n+=4
  if n>expected-len(out){return nil,errors.New("LZ4_MATCH_RANGE")}
  for i:=0;i<n;i++{out=append(out,out[len(out)-off])}
 }
 if len(out)!=expected{return nil,errors.New("LZ4_OUTPUT_SIZE")}
 return out,nil
}

type bundleCursor struct{ b []byte; p int; err error }
func (c *bundleCursor) take(n int)[]byte{
 if c.err!=nil{return nil}
 if n<0||n>len(c.b)-c.p{c.err=io.ErrUnexpectedEOF;return nil}
 s:=c.b[c.p:c.p+n];c.p+=n;return s
}
func (c *bundleCursor) u16()uint16{b:=c.take(2);if len(b)!=2{return 0};return binary.BigEndian.Uint16(b)}
func (c *bundleCursor) u32()uint32{b:=c.take(4);if len(b)!=4{return 0};return binary.BigEndian.Uint32(b)}
func (c *bundleCursor) u64()uint64{b:=c.take(8);if len(b)!=8{return 0};return binary.BigEndian.Uint64(b)}
func (c *bundleCursor) str(max int)string{
 if c.err!=nil{return ""};end:=bytes.IndexByte(c.b[c.p:],0)
 if end<0||end>max{c.err=errors.New("INVALID_CSTRING");return ""}
 s:=string(c.take(end));c.take(1);if !utf8.ValidString(s){c.err=errors.New("INVALID_UTF8")};return s
}
func readAtBounded(r io.ReaderAt,off,size,total uint64,limit int)([]byte,error){
 if off>total||size>total-off||size>uint64(limit){return nil,errors.New("RANGE_OR_LIMIT")}
 b:=make([]byte,int(size));n,e:=r.ReadAt(b,int64(off));if e!=nil{return nil,e};if n!=len(b){return nil,io.ErrUnexpectedEOF};return b,nil
}
func validNodeName(name string)bool{
 if name==""||strings.ContainsAny(name,"\\:\x00")||strings.HasPrefix(name,"/")||path.Clean(name)!=name{return false}
 for _,s:=range strings.Split(name,"/"){if s=="."||s==".."||s==""{return false}}
 return true
}

// ReadUnityFSDirectory recognizes standard UnityFS 6-8, including metadata
// at either end of the archive and 16-byte data alignment for Unity 6.
// Ambiguous older/stripped revisions, encryption flags and LZMA remain blocked.
func ReadUnityFSDirectory(r io.ReaderAt,size int64)(BundleDirectory,error){
 var d BundleDirectory
 if size<32{return d,errors.New("BUNDLE_HEADER_TRUNCATED")}
 total:=uint64(size);n:=total;if n>512{n=512}
 head,e:=readAtBounded(r,0,n,total,512);if e!=nil{return d,e}
 c:=bundleCursor{b:head}
 if c.str(16)!="UnityFS"{return d,errors.New("BUNDLE_SIGNATURE_UNSUPPORTED")}
 d.Format=c.u32();if d.Format<6||d.Format>8{return d,errors.New("BUNDLE_VERSION_UNSUPPORTED")}
 c.str(64);d.Engine=c.str(64);declared:=c.u64();comp:=c.u32();plain:=c.u32();flags:=c.u32()
 if c.err!=nil||declared!=total||comp==0||plain==0||plain>maxBundleInfo||comp>maxBundleInfo{return d,errors.New("BUNDLE_HEADER_INVALID")}
 if flags&0x40==0||flags & ^uint32(0x2ff)!=0{return d,errors.New("BUNDLE_FLAGS_UNSUPPORTED")}
 if flags&0x200!=0&&!unity6PaddingRevision.MatchString(d.Engine){return d,errors.New("BUNDLE_PADDING_VERSION_UNSUPPORTED")}
 start:=uint64(c.p);if d.Format>=7{start=(start+15)&^uint64(15)}
 if start>total||uint64(comp)>total-start{return d,errors.New("BUNDLE_INFO_RANGE")}
 infoAt,dataAt,dataEnd:=start,start+uint64(comp),total
 if flags&0x80!=0{infoAt=total-uint64(comp);dataAt=start;dataEnd=infoAt}
 if flags&0x200!=0{dataAt=(dataAt+15)&^uint64(15)}
 if dataAt>dataEnd{return d,errors.New("BUNDLE_DATA_PADDING_RANGE")}
 packed,e:=readAtBounded(r,infoAt,uint64(comp),total,maxBundleInfo);if e!=nil{return d,e}
 info,e:=decodeBundleBlock(packed,int(plain),flags&63,maxBundleInfo);if e!=nil{return d,fmt.Errorf("BUNDLE_INFO_%w",e)}
 c=bundleCursor{b:info};c.take(16);count:=c.u32()
 if c.err!=nil||count>maxBundleNodes||uint64(count)*10>uint64(len(info)-c.p){return d,errors.New("BUNDLE_BLOCK_COUNT")}
 logical,physical:=uint64(0),dataAt
 for i:=uint32(0);i<count;i++{
  b:=bundleBlock{plain:c.u32(),compressed:c.u32(),flags:c.u16(),fileOffset:physical,logicalOffset:logical}
  if c.err!=nil||b.plain==0||b.compressed==0||physical>dataEnd||uint64(b.compressed)>dataEnd-physical{return d,errors.New("BUNDLE_BLOCK_RANGE")}
  physical+=uint64(b.compressed);logical+=uint64(b.plain);d.blocks=append(d.blocks,b)
 }
 if physical!=dataEnd{return d,errors.New("BUNDLE_DATA_SIZE_MISMATCH")}
 nodes:=c.u32();if c.err!=nil||nodes>maxBundleNodes||uint64(nodes)*21>uint64(len(info)-c.p){return d,errors.New("BUNDLE_NODE_COUNT")}
 seen:=map[string]bool{}
 for i:=uint32(0);i<nodes;i++{
  node:=BundleNode{Offset:c.u64(),Size:c.u64(),Flags:c.u32(),Name:c.str(1024)}
  key:=strings.ToLower(node.Name)
  if c.err!=nil||!validNodeName(node.Name)||seen[key]||node.Offset>logical||node.Size>logical-node.Offset{return d,errors.New("BUNDLE_NODE_INVALID")}
  seen[key]=true;d.Nodes=append(d.Nodes,node)
 }
 if c.err!=nil||c.p!=len(info){return d,errors.New("BUNDLE_INFO_TRAILING")}
 return d,nil
}

// ReadNode reads only the blocks intersecting a verified directory entry.
// It does not extract to disk, follow virtual paths or deserialize objects.
func (d BundleDirectory) ReadNode(r io.ReaderAt,total int64,n BundleNode,limit int)([]byte,error){
 if total<0||limit<0||n.Size>uint64(limit)||n.Offset+n.Size<n.Offset{return nil,errors.New("NODE_LIMIT")}
 found:=false;for _,v:=range d.Nodes{if v==n{found=true;break}};if !found{return nil,errors.New("NODE_NOT_IN_DIRECTORY")}
 out:=make([]byte,0,int(n.Size));end:=n.Offset+n.Size
 for _,b:=range d.blocks{
  be:=b.logicalOffset+uint64(b.plain)
  if n.Offset>=be||end<=b.logicalOffset{continue}
  if b.plain>maxBundleBlock||b.compressed>maxBundleBlock{return nil,errors.New("BLOCK_LIMIT")}
  if b.flags & ^uint16(0x7f)!=0{return nil,errors.New("BLOCK_FLAGS_UNSUPPORTED")}
  packed,e:=readAtBounded(r,b.fileOffset,uint64(b.compressed),uint64(total),maxBundleBlock);if e!=nil{return nil,e}
  plain,e:=decodeBundleBlock(packed,int(b.plain),uint32(b.flags&63),maxBundleBlock);if e!=nil{return nil,e}
  lo,hi:=n.Offset,end;if lo<b.logicalOffset{lo=b.logicalOffset};if hi>be{hi=be}
  out=append(out,plain[lo-b.logicalOffset:hi-b.logicalOffset]...)
 }
 if uint64(len(out))!=n.Size{return nil,errors.New("NODE_INCOMPLETE")}
 return out,nil
}
