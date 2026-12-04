package unityra

import (
 "bytes"
 "encoding/binary"
 "errors"
 "fmt"
 "strconv"
 "strings"
 "unicode/utf8"
)

type textTreeNode struct { typ,name string; level int; size int32; flags uint32; end int }
func treeString(raw []byte, at uint32)string{
 if at&0x80000000!=0 {
  // Unity's shared TypeTree string offsets (file format constants).
  switch at&0x7fffffff {
  case 49:return "Array";case 55:return "Base";case 76:return "bool";case 81:return "char"
  case 106:return "data";case 222:return "int";case 263:return "MonoBehaviour"
  case 307:return "m_EditorClassIdentifier";case 349:return "m_Enabled";case 374:return "m_GameObject"
  case 427:return "m_Name";case 490:return "m_Script";case 795:return "size";case 840:return "string"
  case 847:return "TextAsset";case 857:return "TextMesh"
  }
  return ""
 }
 if uint64(at)>=uint64(len(raw)){return ""}
 b:=raw[at:];n:=bytes.IndexByte(b,0);if n<0||n>512||!utf8.Valid(b[:n]){return ""};return string(b[:n])
}
func parseTextTree(raw,stringsRaw []byte,count,stride int,order binary.ByteOrder)[]textTreeNode{
 if count==0||count>100000||len(raw)!=count*stride{return nil}
 nodes:=make([]textTreeNode,count)
 for i:=range nodes{
  b:=raw[i*stride:(i+1)*stride]
  level:=int(b[2]);if (i==0&&level!=0)||(i>0&&(level==0||level>nodes[i-1].level+1))||level>64{return nil}
  nodes[i]=textTreeNode{typ:treeString(stringsRaw,order.Uint32(b[4:])),name:treeString(stringsRaw,order.Uint32(b[8:])),level:level,size:int32(order.Uint32(b[12:])),flags:order.Uint32(b[20:]),end:count}
 }
 stack:=[]int{}
 for i:=range nodes{
  for len(stack)>0&&nodes[stack[len(stack)-1]].level>=nodes[i].level{nodes[stack[len(stack)-1]].end=i;stack=stack[:len(stack)-1]}
  stack=append(stack,i)
 }
 return nodes
}
func knownTreeText(nodes []textTreeNode)bool{
 for _,n:=range nodes{
  switch strings.ToLower(n.name){case "storytext","dialoguetext","subtitletext","m_text":return true}
  if n.typ=="DialogPassage"||n.typ=="DialogAnswer"||n.typ=="DialogueLine"{return true}
 }
 return false
}
func readTreeText(raw []byte,nodes []textTreeNode,order binary.ByteOrder,resource string)([]Unit,error){
 if len(raw)>maxTextBytes||len(nodes)==0{return nil,errors.New("TYPED_OBJECT_LIMIT")}
 c:=serialCursor{bundleCursor:bundleCursor{b:raw},order:order}
 type candidate struct {path,text string}
 rows:=[]candidate{};visited:=0
 // Never prepare serialized input values. A caption string is accepted only
 // when the surrounding schema identifies presentation or narrative data.
 caption:=false
 for _,n:=range nodes{
  switch strings.ToLower(n.name){
  case "m_contenttype","m_inputtype","m_keyboardtype","password","playername","username":return nil,nil
  case "m_fontdata","m_fontasset","m_sharedmaterial","m_font":caption=true
  }
 }
 var walk func(int,string,string)(int,error)
 walk=func(i int,p,parentType string)(int,error){
  visited++;if visited>200000||i<0||i>=len(nodes){return 0,errors.New("TYPED_OBJECT_WORK_LIMIT")}
  n:=nodes[i];p+="/"+n.name
  aligned:=func(){if n.flags&0x4000!=0{c.align4()}}
  if n.typ=="string"{
   length:=c.num32();if c.err!=nil||length>maxTextBytes||uint64(length)>uint64(len(raw)-c.p){return 0,errors.New("TYPED_STRING_RANGE")}
   b:=c.take(int(length));c.align4();if c.err!=nil||!utf8.Valid(b)||bytes.IndexByte(b,0)>=0{return 0,errors.New("TYPED_STRING_ENCODING")}
   text:=string(b);name:=strings.ToLower(n.name)
   selectText:=name=="storytext"||name=="dialoguetext"||name=="subtitletext"||(name=="m_text"&&caption)||
      ((parentType=="DialogPassage"||parentType=="DialogAnswer"||parentType=="DialogueLine")&&(name=="content"||name=="text"))
   if selectText&&naturalDialogue(text)&&len(text)<=19200{
    if len(rows)>=maxTextUnits{return 0,errors.New("TYPED_OBJECT_UNIT_LIMIT")}
    rows=append(rows,candidate{p,text})
   }
   aligned();return n.end,nil
  }
  if n.typ=="Array"{
   // Serialized arrays contain a count and exactly one element subtree.
   if i+2>=n.end||nodes[i+1].size!=4||nodes[i+2].level!=n.level+1||nodes[i+2].end!=n.end{return 0,errors.New("TYPED_ARRAY_SCHEMA")}
   count:=c.num32();if c.err!=nil||count>100000{return 0,errors.New("TYPED_ARRAY_COUNT")}
   elem:=nodes[i+2]
   if elem.end==i+3&&elem.size>=0&&elem.flags&0x4000==0{
    total:=uint64(count)*uint64(elem.size);if total>uint64(len(raw)-c.p){return 0,errors.New("TYPED_ARRAY_RANGE")};c.take(int(total))
   }else{
    for k:=uint32(0);k<count;k++{if _,e:=walk(i+2,p+"/"+strconv.FormatUint(uint64(k),10),parentType);e!=nil{return 0,e}}
   }
   aligned();if c.err!=nil{return 0,errors.New("TYPED_ARRAY_TRUNCATED")};return n.end,nil
  }
  if n.end>i+1{
   for child:=i+1;child<n.end;{
    var e error;child,e=walk(child,p,n.typ);if e!=nil{return 0,e}
   }
  }else{
   if n.size<0||uint64(n.size)>uint64(len(raw)-c.p){return 0,errors.New("TYPED_FIELD_UNSUPPORTED")}
   c.take(int(n.size))
  }
  aligned();if c.err!=nil{return 0,errors.New("TYPED_OBJECT_TRUNCATED")};return n.end,nil
 }
 if _,e:=walk(0,"","");e!=nil{return nil,e}
 if c.err!=nil||len(raw)-c.p>3||!bytes.Equal(raw[c.p:],make([]byte,len(raw)-c.p)){return nil,errors.New("TYPED_OBJECT_TRAILING")}
 texts:=make([]string,len(rows));for i,row:=range rows{texts[i]=row.text}
 dominant:=corpusLocale(texts);h:=sha(raw)
 result:=make([]Unit,0,len(rows))
 for i,row:=range rows{result=append(result,Unit{Resource:resource,Context:fmt.Sprintf("field:%d:%s",i,row.path),Locale:sourceForRow(row.text,dominant),Text:row.text,SHA256:h})}
 return result,nil
}
