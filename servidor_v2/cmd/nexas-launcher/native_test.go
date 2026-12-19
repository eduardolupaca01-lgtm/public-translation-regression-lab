package main
import("testing";"bytes";"encoding/binary")
func TestNEXASNativeStringABI(t *testing.T){
 for _,raw:=range [][]byte{[]byte("Hola!"),[]byte("Una frase de prueba suficientemente larga.")}{
  const ptr=uint32(0x10000000)
  b,ok:=nativeString(ptr,raw);if !ok{t.Fatal("build")}
  read:=func(a uintptr,n int)([]byte,bool){off:=int(a)-int(ptr);if off<0||off+n>len(b){return nil,false};return b[off:off+n],true}
  got,ok:=readNativeString(read,uintptr(ptr));if !ok||!bytes.Equal(raw,got){t.Fatalf("roundtrip")}
  if len(raw)>15&&binary.LittleEndian.Uint32(b[4:])!=ptr+28{t.Fatal("heap link")}
 }
 if _,ok:=nativeString(0x10000000,[]byte{1,0,2});ok{t.Fatal("NUL accepted")}
}
func TestNEXASNativeLayout(t *testing.T){
 if glyphAdvance(160,100,66,12,false)!=8{t.Fatal("variable width")}
 if glyphAdvance(160,100,1000,12,false)!=12{t.Fatal("invalid bounds")}
 if glyphAdvance(160,100,66,12,true)!=9{t.Fatal("space")}
 if wordWrapAdvance(90,120,8,12,[]byte("palabra\x00"))!=30{t.Fatal("word wrapping")}
 if wordWrapAdvance(10,120,8,12,[]byte("palabra\x00"))!=8{t.Fatal("unnecessary wrapping")}
 if ch,ok:=glyphUnicode(0xa7);!ok||ch!='ñ'{t.Fatal("glyph map")}
}
