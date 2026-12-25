package main

// The verified game profile exposes its own Windowed, Borderless and Fullscreen
// settings. Never alter window styles or force the game to lose focus.
import (
 "bytes"
 "encoding/json"
 "os"
 "path/filepath"
 "regexp"
)

const chimeDisplaySchema="ia-chime-display-session-v1"
const chimeDisplayJournal="display-session.json"
const chimeDisplayLimit=1<<20

type chimeDisplayReport struct {
 Original string `json:"original,omitempty"`
 Requested string `json:"requested,omitempty"`
 Effective string `json:"effective,omitempty"`
 Changed bool `json:"changed"`
 Restored bool `json:"restored"`
 Status string `json:"status"`
 Error string `json:"error,omitempty"`
}
type chimeDisplayTxn struct {
 Schema string `json:"schema"`
 Original string `json:"original"`
 Applied string `json:"applied"`
}
var chimeModeToken=regexp.MustCompile(`"window-mode"\s*:\s*"(Windowed|Borderless|Fullscreen)"`)
func chimeKnownMode(s string)bool{return s=="Windowed"||s=="Borderless"||s=="Fullscreen"}
// Require a unique literal field and a matching top-level JSON string.
// The original format, indentation and every other byte are retained.
func chimeModeField(b []byte)(string,[]int,error){
 var fields map[string]json.RawMessage
 if json.Unmarshal(b,&fields)!=nil{return "",nil,chimeErr("DISPLAY_CONFIG_JSON")}
 var mode string
 if json.Unmarshal(fields["window-mode"],&mode)!=nil||!chimeKnownMode(mode){return "",nil,chimeErr("DISPLAY_CONFIG_MODE")}
 matches:=chimeModeToken.FindAllSubmatchIndex(b,-1)
 if len(matches)!=1||string(b[matches[0][2]:matches[0][3]])!=mode{return "",nil,chimeErr("DISPLAY_CONFIG_AMBIGUOUS")}
 // JSON allows duplicate keys, including escaped forms; reject duplicates
 // even if they decode to the same value.
 dec:=json.NewDecoder(bytes.NewReader(b))
 if _,e:=dec.Token();e!=nil{return "",nil,e}
 n:=0
 for dec.More(){k,e:=dec.Token();if e!=nil{return "",nil,e};if k=="window-mode"{n++};var v json.RawMessage;if e=dec.Decode(&v);e!=nil{return "",nil,e}}
 if n!=1{return "",nil,chimeErr("DISPLAY_CONFIG_DUPLICATE")}
 return mode,matches[0][2:4],nil
}
func chimeReadDisplayFile(path string,limit int64)([]byte,error){
 st,e:=os.Lstat(path);if e!=nil{return nil,e}
 if !st.Mode().IsRegular()||st.Size()>limit{return nil,chimeErr("DISPLAY_FOREIGN_FILE")}
 return os.ReadFile(path)
}
func chimeModeReplace(b []byte,span []int,mode string)[]byte{
 r:=append([]byte(nil),b[:span[0]]...);r=append(r,mode...);return append(r,b[span[1]:]...)
}
func chimeRestoreDisplay(root,side string)(string,error){
 journal:=filepath.Join(side,chimeDisplayJournal)
 b,e:=chimeReadDisplayFile(journal,4096)
 if os.IsNotExist(e){return "no-transaction",nil};if e!=nil{return "",e}
 var x chimeDisplayTxn
 if json.Unmarshal(b,&x)!=nil||x.Schema!=chimeDisplaySchema||!chimeKnownMode(x.Original)||(x.Applied!="Windowed"&&x.Applied!="Borderless")||x.Original==x.Applied{return "",chimeErr("DISPLAY_JOURNAL_INVALID")}
 p:=filepath.Join(root,"config.json");config,e:=chimeReadDisplayFile(p,chimeDisplayLimit);if e!=nil{return "",e}
 mode,span,e:=chimeModeField(config);if e!=nil{return "",e}
 status:="user-changed"
 if mode==x.Applied{
  if e=chimeAtomic(p,chimeModeReplace(config,span,x.Original));e!=nil{return "",e}
  status="restored"
 }else if mode==x.Original{status="already-restored"}
 if e=os.Remove(journal);e!=nil{return status,e}
 return status,nil
}
func chimeBeginDisplay(root,side,preferred string)chimeDisplayReport{
 r:=chimeDisplayReport{Requested:preferred,Status:"unchanged"}
 fail:=func(e error)chimeDisplayReport{r.Status="unavailable";r.Error=e.Error();return r}
 if _,e:=chimeRestoreDisplay(root,side);e!=nil{return fail(e)}
 p:=filepath.Join(root,"config.json")
 b,e:=chimeReadDisplayFile(p,chimeDisplayLimit);if e!=nil{return fail(e)}
 mode,span,e:=chimeModeField(b);if e!=nil{return fail(e)}
 r.Original,r.Effective=mode,mode
 target:=preferred
 if target=="auto"{target=mode;if mode=="Fullscreen"{target="Borderless"}}
 if target=="original"||target==mode{return r}
 if target!="Windowed"&&target!="Borderless"{return fail(chimeErr("DISPLAY_BAD_PREFERENCE"))}
 x:=chimeDisplayTxn{chimeDisplaySchema,mode,target}
 journal:=filepath.Join(side,chimeDisplayJournal)
 if _,e=os.Lstat(journal);!os.IsNotExist(e){return fail(chimeErr("DISPLAY_JOURNAL_EXISTS"))}
 j,e:=json.Marshal(x);if e!=nil{return fail(e)}
 if e=chimeAtomic(journal,j);e!=nil{return fail(e)}
 if e=chimeAtomic(p,chimeModeReplace(b,span,target));e!=nil{return fail(e)}
 check,e:=chimeReadDisplayFile(p,chimeDisplayLimit);if e!=nil{return fail(e)}
 actual,_,e:=chimeModeField(check);if e!=nil{return fail(e)}
 if actual!=target{return fail(chimeErr("DISPLAY_MODE_VERIFY"))}
 r.Changed=true;r.Effective=actual;r.Status="temporary-mode-applied";return r
}
