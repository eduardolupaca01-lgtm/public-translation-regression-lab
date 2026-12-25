//go:build windows

package main

import (
 "context"
 "encoding/json"
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
 "sync/atomic"
 "time"
)

type chimeSession3 struct {
 Schema string `json:"schema"`
 Motor int `json:"motor"`
 Revision string `json:"revision"`
 State string `json:"state"`
 Mode string `json:"mode"`
 Entries int `json:"catalog_entries"`
 Prepared int `json:"prepared"`
 CatalogSHA string `json:"catalog_sha256"`
 PackSHA string `json:"pack_sha256,omitempty"`
 PreviousPack string `json:"previous_pack,omitempty"`
 RuntimeConfirmed bool `json:"presentation_verified"`
 OPUS bool `json:"opus_active"`
 F10 bool `json:"f10_active"`
 Error string `json:"error,omitempty"`
 Started int64 `json:"started_unix"`
 Counts chimeCounts `json:"counts"`
 Failures map[string]int `json:"failure_reasons,omitempty"`
 OPUSState string `json:"opus_state,omitempty"`
 ReloadRequired bool `json:"reload_required"`
 NativeReplacements int `json:"native_replacements"`
 PID int `json:"pid,omitempty"`
}
func chimeStatusDir(root string)(string,error){
 for _,part:=range []string{"IA Traductora",".local","CHIME"}{
  root=filepath.Join(root,part)
  if e:=os.Mkdir(root,0700);e!=nil&&!os.IsExist(e){return "",e}
  s,e:=os.Lstat(root);if e!=nil||!s.IsDir()||s.Mode()&os.ModeSymlink!=0{return "",chimeErr("DIAG_PATH")}
 }
 return root,nil
}
func chimeWriteStatus(root string,s chimeSession3)error{
 dir,e:=chimeStatusDir(root);if e!=nil{return e}
 dest:=filepath.Join(dir,"diagnostico.json")
 if st,e:=os.Lstat(dest);e==nil&&!st.Mode().IsRegular(){return chimeErr("DIAG_FOREIGN")}
 b,e:=json.MarshalIndent(s,"","  ");if e!=nil{return e}
 tmp,e:=os.CreateTemp(dir,".status-*.tmp");if e!=nil{return e}
 name:=tmp.Name();defer os.Remove(name)
 if _,e=tmp.Write(b);e!=nil{tmp.Close();return e}
 if e=tmp.Close();e!=nil{return e}
 return os.Rename(name,dest)
}
func chimeLaunch(root,exe,mode string,v chimeVariantSet)error{
 prev,e:=chimeOwnedPack(root,v);if e!=nil{return e}
 s:=chimeSession3{Schema:"ia-chime-presentation-v5",Motor:21,Revision:chimeRevision3,State:"preparing",Mode:mode,Entries:v.Entries,CatalogSHA:v.SourceSHA,PreviousPack:prev,Started:time.Now().Unix()}
 if mode=="fixed"{s.Prepared=v.Changed;s.PackSHA=chimeSHA(v.Fixed)}
 if mode=="stable"{s.Prepared=v.StableChanged;s.PackSHA=chimeSHA(v.Stable)}
 if mode=="identity"{s.PackSHA=chimeSHA(v.Original)}
 finish:=func(state string,err error){s.State=state;if err!=nil{s.Error=err.Error()};_ = chimeWriteStatus(root,s)}
 if e=chimeWriteStatus(root,s);e!=nil{return e}
 if e=probeGameClosed();e!=nil{finish("error",e);return e}
 if e=chimeSelectPack(root,mode,v);e!=nil{finish("error",e);return e}
 s.State="prepared-render-pending";if e=chimeWriteStatus(root,s);e!=nil{return e}
 cmd:=exec.Command(exe);cmd.Dir=root
 if e=cmd.Start();e!=nil{finish("launch-error",e);if probeGameClosed()==nil{_ = chimeSelectPack(root,"original",v)};return e}
 finish("running-render-pending",nil)
 e=cmd.Wait()
 // The original may hand off execution to another process. Never remove an
 // in-use package; a subsequent launch can identify it exactly and recover.
 if probeGameClosed()==nil{
  if clean:=chimeSelectPack(root,"original",v);clean!=nil{finish("cleanup-pending",clean);return clean}
  finish("exited-restored",e)
 }else{finish("handoff-pending",e)}
 return e
}
func main(){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 if len(os.Args)==2&&os.Args[1]=="--version"{return}
 self,e:=os.Executable();if e!=nil{probeError(e);return}
 root:=filepath.Dir(self);exe:=filepath.Join(root,"ReZERO-TPT.exe")
 release,e:=chimeLock(root);if e!=nil{probeError(e);return};defer release()
 if e=probeGameClosed();e!=nil{probeError(e);return}
 if e=chimeProbeCheckExe(exe);e!=nil{probeError(e);return}
 v,e:=chimeVariants(root);if e!=nil{probeError(e);return}
 mode:="full"
 prepare:=chimeKey(0x10)
 if len(os.Args)==2{
  switch os.Args[1]{case "--preparar":prepare=true;case "--fijo":mode="fixed";case "--estable":mode="stable";case "--identidad":mode="identity";case "--original":mode="original";case "--restaurar":
   if e=chimeSelectPack(root,"original",v);e!=nil{probeError(e);return}
   probeMessage("Paquete propio retirado; se conserva el juego original.",0x40);return
  default:probeError(chimeErr("BAD_ARGUMENT"));return}
 }else if len(os.Args)!=1{probeError(chimeErr("BAD_ARGUMENT"));return
 }
 if mode=="full"{if e=chimeFullLaunch(root,exe,v,prepare);e!=nil{probeError(e)};return}
 if e=chimeLaunch(root,exe,mode,v);e!=nil{probeError(e)}
}

