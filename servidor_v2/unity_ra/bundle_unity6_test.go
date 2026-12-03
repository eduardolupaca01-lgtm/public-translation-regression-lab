package unityra

import (
 "bytes"
 "encoding/binary"
 "errors"
 "fmt"
 "io"
 "testing"
)

// Independent synthetic UnityFS layout; no game data is distributed.
// The two blocks force a node read across a physical block boundary.
func unity6BundleFixture(t *testing.T, version string, format uint32, atEnd bool, mode uint32, name string)([]byte,[]byte,int,int,int){
 t.Helper()
 var metadata,header bytes.Buffer
 write:=func(b *bytes.Buffer,value any){if e:=binary.Write(b,binary.BigEndian,value);e!=nil{t.Fatal(e)}}
 pack:=func(b []byte)[]byte{
  if mode==0{return b}
  n:=len(b);if n<15{return append([]byte{byte(n<<4)},b...)}
  out:=[]byte{0xf0};n-=15;for n>=255{out=append(out,255);n-=255};out=append(out,byte(n));return append(out,b...)
 }
 content:=[]byte("xxxKey,English (en)\nstart,Start the game\nyyy")
 cut:=len(content)/2
 plain:=[][]byte{content[:cut],content[cut:]}
 packed:=[][]byte{pack(plain[0]),pack(plain[1])}
 metadata.Write(make([]byte,16));write(&metadata,uint32(2))
 for i:=range plain{write(&metadata,uint32(len(plain[i])));write(&metadata,uint32(len(packed[i])));write(&metadata,uint16(mode))}
 write(&metadata,uint32(1));write(&metadata,uint64(3));write(&metadata,uint64(len(content)-6));write(&metadata,uint32(0));metadata.WriteString(name);metadata.WriteByte(0)
 table:=pack(metadata.Bytes())
 header.WriteString("UnityFS\x00");write(&header,format);header.WriteString("5.x.x\x00");header.WriteString(version);header.WriteByte(0)
 sizeAt:=header.Len();write(&header,uint64(0));write(&header,uint32(len(table)));write(&header,uint32(metadata.Len()))
 flagsAt:=header.Len();flags:=uint32(0x240)|mode;if atEnd{flags|=0x80};write(&header,flags)
 if format>=7{for header.Len()%16!=0{header.WriteByte(0)}}
 if !atEnd{header.Write(table)}
 padStart:=header.Len();for header.Len()%16!=0{header.WriteByte(0)}
 for _,block:=range packed{header.Write(block)}
 if atEnd{header.Write(table)}
 b:=header.Bytes();binary.BigEndian.PutUint64(b[sizeAt:],uint64(len(b)))
 return b,content[3:len(content)-3],sizeAt,flagsAt,padStart
}

func TestRA08Unity6PaddedBundles(t *testing.T){
 for _,version:=range []string{"6000.0.85f2","6000.3.17f1"}{
  for _,format:=range []uint32{7,8}{for _,end:=range []bool{false,true}{for _,mode:=range []uint32{0,2,3}{
   t.Run(fmt.Sprintf("%s/format%d/end%t/mode%d",version,format,end,mode),func(t *testing.T){
    b,want,_,_,_:=unity6BundleFixture(t,version,format,end,mode,"localization/intro.csv")
    input:=bytes.NewReader(b)
    dir,e:=ReadUnityFSDirectory(input,int64(len(b)))
    if e!=nil||dir.Engine!=version||len(dir.Nodes)!=1{t.Fatalf("directory: %+v, %v",dir,e)}
    got,e:=dir.ReadNode(input,int64(len(b)),dir.Nodes[0],1024)
    if e!=nil||!bytes.Equal(got,want){t.Fatalf("cross-block text: %q %v",got,e)}
   })
  }}}
 }
}

func TestRA08Unity6BundleGuards(t *testing.T){
 for _,version:=range []string{"2021.3.1f1","0.0.0","unknown"}{
  b,_,_,_,_:=unity6BundleFixture(t,version,7,false,0,"localization/intro.csv")
  _,e:=ReadUnityFSDirectory(bytes.NewReader(b),int64(len(b)))
  if e==nil||e.Error()!="BUNDLE_PADDING_VERSION_UNSUPPORTED"{t.Fatalf("ambiguous flag accepted: %s %v",version,e)}
 }
 for _,mask:=range []uint32{0x100,0x400,0x1000}{
  b,_,_,at,_:=unity6BundleFixture(t,"6000.3.17f1",7,false,0,"localization/intro.csv")
  binary.BigEndian.PutUint32(b[at:],binary.BigEndian.Uint32(b[at:])|mask)
  _,e:=ReadUnityFSDirectory(bytes.NewReader(b),int64(len(b)))
  if e==nil||e.Error()!="BUNDLE_FLAGS_UNSUPPORTED"{t.Fatalf("unsupported flags accepted: %x %v",mask,e)}
 }
 for _,name:=range []string{"../outside.csv","C:/outside.csv"}{
  b,_,_,_,_:=unity6BundleFixture(t,"6000.3.17f1",7,false,2,name)
  if _,e:=ReadUnityFSDirectory(bytes.NewReader(b),int64(len(b)));e==nil{t.Fatal("unsafe virtual path accepted")}
 }
 b,_,sizeAt,_,padAt:=unity6BundleFixture(t,"6000.3.17f1",7,false,0,"localization/intro.csv")
 if padAt%16==0{t.Fatal("fixture must contain padding")}
 // Removing one padding byte and updating declared size must not be
 // mistaken for a valid data block; keep range checks active.
 b=append(b[:padAt],b[padAt+1:]...)
 binary.BigEndian.PutUint64(b[sizeAt:],uint64(len(b)))
 if _,e:=ReadUnityFSDirectory(bytes.NewReader(b),int64(len(b)));e==nil{t.Fatal("truncated padding accepted")}
}

type ra08DeniedReader struct{calls int;err error}
func(r *ra08DeniedReader)ReadAt([]byte,int64)(int,error){r.calls++;return 0,r.err}
func TestRA08BundlePreservesReadBudgetError(t *testing.T){
 limit:=errors.New("SCAN_BUDGET_EXHAUSTED")
 r:=&ra08DeniedReader{err:limit}
 if _,e:=ReadUnityFSDirectory(r,512);!errors.Is(e,limit)||r.calls!=1{t.Fatalf("lost budget error: %v",e)}
 if _,e:=readAtBounded(bytes.NewReader([]byte{1}),0,2,2,2);e!=io.EOF{t.Fatalf("lost short read error: %v",e)}
}
