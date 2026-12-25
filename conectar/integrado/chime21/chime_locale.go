package main

// Shared OPUS worker protocol and per-catalog translation journal. No game
// text is included. The English catalogue's values are the source language;
// the original Japanese lookup keys and all controls are immutable.
import (
 "bufio"
 "encoding/json"
 "errors"
 "io"
 "os"
 "path/filepath"
 "regexp"
 "sort"
 "strings"
 "sync"
 "unicode"
 "unicode/utf8"
)

const chimeMemorySchema = "chime-opus-v1"
const chimeMaxJournal = 96<<20
var chimeControls=regexp.MustCompile("\\r\\n|\\r|\\n|\\t|\\x00|\\\\[A-Za-z]+(\\[[^\\]\\r\\n]*\\])?|\\\\.|%[0-9]*\\$?[+#0\\- ]*([0-9]+)?(\\.[0-9]+)?[hlLzjt]*[diuoxXfFeEgGaAcspn%]|\\{[^{}\\r\\n]{1,80}\\}|<[^<>\\r\\n]{1,80}>")
var chimeDictionary=map[string]string{
 "NEW GAME":"NUEVA PARTIDA","LOAD GAME":"CARGAR PARTIDA","OPTIONS":"OPCIONES","QUIT":"SALIR","Load Game":"Cargar partida","Save Game":"Guardar partida","YES":"SÍ","NO":"NO",
 "Save":"Guardar","Load":"Cargar","Options":"Opciones","Quit":"Salir","Back":"Atrás",
 "Cancel":"Cancelar","Menu":"Menú","Backlog":"Registro","Help":"Ayuda","Skip":"Saltar",
 "Auto":"Auto","BGM":"BGM","New Game":"Nueva partida","Continue":"Continuar","Settings":"Configuración",
 "Config":"Configuración","Configuration":"Configuración","Title":"Título","Yes":"Sí","No":"No",
 "OK":"Aceptar","Confirm":"Confirmar","Return":"Volver","Exit":"Salir","Start":"Iniciar",
 "Language":"Idioma","English":"Inglés","Japanese":"Japonés","Voice":"Voz","Sound":"Sonido",
 "Music":"Música","Text Speed":"Velocidad del texto","Volume":"Volumen","Window":"Ventana",
 "Full Screen":"Pantalla completa","Fullscreen":"Pantalla completa","Default":"Predeterminado",
 "Reset":"Restablecer","Next":"Siguiente","Previous":"Anterior","On":"Activado","Off":"Desactivado",
 "History":"Historial","Gallery":"Galería","Chapter":"Capítulo","Items":"Objetos","Status":"Estado",
}
type chimeTask struct { ID int `json:"id"`; Text string `json:"text"`; Count int `json:"-"` }
type chimeReply struct { ID int `json:"id"`; Translated string `json:"translated"`; Error string `json:"error"` }
type chimeMemoryRecord struct { Key string `json:"key"`; Target string `json:"target,omitempty"`; Reason string `json:"reason,omitempty"`; Attempts int `json:"attempts,omitempty"` }
type chimeCounts struct {
 Entries int `json:"entries"`; Indexed int `json:"indexed"`; Unique int `json:"unique"`; Preserved int `json:"preserved"`
 Cached int `json:"cached"`; New int `json:"new"`; Dictionary int `json:"dictionary"`
 Ready int `json:"ready_changed"`; Unchanged int `json:"unchanged"`; Pending int `json:"pending"`; Rejected int `json:"rejected"`; Applied int `json:"applied"`
}
type chimeQueue struct {
 mu sync.Mutex
 source []byte
 tasks []chimeTask
 records map[string]chimeMemoryRecord
 counts chimeCounts
 journal *os.File
 sourceSHA string
 // All task counts are catalogue entries, not model chunks.
}
func chimeVisible(s string)bool{
 for _,r:=range chimeControls.ReplaceAllString(s,""){if unicode.IsLetter(r){return true}}
 return false
}
func chimeValidTarget(src,dst string)bool{
 if dst==""||!utf8.ValidString(dst)||len(dst)>max(512,len(src)*8)||strings.ContainsRune(dst,'\ufffd'){return false}
 a,b:=chimeControls.FindAllString(src,-1),chimeControls.FindAllString(dst,-1)
 if len(a)!=len(b){return false}
 for i:=range a{if a[i]!=b[i]{return false}}
 for _,r:=range dst{if unicode.IsControl(r)&&r!='\r'&&r!='\n'&&r!='\t'&&r!=0{return false}}
 return strings.TrimSpace(dst)!=""&&chimeVisible(dst)
}
func chimeQueueFromMO(source []byte)(*chimeQueue,error){
 m,e:=chimeReadMO(source);if e!=nil{return nil,e}
 q:=&chimeQueue{source:source,sourceSHA:chimeSHA(source),records:map[string]chimeMemoryRecord{}}
 q.counts.Entries=m.Keys
 order:=chimeMOOrder(source);n,vo:=int(order.Uint32(source[8:12])),int(order.Uint32(source[16:20]))
 seen:=map[string]int{}
 for i:=1;i<n;i++{
  p:=vo+8*i;l,o:=int(order.Uint32(source[p:p+4])),int(order.Uint32(source[p+4:p+8]));v:=string(source[o:o+l])
  if !chimeVisible(v){q.counts.Preserved++;continue}
  if ix,ok:=seen[v];ok{q.tasks[ix].Count++;continue}
  seen[v]=len(q.tasks);q.tasks=append(q.tasks,chimeTask{ID:i,Text:v,Count:1})
 }
 // UI and short labels first, then the original catalogue order. Every
 // visible entry, including multiline dialogues, remains in the queue.
 sort.SliceStable(q.tasks,func(i,j int)bool{
  rank:=func(s string)int{if _,ok:=chimeDictionary[s];ok{return 0};if !strings.ContainsAny(s,"\r\n")&&utf8.RuneCountInString(s)<=40{return 1};return 2}
  return rank(q.tasks[i].Text)<rank(q.tasks[j].Text)
 })
 q.counts.Unique=len(q.tasks);q.counts.Indexed=m.Keys-q.counts.Preserved;q.counts.Pending=q.counts.Indexed
 for _,t:=range q.tasks{if v,ok:=chimeDictionary[t.Text];ok&&chimeValidTarget(t.Text,v){q.records[chimeSHA([]byte(t.Text))]=chimeMemoryRecord{Target:v};q.counts.Dictionary+=t.Count;q.counts.Pending-=t.Count;if v==t.Text{q.counts.Unchanged+=t.Count}else{q.counts.Ready+=t.Count}}}
 return q,nil
}
func chimeAtomic(path string,data []byte)error{
 if s,e:=os.Lstat(path);e==nil&&!s.Mode().IsRegular(){return chimeErr("FOREIGN_FILE")}else if e!=nil&&!os.IsNotExist(e){return e}
 f,e:=os.CreateTemp(filepath.Dir(path),".chime-*.tmp");if e!=nil{return e};name:=f.Name();defer os.Remove(name)
 if _,e=f.Write(data);e!=nil{f.Close();return e};if e=f.Sync();e!=nil{f.Close();return e};if e=f.Close();e!=nil{return e}
 return os.Rename(name,path)
}
func (q *chimeQueue) openMemory(dir string)error{
 path:=filepath.Join(dir,"memoria-"+chimeMemorySchema+"-"+q.sourceSHA+".jsonl")
 if s,e:=os.Lstat(path);e==nil{
  if !s.Mode().IsRegular()||s.Size()>chimeMaxJournal{return chimeErr("MEMORY_FILE")}
  f,e:=os.Open(path);if e!=nil{return e}
  r:=bufio.NewReader(f);var good int64
  for{line,e:=r.ReadBytes('\n');if e==io.EOF{break};if e!=nil{f.Close();return e}
   if len(line)>1<<20{f.Close();return chimeErr("MEMORY_RECORD_LIMIT")}
   var rec chimeMemoryRecord;if json.Unmarshal(line,&rec)!=nil||len(rec.Key)!=64{f.Close();return chimeErr("MEMORY_RECORD")}
   q.records[rec.Key]=rec;good+=int64(len(line))
  };f.Close()
  // Checkpoint survives an interrupted last append.
  if good!=s.Size(){if e=os.Truncate(path,good);e!=nil{return e}}
 }else if !os.IsNotExist(e){return e}
 // Revalidate records against the original text, never trust a stale target.
 for _,t:=range q.tasks{
  key:=chimeSHA([]byte(t.Text));rec,ok:=q.records[key];if !ok{continue}
  if v,ok:=chimeDictionary[t.Text];ok&&chimeValidTarget(t.Text,v){q.records[key]=chimeMemoryRecord{Target:v};continue}
  if rec.Target!=""&&chimeValidTarget(t.Text,rec.Target){q.counts.Cached+=t.Count;q.counts.Pending-=t.Count;if rec.Target==t.Text{q.counts.Unchanged+=t.Count}else{q.counts.Ready+=t.Count}
  }else{delete(q.records,key)} // Retry rejected entries on each new session.
 }
 f,e:=os.OpenFile(path,os.O_CREATE|os.O_APPEND|os.O_WRONLY,0600);if e!=nil{return e};q.journal=f;return nil
}
func (q *chimeQueue) snapshot()(chimeCounts,map[string]string){
 q.mu.Lock();defer q.mu.Unlock()
 m:=map[string]string{};c:=q.counts
 for _,t:=range q.tasks{if rec,ok:=q.records[chimeSHA([]byte(t.Text))];ok&&rec.Target!=""&&rec.Target!=t.Text&&chimeValidTarget(t.Text,rec.Target){m[t.Text]=rec.Target;c.Applied+=t.Count}}
 return c,m
}
func (q *chimeQueue) count()chimeCounts{q.mu.Lock();defer q.mu.Unlock();return q.counts}
func (q *chimeQueue) remaining()[]chimeTask{
 q.mu.Lock();defer q.mu.Unlock();var out []chimeTask
 for _,t:=range q.tasks{if _,ok:=q.records[chimeSHA([]byte(t.Text))];!ok{out=append(out,t)}}
 return out
}
func (q *chimeQueue) commit(t chimeTask,reply chimeReply)error{
 q.mu.Lock();defer q.mu.Unlock()
 k:=chimeSHA([]byte(t.Text));if _,ok:=q.records[k];ok{return nil}
 rec:=chimeMemoryRecord{Key:k,Attempts:1}
 if reply.Error==""&&chimeValidTarget(t.Text,reply.Translated){rec.Target=reply.Translated
 }else{rec.Reason=reply.Error;if rec.Reason==""{rec.Reason="IA_CHIME_CONTROL_OR_TARGET_INVALID"};if len(rec.Reason)>120{rec.Reason="IA_CHIME_WORKER_REJECTED"};for _,c:=range rec.Reason{if !((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='_'||c=='-'){rec.Reason="IA_CHIME_WORKER_REJECTED";break}}}
 b,e:=json.Marshal(rec);if e!=nil{return e}
 if q.journal==nil{return errors.New("IA_CHIME_NO_MEMORY")}
 if _,e=q.journal.Write(append(b,'\n'));e!=nil{return e}
 q.records[k]=rec;q.counts.Pending-=t.Count
 if rec.Target!=""{q.counts.New+=t.Count;if rec.Target==t.Text{q.counts.Unchanged+=t.Count}else{q.counts.Ready+=t.Count}}else{q.counts.Rejected+=t.Count}
 return nil
}
func (q *chimeQueue) failures()map[string]int{
 q.mu.Lock();defer q.mu.Unlock();out:=map[string]int{}
 for _,t:=range q.tasks{if rec,ok:=q.records[chimeSHA([]byte(t.Text))];ok&&rec.Target==""&&rec.Reason!=""{out[rec.Reason]+=t.Count}}
 return out
}
func chimeBuildFull(source []byte,targets map[string]string)([]byte,int,error){
 for a,b:=range targets{if !chimeValidTarget(a,b){return nil,0,chimeErr("FULL_TARGET_INVALID")}}
 fixed,n,e:=chimeOrderedTargets(source,targets,false);if e!=nil{return nil,0,e}
 pack,e:=chimeProbeMakeArchive(fixed);return pack,n,e
}
func chimeReadReply(r *bufio.Reader,items []chimeTask)([]chimeReply,error){
 line,e:=r.ReadSlice('\n');if e!=nil{return nil,e}
 var msg struct{Results []chimeReply `json:"results"`}
 if json.Unmarshal(line,&msg)!=nil||len(msg.Results)!=len(items){return nil,chimeErr("OPUS_PROTOCOL")}
 byID:=map[int]chimeReply{}
 for _,v:=range msg.Results{if _,ok:=byID[v.ID];ok{return nil,chimeErr("OPUS_DUPLICATE_ID")};byID[v.ID]=v}
 out:=make([]chimeReply,len(items))
 for i,t:=range items{v,ok:=byID[t.ID];if !ok{return nil,chimeErr("OPUS_UNKNOWN_ID")};out[i]=v}
 return out,nil
}

func (q *chimeQueue) failureDetails()[]map[string]any{
 q.mu.Lock();defer q.mu.Unlock();out:=[]map[string]any{}
 for _,t:=range q.tasks{if rec,ok:=q.records[chimeSHA([]byte(t.Text))];ok&&rec.Target==""&&rec.Reason!=""{out=append(out,map[string]any{"resource":"locale/en.mo","entry_index":t.ID,"occurrences":t.Count,"source_sha256":chimeSHA([]byte(t.Text)),"reason":rec.Reason})}}
 return out
}

// Per-entry queue state, including rejected entries, without exporting dialogue.
func(q *chimeQueue) pendingDetails()[]map[string]any{
 q.mu.Lock();defer q.mu.Unlock();out:=[]map[string]any{}
 for _,t:=range q.tasks{
  key:=chimeSHA([]byte(t.Text));rec,ok:=q.records[key]
  state:="PENDING_OPUS"
  if ok{if rec.Target!=""{continue};if rec.Reason!=""{state=rec.Reason}}
  out=append(out,map[string]any{"resource":"locale/en.mo","entry_index":t.ID,"occurrences":t.Count,"source_sha256":key,"reason":state})
 }
 return out
}
