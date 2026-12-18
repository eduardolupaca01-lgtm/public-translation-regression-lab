package main

import (
 "bytes"
 "crypto/sha256"
 "encoding/binary"
 "encoding/hex"
 "regexp"
 "strings"
)

const profile="qlie-ansi-draw-v1"
const maxSource=2048
var style=regexp.MustCompile(`^\[(?:f|rf|s|c|rc),(?:[0-9]+(?:,[0-9]+)*|\$[0-9A-Fa-f]{6,8})\]`)
var latinWord=regexp.MustCompile(`[A-Za-z]{2}`)
var singleWord=regexp.MustCompile(`^[ '".,!?():;\-]*[AIaiYyOoEe][ '".,!?():;\-]*$`)
func key(s string)string{sum:=sha256.Sum256([]byte(s));return hex.EncodeToString(sum[:])}
type display struct{ prefix,suffix string; text string; br string; literalQuotes bool }
func parseDisplay(raw []byte)(display,bool){
 var d display
 if len(raw)==0||len(raw)>maxSource||bytes.IndexByte(raw,0)>=0{return d,false}
 s:=string(raw)
 for {m:=style.FindString(s);if m==""{break};d.prefix+=m;s=s[len(m):]}
 // Trailing draw commands are preserved, never submitted to OPUS.
 for {
  found:=false
  for _,tag:=range []string{"[n]","[c]"}{if strings.HasSuffix(s,tag){d.suffix=tag+d.suffix;s=strings.TrimSuffix(s,tag);found=true;break}}
  if !found{break}
 }
 // A physical line can contain just the opening OR closing dialogue
 // delimiter; preserve it at its original edge rather than hashing it.
 for _,q:=range []string{"\x81\x75","\x81\x77","\x81\x67","\""}{if strings.HasPrefix(s,q){d.prefix+=q;s=strings.TrimPrefix(s,q);break}}
 for _,q:=range []string{"\x81\x76","\x81\x78","\x81\x68","\""}{if strings.HasSuffix(s,q){d.suffix=q+d.suffix;s=strings.TrimSuffix(s,q);break}}
 if strings.Contains(s,"[n]"){d.br="[n]";s=strings.ReplaceAll(s,"[n]"," ")}
 if strings.Contains(s,"\r\n"){d.br="\r\n";s=strings.ReplaceAll(s,"\r\n"," ")}
 if strings.Contains(s,"\n"){d.br="\n";s=strings.ReplaceAll(s,"\n"," ")}
 // CP932 fan-patch convention. Unknown high bytes and script controls are
 // deliberately left alone, rather than corrupting native text or opcodes.
 // Curly braces in the English fan script are visible quotation marks,
 // not format directives. Canonicalize to plain single quotes in both
 // the real pack catalogue and native lines, including unmatched edges.
 d.literalQuotes=strings.ContainsAny(s,"{}")
 s=strings.NewReplacer("{","'","}","'","\x81\x95","&","\xa4",",","\x81\x75","\"", "\x81\x76","\"", "\x81\x77","\"", "\x81\x78","\"", "\x81\x5c","-", "\x84\x9f","-", "\x81\x5b","-", "\x81\x60","~","\x81\x40"," ","\x81\xf4"," ", "\x81\x65","'", "\x81\x66","'", "\x81\x67","\"", "\x81\x68","\"", "\x81\x63","...").Replace(s)
 s=strings.Join(strings.Fields(s)," ")
 if strings.HasPrefix(s,"\"")&&strings.HasSuffix(s,"\"")&&len(s)>2{s=strings.TrimSpace(s[1:len(s)-1]);d.prefix+="\"";d.suffix="\""+d.suffix}
 if !safeText(s)||strings.HasPrefix(s,"!")||strings.HasPrefix(s,";")||strings.HasPrefix(s,"$")||strings.HasPrefix(s,"#")||strings.HasPrefix(s,"*")||strings.HasPrefix(s,"//"){return display{},false}
 d.text=s;return d,true
}
func safeText(s string)bool{
 if len(s)==0||len(s)>650||(!latinWord.MatchString(s)&&!singleWord.MatchString(s))||strings.ContainsAny(s,"[]{}\\<>|^@"){return false}
 for _,c:=range []byte(s){if c<32||c>126{return false}}
 return true
}
func (d display) target(s string)[]byte{
 if !safeText(s)||s==d.text{return nil}
 if d.br!=""{
  var lines []string;line:=""
  for _,w:=range strings.Fields(s){if line!=""&&len(line)+1+len(w)>63{lines=append(lines,line);line=""};if line!=""{line+=" "};line+=w}
  if line!=""{lines=append(lines,line)}
  if len(lines)>5{return nil};s=strings.Join(lines,d.br)
 }
 out:=[]byte(d.prefix+s+d.suffix)
 if len(out)>maxSource{return nil};return out
}
func delphiString(b []byte)[]byte{
 if len(b)==0||len(b)>maxSource||bytes.IndexByte(b,0)>=0{return nil}
 // Delphi AnsiString: constant refcount -1, length, bytes, NUL.
 out:=make([]byte,8+len(b)+2);binary.LittleEndian.PutUint32(out,0xffffffff)
 binary.LittleEndian.PutUint32(out[4:],uint32(len(b)));copy(out[8:],b);return out
}
