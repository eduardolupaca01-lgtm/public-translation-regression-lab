package unityra

import (
 "bytes"
 "crypto/sha256"
 "encoding/csv"
 "encoding/hex"
 "encoding/json"
 "encoding/xml"
 "errors"
 "fmt"
 "io"
 "path"
 "strconv"
 "strings"
 "unicode"
 "unicode/utf16"
 "unicode/utf8"
)

const maxTextBytes=4<<20
const maxTextUnits=20000

// Unit describes a candidate, never permission to mutate a resource.
// Context is retained even when the same source text appears in two places.
type Unit struct{
 Resource, Context, Locale, Text, Spanish, SHA256 string
}

func decodeResourceText(b []byte)(string,error){
 if len(b)>maxTextBytes{return "",errors.New("TEXT_LIMIT")}
 if bytes.HasPrefix(b,[]byte{0xef,0xbb,0xbf}){b=b[3:]}
 if len(b)>=2&&((b[0]==0xff&&b[1]==0xfe)||(b[0]==0xfe&&b[1]==0xff)){
  le:=b[0]==0xff;b=b[2:];if len(b)%2!=0{return "",errors.New("TEXT_ENCODING")}
  u:=make([]uint16,len(b)/2)
  for i:=range u{if le{u[i]=uint16(b[2*i])|uint16(b[2*i+1])<<8}else{u[i]=uint16(b[2*i])<<8|uint16(b[2*i+1])}}
  for i:=0;i<len(u);i++{if u[i]>=0xd800&&u[i]<=0xdbff{if i+1>=len(u)||u[i+1]<0xdc00||u[i+1]>0xdfff{return "",errors.New("TEXT_ENCODING")};i++}else if u[i]>=0xdc00&&u[i]<=0xdfff{return "",errors.New("TEXT_ENCODING")}}
  b=[]byte(string(utf16.Decode(u)))
 }
 if !utf8.Valid(b)||bytes.IndexByte(b,0)>=0{return "",errors.New("TEXT_ENCODING")}
 return string(b),nil
}

func sha(b []byte)string{h:=sha256.Sum256(b);return hex.EncodeToString(h[:])}
func usable(s string)bool{
 s=strings.TrimSpace(s);if s==""||len(s)>65536{return false}
 low:=strings.ToLower(s);if strings.HasPrefix(low,"http://")||strings.HasPrefix(low,"https://")||strings.HasPrefix(low,"file://")||strings.HasPrefix(low,"data:"){return false}
 for _,r:=range s{if unicode.IsLetter(r){return true}}
 return false
}
func inferredLocale(s string)string{
 kana,han,latin:=false,false,false
 for _,r:=range s{
  if unicode.In(r,unicode.Hiragana,unicode.Katakana){kana=true}
  if unicode.In(r,unicode.Han){han=true}
  if unicode.In(r,unicode.Latin){latin=true}
 }
 if kana{return "ja"};if han{return "und"};if latin{return "und"};return "und"
}
func localeHeader(s string)string{
 s=strings.ToLower(strings.TrimSpace(s))
 switch s{
 case "en","english","english (en)","english(en)":return "en"
 case "ja","japanese","japanese (ja)","japanese(ja)","日本語 (ja)","日本語(ja)":return "ja"
 case "es","spanish","spanish (es)","spanish(es)","español (es)","español(es)":return "es"
 }
 return ""
}
func readLocalizationCSV(s string,add func(string,string,string,string)error)error{
 r:=csv.NewReader(strings.NewReader(s));r.FieldsPerRecord=-1
 header,e:=r.Read();if e!=nil{return errors.New("CSV_HEADER_INVALID")}
 cols:=map[string]int{};key,id:=-1,-1
 for i,h:=range header{
  switch strings.ToLower(strings.TrimSpace(h)){
  case "key":if key>=0{return errors.New("CSV_DUPLICATE_KEY_COLUMN")};key=i
  case "id":if id>=0{return errors.New("CSV_DUPLICATE_ID_COLUMN")};id=i
  }
  if l:=localeHeader(h);l!=""{if _,ok:=cols[l];ok{return errors.New("CSV_AMBIGUOUS_LOCALE")};cols[l]=i}
 }
 _,en:=cols["en"];_,ja:=cols["ja"]
 if key<0&&id<0||!en&&!ja{return errors.New("CSV_SCHEMA_UNSUPPORTED")}
 r.FieldsPerRecord=len(header);seenKeys,seenIDs:=map[string]bool{},map[string]bool{}
 for {
  row,e:=r.Read();if e==io.EOF{break};if e!=nil{return errors.New("CSV_ROW_INVALID")}
  k,i:="","";if key>=0{k=row[key]};if id>=0{i=row[id]}
  if i=="0"{i=""}
  if k==""&&i==""{return errors.New("CSV_IDENTITY_MISSING")}
  if k!=""{if seenKeys[k]{return errors.New("CSV_DUPLICATE_KEY")};seenKeys[k]=true}
  if i!=""{if seenIDs[i]{return errors.New("CSV_DUPLICATE_ID")};seenIDs[i]=true}
  addr:="key:"+strconv.Quote(k)+";id:"+strconv.Quote(i)
  es:="";if col,ok:=cols["es"];ok{es=row[col]}
  for _,l:=range []string{"ja","en"}{if col,ok:=cols[l];ok{if e:=add(addr,l,row[col],es);e!=nil{return e}}}
 }
 return nil
}

