package unityra

import (
 "bytes"
 "context"
 "encoding/binary"
 "os"
 "path/filepath"
 "strings"
 "testing"
)

func be(b *bytes.Buffer,v any){if e:=binary.Write(b,binary.BigEndian,v);e!=nil{panic(e)}}
func literalLZ4(src []byte)[]byte{
 n:=len(src);if n<15{return append([]byte{byte(n<<4)},src...)}
 out:=[]byte{0xf0};n-=15;for n>=255{out=append(out,255);n-=255};out=append(out,byte(n));return append(out,src...)
}
func fixtureBundle(name string,data []byte,format uint32,atEnd,lz bool,flagsExtra uint32)[]byte{
 info:=new(bytes.Buffer);info.Write(make([]byte,16));be(info,uint32(1));be(info,uint32(len(data)))
 content:=data;mode:=uint32(0);if lz{mode=2;content=literalLZ4(data)}
 be(info,uint32(len(content)));be(info,uint16(mode));be(info,uint32(1));be(info,uint64(0));be(info,uint64(len(data)));be(info,uint32(0));info.WriteString(name);info.WriteByte(0)
 metadata:=info.Bytes();packed:=metadata;if lz{packed=literalLZ4(metadata)}
 h:=new(bytes.Buffer);h.WriteString("UnityFS\x00");be(h,format);h.WriteString("5.x.x\x00");h.WriteString("2021.3.1f1\x00")
 sizeAt:=h.Len();be(h,uint64(0));be(h,uint32(len(packed)));be(h,uint32(len(metadata)));flags:=uint32(0x40)|mode|flagsExtra;if atEnd{flags|=0x80};be(h,flags)
 if format>=7{for h.Len()%16!=0{h.WriteByte(0)}}
 if atEnd{h.Write(content);h.Write(packed)}else{h.Write(packed);h.Write(content)}
 b:=h.Bytes();binary.BigEndian.PutUint64(b[sizeAt:],uint64(len(b)));return b
}
func TestRA02BundleDirectory(t *testing.T){
 data:=[]byte("Key,English (en),Spanish (es)\nstart,Start,\n")
 for _,v:=range []uint32{6,7,8}{for _,end:=range []bool{false,true}{for _,lz:=range []bool{false,true}{
  b:=fixtureBundle("localization/ui.csv",data,v,end,lz,0);r:=bytes.NewReader(b)
  d,e:=ReadUnityFSDirectory(r,int64(len(b)));if e!=nil||len(d.Nodes)!=1||d.Format!=v{t.Fatalf("%+v %v",d,e)}
  got,e:=d.ReadNode(r,int64(len(b)),d.Nodes[0],1024);if e!=nil||!bytes.Equal(got,data){t.Fatalf("node %q %v",got,e)}
 }}}
}
func TestRA02BundleRejects(t *testing.T){
 for _,c:=range []struct{name string;flags uint32}{{"../escape.csv",0},{"C:/escape.csv",0},{"ok.csv",0x200},{"ok.csv",0x400}}{
  b:=fixtureBundle(c.name,[]byte("hello"),7,false,false,c.flags);if _,e:=ReadUnityFSDirectory(bytes.NewReader(b),int64(len(b)));e==nil{t.Fatalf("accepted %+v",c)}
 }
 b:=fixtureBundle("ok.csv",[]byte("hello"),6,false,false,0);if _,e:=ReadUnityFSDirectory(bytes.NewReader(b[:len(b)-1]),int64(len(b)-1));e==nil{t.Fatal("accepted truncated bundle")}
 if _,e:=decodeBundleBlock([]byte{0,0,0},4,2,100);e==nil{t.Fatal("zero offset accepted")}
 if _,e:=decodeBundleBlock([]byte{0x11,'a',1,0},6,2,100);e!=nil{t.Fatal(e)}
 if _,e:=decodeBundleBlock([]byte{0x10,'a'},1,1,100);e==nil{t.Fatal("LZMA accepted")}
}
func TestRA02Structured(t *testing.T){
 raw:=[]byte("Key,Id,English (en),Japanese (ja),Spanish (es),Shared Comments\r\nhello,5,\"Hello, {name}\",こんにちは,Hola,Do not translate\r\nbye,6,Goodbye,さようなら,,internal\r\n")
 units,e:=StructuredCandidates("StreamingAssets/locale/ui.csv",raw)
 if e!=nil||len(units)!=4||units[0].Locale!="ja"||units[1].Text!="Hello, {name}"||units[1].Spanish!="Hola"||units[1].SHA256!=sha(raw){t.Fatalf("%+v %v",units,e)}
 units,e=StructuredCandidates("StreamingAssets/locales/ja.json",[]byte("{\"a/b\":{\"~name\":\"こんにちは {0}\"},\"choice\":[\"はい\",\"いいえ\"]}"))
 if e!=nil||len(units)!=3||units[0].Context!="/a~1b/~0name"{t.Fatalf("%+v %v",units,e)}
 units,e=StructuredCandidates("StreamingAssets/UI/menu.uxml",[]byte("<ui:UXML xmlns:ui=\"UnityEngine.UIElements\"><ui:Label text=\"New game\"/><ui:Button text=\"続ける\" tooltip=\"Start\"/><ui:TextField text=\"input\" label=\"Name\"/><ui:Label text=\"{binding}\"/></ui:UXML>"))
 if e!=nil||len(units)!=4||units[1].Locale!="ja"{t.Fatalf("%+v %v",units,e)}
 b:=[]byte{0xff,0xfe,'H',0,'i',0};if u,e:=StructuredCandidates("StreamingAssets/dialogue/a.txt",b);e!=nil||len(u)!=1||u[0].Text!="Hi"{t.Fatalf("%+v %v",u,e)}
}
func TestRA02StructuredRejects(t *testing.T){
 cases:=[]struct{name,raw string}{
 {"a.csv","Key,English(en),en\nx,a,b\n"},{"a.csv","Key,English(en)\nx,a\nx,b\n"},{"a.csv","Key,English(en)\nx,a\ny\n"},
 {"locales/ja.json","{\"a\":\"はい\",\"a\":\"いいえ\"}"},{"locales/en.json","{\"a\":\"Hi\"} {}"},{"aa/catalog.json","{\"m_InternalIds\":[\"file\"]}"},
 {"UI/a.uxml","<!DOCTYPE a><ui:UXML xmlns:ui=\"UnityEngine.UIElements\"/>"},{"config.txt","Do not translate"},
 }
 for _,c:=range cases{if u,e:=StructuredCandidates(c.name,[]byte(c.raw));e==nil||len(u)!=0{t.Fatalf("accepted %+v",c)}}
 if _,e:=decodeResourceText([]byte{0xff,0xfe,0x00,0xd8});e==nil{t.Fatal("unpaired surrogate accepted")}
}
func TestRA02Inventory(t *testing.T){
 exe,d:=game(t,true,"2021.3.1f1",false)
 csv:=[]byte("Key,English(en)\nhello,Hello\n")
 p:=filepath.Join(d,"StreamingAssets","localization","ui.csv");put(t,p,csv)
 put(t,filepath.Join(d,"StreamingAssets","locales","ja.json"),[]byte("{\"hello\":\"こんにちは\"}"))
 put(t,filepath.Join(d,"StreamingAssets","aa","catalog.json"),[]byte("{\"m_InternalIds\":[\"remote\"]}"))
 put(t,filepath.Join(d,"StreamingAssets","hashed"),fixtureBundle("localization/table.csv",csv,7,true,true,0))
 put(t,filepath.Join(d,"StreamingAssets","saves","locales","en.json"),[]byte("{\"hidden\":\"private\"}"))
 sf:=make([]byte,64);binary.BigEndian.PutUint32(sf,10);binary.BigEndian.PutUint32(sf[4:],64);binary.BigEndian.PutUint32(sf[8:],17);binary.BigEndian.PutUint32(sf[12:],32)
 put(t,filepath.Join(d,"resources.assets"),sf)
 got:=ScanResources(context.Background(),exe)
 if got.State!="partial"||got.Bundles!=1||got.Nodes!=1||got.Catalogs!=1||got.Serialized!=1||len(got.Units)!=3{t.Fatalf("%+v",got)}
 if strings.Contains(got.Summary(),"こんにちは")||strings.Contains(got.Summary(),filepath.Dir(exe)){t.Fatal("diagnostics leaked content/path")}
 after,e:=os.ReadFile(p);if e!=nil||!bytes.Equal(after,csv){t.Fatal("source changed")}
 ctx,cancel:=context.WithCancel(context.Background());cancel();if v:=ScanResources(ctx,exe);v.Issues["SCAN_CANCELLED_OR_TIMEOUT"]!=1||v.State!="partial"{t.Fatalf("%+v",v)}
}