func chimeFullLaunch(root,exe string,v chimeVariantSet,prepare bool)error{
 side,e:=chimeStatusDir(root);if e!=nil{return e}
 source,e:=chimeSourceMO(filepath.Join(root,chimeProbeBase));if e!=nil{return e}
 if chimeSHA(source)!=v.SourceSHA{return chimeErr("SOURCE_CHANGED")}
 q,e:=chimeQueueFromMO(source);if e!=nil{return e}
 if e=q.openMemory(side);e!=nil{return e};defer q.journal.Close()
 prev,e:=chimeOwnedPack(root,v);if e!=nil{return e}
 s:=chimeSession3{Schema:"ia-chime-presentation-v5",Motor:21,Revision:chimeRevision3,State:"preparing",Mode:"full",Entries:v.Entries,CatalogSHA:v.SourceSHA,PreviousPack:prev,Started:time.Now().Unix(),OPUSState:"starting"}
 var opusReady atomic.Bool
 ctx,cancel:=context.WithCancel(context.Background());defer cancel()
 done:=make(chan error,1)
 worker,e:=chimeVerifyEngine(side)
 if e!=nil{s.OPUSState="invalid";s.Error=e.Error();_ = chimeWriteStatus(root,s);return e}
 if q.count().Pending==0{done<-nil}else{
  go func(){done<-chimeRunOPUS(ctx,worker,filepath.Join(side,"opus-cache-"+v.SourceSHA),q,func(){opusReady.Store(true)})}()
 }
 opusFinished:=false
 accept:=func(e error){opusFinished=true;if e!=nil&&ctx.Err()==nil{s.OPUSState="worker-error";s.Error=e.Error()}else if ctx.Err()!=nil{s.OPUSState="paused"}else{s.OPUSState="complete"}}
 write:=func(){s.Counts=q.count();s.Counts.Applied=s.Prepared;s.OPUS=opusReady.Load();if s.OPUS&&s.OPUSState=="starting"{s.OPUSState="ready"};s.ReloadRequired=s.Counts.Ready>s.Prepared;s.Failures=q.failures();_ = chimeWriteStatus(root,s)}
 // Persist last completed batches even if the game closes before the rest.
 defer func(){cancel();if !opusFinished{accept(<-done)}}()
 var prepHUD *chimeHUD
 if prepare{prepHUD=chimeNewHUD(q,&opusReady,true);time.Sleep(200*time.Millisecond);if !prepHUD.available.Load(){prepHUD.close();prepHUD=nil;prepare=false}}
 limit:=15*time.Second;if q.count().Cached>0{limit=500*time.Millisecond};timer:=time.NewTimer(limit);defer timer.Stop()
 tick:=time.NewTicker(time.Second);defer tick.Stop()
 write()
 if prepare{
 waiting:for{
   select{case err:=<-done:accept(err);break waiting;case <-prepHUD.skip:break waiting;case <-tick.C:write()}
  }
  prepHUD.close()
 }else{
  waiting:for{
   select{case err:=<-done:accept(err);break waiting;case <-timer.C:break waiting;case <-tick.C:write()}
  }
 }
 _,targets:=q.snapshot()
 v.Full,s.Prepared,e=chimeBuildFull(source,targets);if e!=nil{s.State="pack-error";s.Error=e.Error();write();return e}
 s.PackSHA=chimeSHA(v.Full)
 if e=probeGameClosed();e!=nil{return e}
 if e=chimeSelectPack(root,"full",v);e!=nil{s.State="pack-error";s.Error=e.Error();write();return e}
 s.State="prepared-render-pending";write()
 cmd:=exec.Command(exe);cmd.Dir=root
 if e=cmd.Start();e!=nil{s.State="launch-error";s.Error=e.Error();write();if probeGameClosed()==nil{_ = chimeSelectPack(root,"original",v)};return e}
 hud:=chimeNewHUD(q,&opusReady,false);hud.pid.Store(uint32(cmd.Process.Pid));hud.applied.Store(int64(s.Prepared));defer hud.close()
 s.PID=cmd.Process.Pid;s.State="running-render-pending";write()
 gameDone:=make(chan error,1);go func(){gameDone<-cmd.Wait()}()
 gameLoop:for{
  select{
  case e=<-gameDone:break gameLoop
  case err:=<-done:accept(err);write()
  case <-tick.C:s.F10=hud.available.Load();write()
  }
 }
 cancel()
 if !opusFinished{accept(<-done)}
 if probeGameClosed()==nil{
  if clean:=chimeSelectPack(root,"original",v);clean!=nil{s.State="cleanup-pending";s.Error=clean.Error();write();return clean}
  s.State="exited-restored"
 }else{s.State="handoff-pending"}
 s.F10=hud.available.Load()
 if e!=nil{s.Error=e.Error()};write()
 if data,err:=json.MarshalIndent(q.failureDetails(),"","  ");err==nil{_ = chimeAtomic(filepath.Join(side,"fallos-catalogo.json"),data)}
 return e
}