func ptr(s string)string{return strings.ReplaceAll(strings.ReplaceAll(s,"~","~0"),"/","~1")}
func localeJSON(s,locale string,add func(string,string,string,string)error)error{
 d:=json.NewDecoder(strings.NewReader(s));d.UseNumber()
 var walk func(json.Token,string,int)error
 walk=func(t json.Token,p string,depth int)error{
  if depth>48{return errors.New("JSON_DEPTH_LIMIT")}
  switch v:=t.(type){
  case string:return add(p,locale,v,"")
  case json.Delim:
   switch v{
   case '{':
    seen:=map[string]bool{}
    for d.More(){tok,e:=d.Token();if e!=nil{return e};k,ok:=tok.(string);if !ok||seen[k]{return errors.New("JSON_DUPLICATE_OR_INVALID_KEY")};seen[k]=true;t,e:=d.Token();if e!=nil{return e};if e=walk(t,p+"/"+ptr(k),depth+1);e!=nil{return e}}
    end,e:=d.Token();if e!=nil||end!=json.Delim('}'){return errors.New("JSON_OBJECT_END")}
   case '[':
    for i:=0;d.More();i++{t,e:=d.Token();if e!=nil{return e};if e=walk(t,p+"/"+strconv.Itoa(i),depth+1);e!=nil{return e}}
    end,e:=d.Token();if e!=nil||end!=json.Delim(']'){return errors.New("JSON_ARRAY_END")}
   default:return errors.New("JSON_DELIMITER")
   }
  }
  return nil
 }
 first,e:=d.Token();if e!=nil{return errors.New("JSON_INVALID")}
 if first!=json.Delim('{'){return errors.New("JSON_DICTIONARY_REQUIRED")}
 if e=walk(first,"",0);e!=nil{return e}
 if _,e=d.Token();e!=io.EOF{return errors.New("JSON_TRAILING")}
 return nil
}

func readUXML(s string,add func(string,string,string,string)error)error{
 d:=xml.NewDecoder(strings.NewReader(s));depth,count,roots:=0,0,0
 tags:=map[string]bool{"Label":true,"Button":true,"Toggle":true,"Foldout":true,"TextField":true,"DropdownField":true,"RadioButton":true,"HelpBox":true,"ToolbarButton":true,"GroupBox":true}
 for{
  token,e:=d.Token();if e==io.EOF{break};if e!=nil{return errors.New("UXML_INVALID")}
  switch t:=token.(type){
  case xml.Directive:return errors.New("UXML_DIRECTIVE_UNSUPPORTED")
  case xml.StartElement:
   if depth==0{roots++;if roots!=1||t.Name.Local!="UXML"||t.Name.Space!="UnityEngine.UIElements"{return errors.New("UXML_ROOT_UNSUPPORTED")}}
   depth++;count++;if depth>64{return errors.New("UXML_DEPTH")}
   if t.Name.Space!="UnityEngine.UIElements"||!tags[t.Name.Local]{continue}
   seen:=map[string]bool{}
   for _,a:=range t.Attr{
    if a.Name.Space!=""{continue}
    k:=a.Name.Local;if seen[k]{return errors.New("UXML_DUPLICATE_ATTRIBUTE")};seen[k]=true
    if k!="text"&&k!="label"&&k!="tooltip"{continue}
    if k=="text"&&(t.Name.Local=="TextField"||t.Name.Local=="DropdownField"){continue}
    v:=strings.TrimSpace(a.Value);if strings.HasPrefix(v,"{")||strings.HasPrefix(v,"@"){continue}
    if e=add(fmt.Sprintf("%d/%s/@%s",count,t.Name.Local,k),inferredLocale(a.Value),a.Value,"");e!=nil{return e}
   }
  case xml.EndElement:depth--
  }
 }
 if roots!=1||depth!=0{return errors.New("UXML_INVALID")};return nil
}

func hasDir(name string,dirs ...string)bool{
 parts:=strings.Split(strings.ToLower(name),"/")
 for _,p:=range parts[:len(parts)-1]{for _,d:=range dirs{if p==d{return true}}};return false
}
func jsonLocale(name string)string{
 if !hasDir(name,"localization","localisation","locales","locale","lang","languages","i18n"){return ""}
 switch strings.ToLower(path.Base(name)){case "en.json","en-us.json","english.json":return "en";case "ja.json","ja-jp.json","japanese.json":return "ja"}
 return ""
}

// StructuredCandidates accepts only explicitly identifiable schemas. Failures
// discard the entire result, preventing partly parsed rows entering preparation.
func StructuredCandidates(name string,b []byte)([]Unit,error){
 if !validNodeName(name){return nil,errors.New("RESOURCE_PATH_INVALID")}
 s,e:=decodeResourceText(b);if e!=nil{return nil,e}
 var units []Unit;h:=sha(b)
 add:=func(ctx,locale,value,es string)error{
  if !usable(value){return nil};if len(units)>=maxTextUnits{return errors.New("TEXT_UNIT_LIMIT")}
  units=append(units,Unit{Resource:name,Context:ctx,Locale:locale,Text:value,Spanish:es,SHA256:h});return nil
 }
 switch strings.ToLower(path.Ext(name)){
 case ".csv":e=readLocalizationCSV(s,add)
 case ".json":
  l:=jsonLocale(name);if l==""{return nil,errors.New("JSON_SCHEMA_UNSUPPORTED")};e=localeJSON(s,l,add)
 case ".uxml":e=readUXML(s,add)
 case ".txt":
  if !hasDir(name,"dialogues","dialog","dialogue","scenario","scenarios","messages","localization","locales"){return nil,errors.New("TXT_SCHEMA_UNSUPPORTED")}
  for i,line:=range strings.Split(s,"\n"){line=strings.TrimSuffix(line,"\r");if e=add("line:"+strconv.Itoa(i+1),inferredLocale(line),line,"");e!=nil{break}}
 default:return nil,errors.New("TEXT_FORMAT_UNSUPPORTED")
 }
 if e!=nil{return nil,e};return units,nil
}
