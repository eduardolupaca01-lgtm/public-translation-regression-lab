package main

import (
 "encoding/json"
 "path"
 "regexp"
 "strings"
 "unicode/utf8"
)

var godot51Speaker=regexp.MustCompile(`^[A-Za-z_][A-Za-z0-9_./ -]{0,95}(?:[ \t]*\([^:\r\n]{1,80}\))?$`)
var godot51Timing=regexp.MustCompile(`^(?:speed|wait|pause|p)(?:=-?[0-9]{1,4}(?:\.[0-9]{1,4})?)?$`)
var godot51Effect=regexp.MustCompile(`^(?:wave|shake)(?: (?:amp|freq|rate|level|connected)=-?[0-9]{1,4}(?:\.[0-9]{1,4})?){0,5}$`)
var godot51Size=regexp.MustCompile(`^font_size=[0-9]{1,3}$`)
func godot51ControlTag(tag string)bool{return tag=="input"||tag=="next"||godot51Timing.MatchString(tag)}
func godot51EffectName(tag string)string{
 if godot51Effect.MatchString(tag){return strings.SplitN(tag," ",2)[0]}
 if godot51Size.MatchString(tag){return "font_size"}
 return ""
}
func godot51TimelineName(name string)bool{
 x:=strings.ToLower(strings.ReplaceAll(name,"\\","/"))
 return path.Ext(x)==".dtl" && (strings.Contains(x,"/dialogic/timelines/")||strings.HasPrefix(x,"dialogic/timelines/")||strings.Contains(x,"/timelines/"))
}
func godot51Command(s string)bool{
 s=strings.ToLower(strings.TrimSpace(s))
 word:=strings.Fields(s);if len(word)==0{return true}
 switch strings.TrimSuffix(word[0],":"){
 case "if","elif","else","set","do","jump","label","join","leave","wait","return","signal","end","endtimeline","call","condition","play","stop","show","hide","res","user","http","https":return true
 }
 return false
}
// Dialogic timeline records: speaker identifiers and choices only.
// Do not interpret actions, conditional expressions, timeline labels or signals.
func godot51Timeline(name string,raw []byte,add func(string))bool{
 if !godot51TimelineName(name)||len(raw)==0||len(raw)>8<<20||!utf8.Valid(raw)||strings.ContainsRune(string(raw),0){return false}
 text:=strings.ReplaceAll(strings.TrimPrefix(string(raw),"\ufeff"),"\r\n","\n")
 var lines []string
 records:=0
 for _,line:=range strings.Split(text,"\n"){
  s:=strings.TrimSpace(line)
  if s==""||strings.HasPrefix(s,"#")||strings.HasPrefix(s,"[")||godot51Command(s){continue}
  if strings.HasPrefix(s,"- "){
   v:=strings.TrimSpace(s[2:])
   for _,cut:=range []string{" [if "," [else"," | "}{if i:=strings.Index(v,cut);i>=0{v=strings.TrimSpace(v[:i])}}
   if v!=""{lines=append(lines,v)}
   continue
  }
  i:=strings.IndexByte(s,':')
  if i<=0||!godot51Speaker.MatchString(strings.TrimSpace(s[:i]))||godot51Command(s[:i]){continue}
  v:=strings.TrimSpace(s[i+1:]);if v!=""{lines=append(lines,v);records++}
 }
 if records==0{return false}
 for _,s:=range lines{add(s)}
 return true
}

var godot51Array=regexp.MustCompile(`(?m)^[ \t]*var[ \t]+(?:dialogos(?:_[a-zA-Z0-9]+)?|dialogue_lines|dialogue_messages|dialogues)[ \t]*(?::[ \t]*Array(?:\[String\])?[ \t]*)?=[ \t]*\[`)
var godot51RenderEvidence=regexp.MustCompile(`(?m)\.(?:bbcode_text|text)[ \t]*=[ \t]*(?:dialogos(?:_[a-zA-Z0-9]+)?|dialogue_lines|dialogue_messages|dialogues)[ \t]*\[`)
func godot51ArrayValues(s string,start int)([]string,bool){
 var out []string
 pos:=start
 skip:=func(){for pos<len(s)&&strings.ContainsRune(" \t\r\n",rune(s[pos])){pos++}}
 for {
  skip()
  if pos>=len(s)||len(out)>10000{return nil,false}
  if s[pos]==']'{return out,len(out)>0}
  if s[pos]!='"'{return nil,false}
  pos++;var lit strings.Builder;lit.WriteByte('"');closed:=false
  for pos<len(s)&&lit.Len()<65536{
   ch:=s[pos];pos++
   if ch=='"' {lit.WriteByte('"');closed=true;break}
   if ch=='\\'{if pos>=len(s){return nil,false};lit.WriteByte(ch);lit.WriteByte(s[pos]);pos++;continue}
   if ch=='\n'{lit.WriteString("\\n")}else if ch=='\r'{lit.WriteString("\\r")}else if ch=='\t'{lit.WriteString("\\t")}else{lit.WriteByte(ch)}
  }
  if !closed{return nil,false}
  var v string;if json.Unmarshal([]byte(lit.String()),&v)!=nil{return nil,false}
  out=append(out,v);skip()
  if pos>=len(s){return nil,false}
  if s[pos]==']'{return out,true}
  if s[pos]!=','{return nil,false};pos++
 }
}
// A bounded, read-only literal array reader, gated by a specific native
// presentation assignment. Never evaluate GDScript or traverse its code.
func godot51ScriptDialogue(name string,raw []byte,add func(string))bool{
 if !strings.EqualFold(path.Ext(name),".gd")||len(raw)==0||len(raw)>2<<20||!utf8.Valid(raw)||strings.ContainsRune(string(raw),0){return false}
 s:=strings.TrimPrefix(string(raw),"\ufeff")
 if !godot51RenderEvidence.MatchString(s){return false}
 var out []string
 for _,m:=range godot51Array.FindAllStringIndex(s,256){
  rows,ok:=godot51ArrayValues(s,m[1]);if !ok{continue}
  if len(out)+len(rows)>10000{return false};out=append(out,rows...)
 }
 for _,v:=range out{add(v)}
 return len(out)>0
}

var godot51InlineTag=regexp.MustCompile(`\[([^\]\r\n]{1,64})\]`)
// Prepare both the literal span plan and the exact visible form after
// the dialogue manager removes timing commands, preserving other markup.
func godot51PrepareCandidates(s string)[]string{
 parts:=godotPrepareParts(s)
 if len(parts)==0{return parts}
 clean:=godot51InlineTag.ReplaceAllStringFunc(s,func(raw string)string{
  if godot51ControlTag(raw[1:len(raw)-1]){return ""}
  return raw
 })
 if clean!=s{
  seen:=map[string]bool{};for _,p:=range parts{seen[p]=true}
  for _,p:=range godotPrepareParts(clean){if !seen[p]{parts=append(parts,p);seen[p]=true}}
 }
 return parts
}
