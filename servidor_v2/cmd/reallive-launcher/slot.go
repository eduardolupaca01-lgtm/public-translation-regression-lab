package main

import("bytes";"crypto/sha256";"encoding/hex")
const profile="reallive-quoted-slot-v1"
const revision="native-parser-choices-v5"
const maxSource=1024
var suffix=[]byte{'#',0,3,0x11,0,0,0,0}
// Exact verified command boundaries. These bytes always remain intact.
var extraTails=[]string{
 "\x23\x00\x01\x0c\x00\x02\x00\x01",
 "\x23\x00\x01\x12\x00\x01\x00\x00",
 "\x23\x01\x21\x20\x00\x01\x00\x00",
 "\x23\x00\x03\xcd\x00\x00\x00\x00",
 "\x23\x01\x04\x7a\x00\x01\x00\x00",
 "\x23\x00\x03\x65\x00\x00\x00\x01",
 "\x23\x00\x03\x03\x00\x00\x00\x00",
 "\x23\x01\x04\x64\x00\x01\x00\x00",
 "\x23\x01\x15\x00\x00\x01\x00\x00",
 "\x23\x01\x14\x69\x00\x01\x00\x00",
 "\x23\x01\x21\x1f\x00\x04\x00\x00",
}
func knownTail(b []byte)bool{
 if bytes.Equal(b,suffix){return true}
 for _,t:=range extraTails{if string(b)==t{return true}}
 return false
}
func choiceKey(b []byte)string{return key(append([]byte("choice\x00"),b...))}
func choiceSource(b []byte)bool{
 if len(b)<2||len(b)>maxSource+1||b[len(b)-1]!=0{return false}
 letter:=false
 for i:=0;i<len(b)-1;i++{
  c:=b[i]
  if c>=128{if i+1>=len(b)-1||!sourcePair(c,b[i+1]){return false};i++;continue}
  if c<32||c>126{return false}
  if c>='A'&&c<='Z'||c>='a'&&c<='z'{letter=true}
 }
 return letter
}
// The selection parser strips literal quotes and escapes. This inversion
// is used solely to verify the exact original script bytes; never write
// this reconstructed literal into the script.
func choiceLiteral(raw []byte)[]byte{
 if !choiceSource(raw){return nil}
 b:=[]byte{'"'}
 for i:=0;i<len(raw)-1;i++{
  x:=raw[i]
  if x>=128{b=append(b,x,raw[i+1]);i++;continue}
  if x=='"'||x=='\\'{b=append(b,'\\')}
  b=append(b,x)
 }
 b=append(b,'"')
 if len(b)>maxSource{return nil}
 return b
}
func choiceTarget(b []byte)bool{return validText(b)&&!bytes.ContainsAny(b,"#\\")}
func key(b []byte)string{v:=sha256.Sum256(b);return hex.EncodeToString(v[:])}
// Only verified punctuation/fullwidth Latin pairs present in this edition.
func sourcePair(a,b byte)bool{
 switch uint16(a)<<8|uint16(b){
 case 0x849f,0x81f4,0x8189,0x8140,0x818a,0x817c,0x826f,0x8169,0x816a,0x8160,0x8267,0x8260,0x8278,0x8264,0x826d,0x8263:return true
 }
 return false
}
func quoteEnd(b []byte)int{
 if len(b)<2||b[0]!='"'{return 0}
 for i:=1;i<len(b)&&i<=maxSource;i++{
  c:=b[i]
  if c=='"'{return i+1}
  if c>=128{
   if i+1>=len(b)||!sourcePair(c,b[i+1]){return 0};i++;continue
  }
  if c<32||c>126{return 0}
  if c=='\\'{i++;if i>=len(b)||(b[i]!='"'&&b[i]!='\\'){return 0}}
 }
 return 0
}
func sourceSlot(b []byte)[]byte{
 n:=quoteEnd(b);if n<3||n>maxSource||len(b)<n+len(suffix)||!knownTail(b[n:n+len(suffix)]){return nil}
 for _,c:=range b[1:n-1]{if c>='A'&&c<='Z'||c>='a'&&c<='z'{return b[:n]}}
 return nil
}
func validSlot(raw,dst []byte)bool{
 if len(dst)!=len(raw)||len(dst)>maxSource||bytes.Equal(raw,dst)||quoteEnd(raw)!=len(raw){return false}
 n:=quoteEnd(dst);if n<3{return false}
 for _,c:=range dst[n:]{if c!=','{return false}}
 return true
}
// Dynamic text takes literal display bytes, not script quotes or escapes.
// The native buffer is NUL terminated by the launcher. Disallow bytecode,
// control bytes, arbitrary DBCS and empty/punctuation-only output.
func validText(b []byte)bool{
 if len(b)==0||len(b)>maxSource{return false}
 letter:=false
 for i:=0;i<len(b);i++{
  c:=b[i]
  if c==0x81&&i+1<len(b)&&b[i+1]==0xf4{i++;continue}
  if c<32||c>126{return false}
  if c>='A'&&c<='Z'||c>='a'&&c<='z'{letter=true}
 }
 return letter
}
