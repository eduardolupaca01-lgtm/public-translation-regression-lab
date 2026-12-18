package main

import("bytes";"crypto/sha256";"encoding/hex")
const profile="reallive-quoted-slot-v1"
const maxSource=1024
var suffix=[]byte{'#',0,3,0x11,0,0,0,0}
func key(b []byte)string{v:=sha256.Sum256(b);return hex.EncodeToString(v[:])}
// Only printable ASCII, with the two escapes recognized by this edition.
func quoteEnd(b []byte)int{
 if len(b)<2||b[0]!='"'{return 0}
 for i:=1;i<len(b)&&i<=maxSource;i++{
  c:=b[i]
  if c=='"'{return i+1}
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
