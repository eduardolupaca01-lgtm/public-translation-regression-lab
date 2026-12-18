package main

import (
 "bytes"
 "crypto/sha256"
 "encoding/hex"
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
