package main
import (
 "bytes"
 "crypto/cipher"
 "encoding/base64"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "strings"
 "unicode/utf8"
 "pgmm-catalog/internal/twofish"
)
var iv=[]byte{0xa0,0x47,0xe9,0x3d,0x23,0x0a,0x4c,0x62,0xa7,0x44,0xb1,0xa4,0xee,0x85,0x7f,0xba}
var inverse=[16]int{11,8,9,10,13,14,15,12,3,0,1,2,5,6,7,4}
func weakBlock(dst,src,prev []byte){for j,k:=range inverse {dst[j]=src[k]^prev[j]}}
func secret(raw []byte)([]byte,error){
 var info struct{Key string `json:"key"`}
 if json.Unmarshal(raw,&info)!=nil||info.Key=="" {return nil,errors.New("PGMM_KEY_METADATA")}
 k,e:=base64.StdEncoding.DecodeString(info.Key);if e!=nil||len(k)==0||len(k)>32||len(k)%16!=0{return nil,errors.New("PGMM_KEY_FORMAT")}
 out:=make([]byte,len(k));prev:=iv
 for i:=0;i<len(k);i+=16{weakBlock(out[i:i+16],k[i:i+16],prev);prev=k[i:i+16]}
 out=bytes.TrimRight(out,"\x00");if len(out)==0{return nil,errors.New("PGMM_KEY_EMPTY")};return out,nil
}
func decode(raw,info []byte)([]byte,string,error){
 if len(raw)<4{return nil,"",errors.New("PGMM_PROJECT_SHORT")}
 if !bytes.Equal(raw[:3],[]byte("enc")){return bytes.TrimPrefix(raw,[]byte{0xef,0xbb,0xbf}),"plain-json",nil}
 pad:=int(raw[3]);if pad>15||(len(raw)-4)%16!=0||len(raw)<20{return nil,"",errors.New("PGMM_ENC_HEADER")}
 key,e:=secret(info);if e!=nil{return nil,"",e}
 n:=len(raw)-4-pad;if n<=0{return nil,"",errors.New("PGMM_ENC_SIZE")}
 src:=raw[4:];out:=make([]byte,len(src));kind:="enc-weak"
 if len(key)<=8{prev:=iv;for i:=0;i<len(src);i+=16{weakBlock(out[i:i+16],src[i:i+16],prev);prev=src[i:i+16]}}else{
  kind="enc-twofish";var length [8]byte;binary.LittleEndian.PutUint64(length[:],uint64(n));v:=bytes.TrimRight(length[:],"\x00")
  k:=append([]byte(nil),key...);for i:=0;i<len(v)&&i<len(k);i++{k[i]^=v[i];if k[i]==0{k[i]=1}}
  want:=16;if len(k)>16{want=24};if len(k)>24{want=32};k=append(k,make([]byte,want-len(k))...)
  block,e:=twofish.NewCipher(k);if e!=nil{return nil,"",e};cipher.NewCBCDecrypter(block,iv).CryptBlocks(out,src)
 }
 return bytes.TrimPrefix(out[:n],[]byte{0xef,0xbb,0xbf}),kind,nil
}
type textNode struct{LetterSpacing int `json:"letterSpacing"`;LineSpacing int `json:"lineSpacing"`;ID int `json:"id"`;Name string `json:"name"`;Folder bool `json:"folder"`;FontID int `json:"fontId"`;Children []textNode `json:"children"`;Text map[string]string `json:"text"`}
type fontSpec struct{Name string `json:"name"`;Size int `json:"size"`;Image bool `json:"image"`}
type fontSetting struct{Name string `json:"fontName"`;Size int `json:"fontSize"`;Image bool `json:"imageFontFlag"`;Letter string `json:"letterLayout"`}
type fontNode struct{Name string `json:"fontName"`;Size int `json:"fontSize"`;Locale map[string]fontSetting `json:"localeSettings"`;ID int `json:"id"`;Folder bool `json:"folder"`;Children []fontNode `json:"children"`;Image bool `json:"imageFontFlag"`;Letter string `json:"letterLayout"`;TTF string `json:"ttfName"`}
type row struct{PluginWidth int `json:"plugin_width,omitempty"`;Width int `json:"width,omitempty"`;Height int `json:"height,omitempty"`;LetterSpacing int `json:"letter_spacing"`;LineSpacing int `json:"line_spacing"`;ID int `json:"id"`;FontID int `json:"font_id"`;Name string `json:"name"`;Group string `json:"group"`;Locale string `json:"locale"`;Text string `json:"text"`}
type result struct{ScreenWidth int `json:"screen_width"`;ScreenHeight int `json:"screen_height"`;FontSpecs map[int]fontSpec `json:"font_specs"`;Schema string `json:"schema"`;Version string `json:"version"`;Format string `json:"format"`;Main string `json:"main"`;Rows []row `json:"rows"`;Fonts int `json:"fonts"`;BitmapFonts int `json:"bitmap_fonts"`;Layouts int `json:"letter_layouts"`}
func scan(raw,info []byte)(result,error){
 out:=result{Schema:"ia-pgmm-text-v3",Rows:[]row{},FontSpecs:map[int]fontSpec{}}
 d,fmt_,e:=decode(raw,info);if e!=nil{return out,e};out.Format=fmt_
 var p struct{ScreenWidth int `json:"screenWidth"`;ScreenHeight int `json:"screenHeight"`;Version string `json:"version"`;GameInformation struct{Main string `json:"mainLanguage"`;Languages []string `json:"language"`} `json:"gameInformation"`;Texts []textNode `json:"textList"`;Fonts []fontNode `json:"fontList"`;Plugins json.RawMessage `json:"pluginList"`;Scenes json.RawMessage `json:"sceneList"`}
 if len(d)==0||d[0]!='{'&&d[0]!=' '&&d[0]!='\n'&&d[0]!='\r'&&d[0]!='\t'{return out,errors.New("PGMM_PROJECT_SIGNATURE")}
 if e=json.Unmarshal(d,&p);e!=nil{return out,errors.New("PGMM_PROJECT_JSON")}
 if p.Version==""||p.Texts==nil||len(p.Fonts)==0||p.GameInformation.Main=="" {return out,errors.New("PGMM_PROJECT_SCHEMA")}
 out.Version=p.Version;out.Main=p.GameInformation.Main;out.ScreenWidth=p.ScreenWidth;out.ScreenHeight=p.ScreenHeight
 limits:=messageLimits(d);pluginWidths:=map[int]int{}
 var plugins []pluginNode;var scenes []sceneNode
 if json.Unmarshal(p.Plugins,&plugins)==nil&&len(plugins)>0&&json.Unmarshal(p.Scenes,&scenes)==nil{pluginWidths=actionTextWidths(plugins,scenes,p.ScreenWidth)}
 seen:=map[string]bool{}
 var visit func([]textNode,string,int)error
 visit=func(a []textNode,group string,depth int)error{if depth>32{return errors.New("PGMM_DEPTH")};for _,v:=range a{
  if v.Folder{g:=v.Name;if group!=""{g=group+"/"+g};if e:=visit(v.Children,g,depth+1);e!=nil{return e};continue}
  if v.ID<0||len(v.Text)>24{return errors.New("PGMM_TEXT_SCHEMA")}
  for _,locale:=range []string{"en_US","ja_JP"}{s,ok:=v.Text[locale];if !ok||strings.TrimSpace(s)==""{continue};if len(s)>65536||!utf8.ValidString(s)||strings.ContainsRune(s,0){return errors.New("PGMM_TEXT_LIMIT")}
   k:=fmt.Sprintf("%d/%s",v.ID,locale);if seen[k]{return errors.New("PGMM_TEXT_DUPLICATE")};seen[k]=true
   q:=limits[v.ID];out.Rows=append(out.Rows,row{PluginWidth:pluginWidths[v.ID],Width:q[0],Height:q[1],LetterSpacing:v.LetterSpacing,LineSpacing:v.LineSpacing,ID:v.ID,FontID:v.FontID,Name:v.Name,Group:group,Locale:locale,Text:s});if len(out.Rows)>50000{return errors.New("PGMM_TEXT_COUNT")}
  }
 };return nil}
 if e=visit(p.Texts,"",0);e!=nil{return out,e}
 var fonts func([]fontNode,int)
 fonts=func(a []fontNode,depth int){if depth>32{return};for _,v:=range a{if v.Folder{fonts(v.Children,depth+1);continue};out.Fonts++;f:=fontSetting{Name:v.Name,Size:v.Size,Image:v.Image,Letter:v.Letter};if local,ok:=v.Locale[p.GameInformation.Main];ok{f=local};out.FontSpecs[v.ID]=fontSpec{f.Name,f.Size,f.Image};if f.Image{out.BitmapFonts++};if f.Letter!=""{out.Layouts++}}}
 fonts(p.Fonts,0)
 if len(out.Rows)==0{return out,errors.New("PGMM_NO_SUPPORTED_TEXT")}
 return out,nil
}
// Action Text is an optional plug-in. Recognize its declared name and
// typed command, rather than assigning a title-specific dialogue width.
// In a single-screen scene the left-positioned label starts at its
// object's initial X + adjustment + left padding. This is an estimate for
// static scene objects; reserve a small edge inset and ignore other layouts.
type pluginNode struct{ID int `json:"id"`;Name string `json:"name"`;Enabled bool `json:"enabled"`;Children []pluginNode `json:"children"`}
type sceneNode struct{Columns int `json:"horzScreenCount"`;Parts []scenePart `json:"scenePartList"`;Children []sceneNode `json:"children"`}
type scenePart struct{X *float64 `json:"x"`;Parts []scenePart `json:"children"`;Actions map[string][]actionCommand `json:"actionCommandListObject"`}
type actionCommand struct{Type int `json:"commandType"`;Ignored bool `json:"ignored"`;Custom struct{ID int `json:"customId"`;Values string `json:"valueJson"`} `json:"custom"`}
func actionTextWidths(plugins []pluginNode,scenes []sceneNode,screen int)map[int]int{
 out:=map[int]int{};if screen<320||screen>4096{return out}
 types:=map[int]bool{}
 var detect func([]pluginNode,int)
 detect=func(nodes []pluginNode,depth int){if depth>32{return};for _,p:=range nodes{if p.Enabled&&p.ID>0&&p.ID<1000&&strings.Contains(strings.ToLower(p.Name),"action text"){types[1000+100*p.ID]=true};detect(p.Children,depth+1)}}
 detect(plugins,0);if len(types)==0{return out}
 var parts func([]scenePart,int)
 parts=func(nodes []scenePart,depth int){if depth>32{return};for _,p:=range nodes{
  if p.X!=nil{for _,actions:=range p.Actions{for _,a:=range actions{
   if a.Ignored||!types[a.Type]||a.Custom.ID!=1||len(a.Custom.Values)>65536{continue}
   var values []struct{ID int `json:"id"`;Value json.RawMessage `json:"value"`}
   if json.Unmarshal([]byte(a.Custom.Values),&values)!=nil{continue}
   v:=map[int]int{};for _,e:=range values{var n int;if json.Unmarshal(e.Value,&n)==nil{v[e.ID]=n}}
   id,hasID:=v[1];adjust,hasAdjust:=v[8]
   if !hasID||id<0||!hasAdjust||v[6]!=1||v[10]!=1||v[25]!=1||v[7]==2{continue}
   left:=int(*p.X)+adjust+v[19];inset:=screen*3/100
   w:=screen-left-inset-v[20];if left<0||left>=screen||w<60||w>screen{continue}
   if old:=out[id];old==0||w<old{out[id]=w}
  }}}
  parts(p.Parts,depth+1)
 }}
 var walk func([]sceneNode,int)
 walk=func(nodes []sceneNode,depth int){if depth>32{return};for _,s:=range nodes{if s.Columns==1{parts(s.Parts,0)};walk(s.Children,depth+1)}}
 walk(scenes,0);return out
}
// Native messageShow configurations provide actual window limits. The JSON
// document is already validated; decode only matching object values, without
// materializing huge unrelated scene/animation resources.
func messageLimits(d []byte)map[int][2]int{
 out:=map[int][2]int{};key:=[]byte(`"messageShow"`);at:=0
 for at<len(d){p:=bytes.Index(d[at:],key);if p<0{break};at+=p+len(key)
  b:=bytes.TrimLeft(d[at:]," \r\n\t");if len(b)==0||b[0]!=':'{continue};b=bytes.TrimLeft(b[1:]," \r\n\t");if len(b)==0||b[0]!='{'{continue}
  var m struct{ID int `json:"textId"`;Flag bool `json:"textFlag"`;W int `json:"windowWidth"`;H int `json:"windowHeight"`;LR int `json:"leftRightMargin"`;TB int `json:"topBottomMargin"`}
  if json.NewDecoder(bytes.NewReader(b)).Decode(&m)!=nil||!m.Flag||m.ID<0||m.W<=0||m.H<=0{continue}
  w,h:=m.W-2*m.LR,m.H-2*m.TB;if w<40||h<20||w>8192||h>8192{continue}
  q:=out[m.ID];if q[0]==0||w<q[0]{q[0]=w};if q[1]==0||h<q[1]{q[1]=h};out[m.ID]=q
 };return out
}
func read(path string,max int64)([]byte,error){f,e:=os.Open(path);if e!=nil{return nil,e};defer f.Close();s,e:=f.Stat();if e!=nil||!s.Mode().IsRegular()||s.Size()>max{return nil,errors.New("PGMM_RESOURCE_LIMIT")};b,e:=io.ReadAll(io.LimitReader(f,max+1));if e!=nil||int64(len(b))>max{return nil,errors.New("PGMM_READ")};return b,nil}
func main(){if len(os.Args)!=2{fmt.Fprintln(os.Stderr,"PGMM_SCAN_ARGS");os.Exit(2)}
 dir:=filepath.Join(os.Args[1],"Resources","data")
 raw,e:=read(filepath.Join(dir,"project.json"),512<<20);if e!=nil{fmt.Fprintln(os.Stderr,"PGMM_PROJECT_READ");os.Exit(3)}
 var info []byte;if len(raw)>=3&&string(raw[:3])=="enc"{info,e=read(filepath.Join(dir,"info.json"),1<<20);if e!=nil{fmt.Fprintln(os.Stderr,"PGMM_INFO_READ");os.Exit(3)}}
 r,e:=scan(raw,info);if e!=nil{fmt.Fprintln(os.Stderr,e.Error());os.Exit(4)}
 if json.NewEncoder(os.Stdout).Encode(r)!=nil{os.Exit(5)}
}
