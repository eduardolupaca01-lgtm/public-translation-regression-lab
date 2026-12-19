package main

import (
 "bytes"
 "encoding/binary"
)
const nativeCopy=uintptr(0x468ef6)
const nativeCopyTarget=uint32(0x41b3b0)
const nativeAdvance=uintptr(0x46b60c)
const glyphMeasure=uintptr(0x467874)
const glyphDraw=uintptr(0x467917)
var nativeSignatures=map[uintptr][]byte{
 nativeCopy:{0xe8,0xb5,0x24,0xfb,0xff},
 nativeAdvance:{0x01,0x85,0x9c,0x01,0x00,0x00},
 glyphMeasure:{0xff,0x15,0x14,0xe0,0x53,0x00},
 glyphDraw:{0xff,0x15,0x14,0xe0,0x53,0x00},
}
const spanishGlyphs="áéíóúüñÁÉÍÓÚÜÑ¿¡"
func glyphUnicode(v uint32)(uint32,bool){
 r:=[]rune(spanishGlyphs);if v<0xa1||v>=0xa1+uint32(len(r)){return v,false};return uint32(r[v-0xa1]),true
}
func word(b []byte)uint32{return binary.LittleEndian.Uint32(b)}
func u32bytes(n uint32)[]byte{b:=make([]byte,4);binary.LittleEndian.PutUint32(b,n);return b}
// Verified MSVC 2008 x86 string layout. Never change the game's source string.
func readNativeString(read memoryReader,addr uintptr)([]byte,bool){
 b,ok:=read(addr,28);if !ok||len(b)!=28{return nil,false}
 n,c:=word(b[20:]),word(b[24:]);if n==0||n>2048||c<n||c<15||c>1<<20{return nil,false}
 if c==15{b=b[4:4+n+1]}else{b,ok=read(uintptr(word(b[4:])),int(n)+1);if !ok||len(b)!=int(n)+1{return nil,false}}
 if b[n]!=0||bytes.IndexByte(b[:n],0)>=0{return nil,false};return append([]byte(nil),b[:n]...),true
}
func nativeString(addr uint32,raw []byte)([]byte,bool){
 if addr<0x10000||len(raw)==0||len(raw)>2048||bytes.IndexByte(raw,0)>=0{return nil,false}
 b:=make([]byte,28)
 binary.LittleEndian.PutUint32(b[20:],uint32(len(raw)))
 if len(raw)<=15{copy(b[4:],raw);binary.LittleEndian.PutUint32(b[24:],15);return b,true}
 binary.LittleEndian.PutUint32(b[4:],addr+28)
 binary.LittleEndian.PutUint32(b[24:],uint32(len(raw)))
 return append(append(b,raw...),0),true
}
// Native glyph's right bound is relative to the dialogue's origin. Use it
// rather than the original fixed cell width, with room for the black outline.
func glyphAdvance(cursor,base,right,nominal int32,space bool)int32{
 if nominal<3||nominal>80{return nominal}
 if space{return max(4,nominal*3/4)}
 width:=right-(cursor-base)
 if width<1||width>nominal*3{return nominal}
 return max(3,width+2)
}
// At a word separator, reserve an early line break through the native
// wrapping logic when the next whole word will not fit. Very long words
// retain the engine's normal fallback.
func wordWrapAdvance(cursor,width,space,nominal int32,tail []byte)int32{
 if width<80||width>2000||cursor<0||cursor>=width||nominal<3||nominal>80{return space}
 estimate:=int32(0)
 for _,b:=range tail{
  if b==0||b==' '||b=='@'{break}
  a:=nominal
  switch b{case 'i','l','I','.',',','!',':',';','\'':a=max(3,nominal/2);case 'm','w','M','W':a=nominal+nominal/3}
  estimate+=a
  if estimate>=width{return space}
 }
 if estimate>0&&cursor+space+estimate>width{return width-cursor}
 return space
}
