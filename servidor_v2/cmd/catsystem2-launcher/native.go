package main

import (
 "bytes"
 "crypto/sha256"
 "encoding/hex"
 "encoding/binary"
 "regexp"
)

const nativeProfile="native-string-v1"
const maxSource=4095
var control=regexp.MustCompile(`\\fn|\\fs|\\n|\\r`)
type catError string
func(e catError)Error()string{return string(e)}
func sourceID(raw []byte)string{h:=sha256.Sum256(raw);return hex.EncodeToString(h[:])}
// Write no further than the proven source string, including its original NUL.
// The exact sequence of recognized formatting controls must be preserved.
func nativeReplacement(raw []byte,encoded string)[]byte{
 b,e:=hex.DecodeString(encoded)
 if e!=nil||len(b)==0||len(b)>len(raw)||len(raw)>maxSource||bytes.Equal(b,raw){return nil}
 if !bytes.Equal(bytes.Join(control.FindAll(raw,-1),nil),bytes.Join(control.FindAll(b,-1),nil)){return nil}
 check:=control.ReplaceAll(b,nil)
 for _,c:=range check{if c<0x20||c>0x7e||bytes.ContainsRune([]byte("\\<>$%#"),rune(c)){return nil}}
 return append(b,0)
}

const sceneProfile="kif-scene-v3"
const maxScene=32<<20
type sceneEntry struct{ID string `json:"id"`;Applied int `json:"applied"`}
type sceneResult struct{Schema,ID,SHA256 string;Applied,Size int}
type sceneReady struct{
 Schema,Profile string
 Eligible,Applied int
 PatchSHA string `json:"patch_sha256"`
}
func validID(s string)bool{
 if len(s)!=64{return false};for _,c:=range s{if !(c>='0'&&c<='9'||c>='a'&&c<='f'){return false}};return true
}
func validSceneBlob(b []byte)bool{
 if len(b)<32||len(b)>maxScene+16||string(b[:8])!="CatScene"{return false}
 packed,unpacked:=binary.LittleEndian.Uint32(b[8:]),binary.LittleEndian.Uint32(b[12:])
 if unpacked<16||unpacked>maxScene{return false}
 if packed==0{packed=unpacked}
 return int(packed)==len(b)-16
}
func sceneArguments(addr uint32,n int)[]byte{
 if addr<0x10000||n<32||n>maxScene+16||uint64(addr)+uint64(n)>1<<32{return nil}
 b:=make([]byte,8);binary.LittleEndian.PutUint32(b,addr+8);binary.LittleEndian.PutUint32(b[4:],uint32(n));return b
}
func acceptSceneResult(s sceneEntry,r sceneResult,b []byte)bool{
 return r.Schema=="ia-catsystem2-scene-result-v2"&&validID(s.ID)&&s.ID==r.ID&&validID(r.SHA256)&&r.Applied>s.Applied&&r.Size==len(b)&&validSceneBlob(b)&&sourceID(b)==r.SHA256
}

// A line is tied to its exact original record, not just matching English.
type lineEntry struct{Source,Hex string}
type lineTable struct{Schema,ID string;Records map[int]lineEntry}
func verifiedLine(raw []byte,r lineEntry)[]byte{
 if !validID(r.Source)||sourceID(raw)!=r.Source{return nil}
 b,e:=hex.DecodeString(r.Hex)
 if e!=nil||len(b)==0||len(b)>1024||len(raw)>1024||bytes.Equal(b,raw)||bytes.IndexByte(b,0)>=0{return nil}
 if !bytes.Equal(bytes.Join(control.FindAll(raw,-1),nil),bytes.Join(control.FindAll(b,-1),nil)){return nil}
 old,next:=control.Split(string(raw),-1),control.Split(string(b),-1)
 if len(old)!=len(next){return nil}
 for i,part:=range next{
  if part==old[i]{continue}
  if len(part)==0{return nil}
  for _,c:=range []byte(part){if c<0x20||c>0x7e||bytes.ContainsRune([]byte("\\<>$%#"),rune(c)){return nil}}
 }
 return append(b,0)
}
