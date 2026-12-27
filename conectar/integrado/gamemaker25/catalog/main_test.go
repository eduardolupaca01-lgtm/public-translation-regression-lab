package main
import (
 "bytes"
 "crypto/cipher"
 "encoding/base64"
 "encoding/binary"
 "encoding/json"
 "testing"
 "pgmm-catalog/internal/twofish"
)
var fixture=[]byte(`{"version":"1.0.5","gameInformation":{"mainLanguage":"en_US","language":["en_US"]},"textList":[{"id":99,"folder":true,"name":"tutorial","children":[{"id":1,"fontId":2,"text":{"en_US":"Hello traveller\nNext","ja_JP":"こんにちは"}},{"id":2,"fontId":2,"text":{"en_US":"Save"}}]}],"fontList":[{"id":2,"imageFontFlag":false,"letterLayout":""}],"objectList":[{"messageShow":{"textFlag":true,"textId":1,"windowWidth":500,"windowHeight":160,"leftRightMargin":10,"topBottomMargin":8},"script":"not display text"}]}`)
func weakEncrypt(a []byte)[]byte{
 out:=make([]byte,len(a));prev:=iv
 for i:=0;i<len(a);i+=16{for j,k:=range inverse{out[i+k]=a[i+j]^prev[j]};prev=out[i:i+16]}
 return out
}
func padded(a []byte)[]byte{return append(append([]byte(nil),a...),make([]byte,(16-len(a)%16)%16)...)}
func infoKey(k []byte)[]byte{r,_:=json.Marshal(map[string]string{"key":base64.StdEncoding.EncodeToString(weakEncrypt(padded(k)))});return r}
func encrypted(k []byte)[]byte{
 a:=padded(fixture);out:=append([]byte("enc"),byte(len(a)-len(fixture)))
 if len(k)<=8{return append(out,weakEncrypt(a)...)}
 var l [8]byte;binary.LittleEndian.PutUint64(l[:],uint64(len(fixture)));b:=append([]byte(nil),k...)
 for i,v:=range bytes.TrimRight(l[:],"\x00"){b[i]^=v;if b[i]==0{b[i]=1}}
 size:=16;if len(b)>16{size=24};if len(b)>24{size=32};b=append(b,make([]byte,size-len(b))...)
 block,_:=twofish.NewCipher(b);cipher.NewCBCEncrypter(block,iv).CryptBlocks(a,a);return append(out,a...)
}
func TestScan(t *testing.T){
 for _,k:=range [][]byte{nil,[]byte("abcde"),[]byte("neutrallongkey!"),[]byte("longer-neutral-test-key")}{raw,info:=fixture,[]byte(nil);if k!=nil{raw=encrypted(k);info=infoKey(k)}
 r,e:=scan(raw,info);if e!=nil||len(r.Rows)!=3||r.Rows[0].Group!="tutorial"||r.Rows[0].Text!="Hello traveller\nNext"||r.Fonts!=1||r.BitmapFonts!=0||r.Rows[0].Width!=480||r.Rows[0].Height!=144{t.Fatalf("scan %d: %v %#v",len(k),e,r)}
 }
}
func TestInvalid(t *testing.T){
 for _,b:=range [][]byte{[]byte("enc\xffbad"),[]byte(`{"textList":[]}`),[]byte{1,2,3,4},encrypted([]byte("neutrallongkey!"))}{if _,e:=scan(b,infoKey([]byte("otherlongkey!")));e==nil{t.Fatal("accepted invalid resource")}}
}

func TestActionTextWidth(t *testing.T){
 fixture:=[]byte(`{"version":"1.0.5","screenWidth":1280,"screenHeight":720,"gameInformation":{"mainLanguage":"en_US"},"fontList":[{"id":2}],"textList":[{"id":9,"fontId":2,"text":{"en_US":"A neutral dialogue"}}],"pluginList":[{"id":5,"name":"Action Text","enabled":true}],"sceneList":[{"horzScreenCount":1,"scenePartList":[{"x":640,"actionCommandListObject":{"1":[{"commandType":1500,"custom":{"customId":1,"valueJson":"[{\"id\":1,\"value\":9},{\"id\":6,\"value\":1},{\"id\":8,\"value\":-380},{\"id\":10,\"value\":1},{\"id\":25,\"value\":1}]"}}]}}]}]}`)
 r,e:=scan(fixture,nil);if e!=nil||len(r.Rows)!=1||r.Rows[0].PluginWidth!=982{t.Fatalf("plugin geometry: %v %#v",e,r)}
}
