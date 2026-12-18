package main

import("bytes";"crypto/sha256";"encoding/hex")
const profile="reallive-quoted-slot-v1"
const revision="native-expansion-v2"
const maxSource=1024
var suffix=[]byte{'#',0,3,0x11,0,0,0,0}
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
 n:=quoteEnd(b);if n<3||n>maxSource||len(b)<n+len(suffix)||!bytes.Equal(b[n:n+len(suffix)],suffix){return nil}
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
