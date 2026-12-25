//go:build windows

package main
import(
 "bufio"
 "context"
 "encoding/json"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
 "syscall"
 "time"
)
func chimeRunOPUS(ctx context.Context,worker,cache string,q *chimeQueue,ready func())error{
 tasks:=q.remaining();if len(tasks)==0{return nil}
 if e:=os.Mkdir(cache,0700);e!=nil&&!os.IsExist(e){return e}
 st,e:=os.Lstat(cache);if e!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return chimeErr("OPUS_CACHE_PATH")}
 // The bundled worker's existing six-item UTF-8 protocol is reused; it
 // is not started as the Siglus game adapter. No port or network connection.
 cmd:=exec.CommandContext(ctx,worker,"--siglus-batch","--siglus-cache-root",cache)
 cmd.Dir=filepath.Dir(worker);cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000|0x00004000}
 stdin,e:=cmd.StdinPipe();if e!=nil{return e}
 stdout,e:=cmd.StdoutPipe();if e!=nil{return e};cmd.Stderr=io.Discard
 if e=cmd.Start();e!=nil{return chimeErr("OPUS_START")}
 closed:=false
 defer func(){if !closed{_ = stdin.Close();_ = cmd.Process.Kill();_ = cmd.Wait()}}()
 r:=bufio.NewReaderSize(stdout,2<<20)
 request:=func(items []chimeTask)([]chimeReply,error){
  raw,e:=json.Marshal(struct{Items []chimeTask `json:"items"`}{items});if e!=nil{return nil,e}
  if _,e=stdin.Write(append(raw,'\n'));e!=nil{return nil,chimeErr("OPUS_WRITE")}
  reply:=make(chan struct{r []chimeReply;e error},1)
  go func(){v,e:=chimeReadReply(r,items);reply<-struct{r []chimeReply;e error}{v,e}}()
  select{
  case v:=<-reply:if v.e!=nil{return nil,chimeErr("OPUS_RESPONSE")};return v.r,nil
  case <-ctx.Done():return nil,ctx.Err()
  case <-time.After(120*time.Second):return nil,chimeErr("OPUS_TIMEOUT")
  }
 }
 for i:=0;i<len(tasks);i+=6{
  if ctx.Err()!=nil{return ctx.Err()}
  batch:=tasks[i:min(i+6,len(tasks))];replies,e:=request(batch);if e!=nil{return e}
  ready()
  for j,t:=range batch{
   a:=replies[j]
   // A rejected multiline message is retried on its independent lines.
   // Keep all line separators intact; publish only complete validated text.
   if (a.Error!=""||!chimeValidTarget(t.Text,a.Translated))&&strings.Contains(t.Text,"\n"){
    parts:=strings.Split(t.Text,"\n");ok:=true
    for k,part:=range parts{
     if !chimeVisible(part){continue}
     cr:=strings.HasSuffix(part,"\r");if cr{part=strings.TrimSuffix(part,"\r")}
     single,e:=request([]chimeTask{{ID:t.ID,Text:part}});if e!=nil{return e}
     if single[0].Error!=""||!chimeValidTarget(part,single[0].Translated){ok=false;break}
     parts[k]=single[0].Translated;if cr{parts[k]+="\r"}
    }
    if ok{candidate:=strings.Join(parts,"\n");if chimeValidTarget(t.Text,candidate){a=chimeReply{ID:t.ID,Translated:candidate}}}
   }
   if e=q.commit(t,a);e!=nil{return e}
  }
  if e=q.journal.Sync();e!=nil{return e}
 }
 _ = stdin.Close();e=cmd.Wait();closed=true
 if e!=nil{return chimeErr("OPUS_EXIT")};return nil
}
