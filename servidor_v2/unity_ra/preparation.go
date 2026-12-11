package unityra

import (
 "context"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "sort"
 "strings"
 "time"
 "unicode/utf8"
)

const PreparationSeconds=25
const maxPlanBytes=16<<20
const maxPlanUnits=100000
const maxEngineBytes=int64(900<<20)

type PreparationUnit struct{
 Resource string `json:"resource"`
 Context string `json:"context"`
 Locale string `json:"locale"`
 Text string `json:"text"`
 Spanish string `json:"spanish"`
 ResourceSHA string `json:"resource_sha256"`
 Priority int `json:"priority"`
}
type PreparationPlan struct{
 Schema string `json:"schema"`
 GameSHA string `json:"game_sha256"`
 InventoryState string `json:"inventory_state"`
 StartupSeconds int `json:"startup_seconds"`
 Candidates int `json:"candidates"`
 Skipped int `json:"skipped"`
 Limited bool `json:"limited"`
 Units []PreparationUnit `json:"units"`
 OmittedReasons map[string]int `json:"omitted_reasons"`
}

func preparationPriority(u Unit)int{
 // A static hint, not proof of the first scene. The live client can
 // promote exact entries to higher priority as they become visible.
 s:=strings.ToLower(u.Resource+" "+u.Context)
 for _,hint:=range []string{"menu","title","intro","prologue","opening","tutorial","start","boot","first","chapter1","chapter_1"}{if strings.Contains(s,hint){return 10}}
 for _,hint:=range []string{"dialog","scenario","story","messages","choice","localization","locales"}{if strings.Contains(s,hint){return 20}}
 return 30
}
func validPreparationText(s string)bool{
 if !utf8.ValidString(s)||len(s)>7200||utf8.RuneCountInString(s)>1800||!usable(s){return false}
 for _,r:=range s{if r<32&&r!='\r'&&r!='\n'&&r!='\t'||r==127{return false}}
 return true
}
func BuildPreparationPlan(inv Inventory,gameSHA string)(PreparationPlan,error){
 p:=PreparationPlan{Schema:"unity-ra-preparation-v1",GameSHA:gameSHA,InventoryState:inv.State,StartupSeconds:PreparationSeconds,Candidates:len(inv.Units),Units:[]PreparationUnit{},OmittedReasons:map[string]int{}}
 if !validDigest(gameSHA)||(inv.State!="surveyed"&&inv.State!="partial")||len(inv.Units)>maxScanUnits{return p,errors.New("PREPARATION_INVENTORY_INVALID")}
 entries:=make([]PreparationUnit,0,len(inv.Units))
 // An undetermined Latin or Han string is not automatically English or
 // Japanese. The future native adapter can supply its real locale.
 for _,u:=range inv.Units{
  if u.Locale!="en"&&u.Locale!="ja"{p.Skipped++;p.OmittedReasons["language"]++;continue}
  if !validNodeName(u.Resource)||len(u.Resource)>2048||u.Context==""||len(u.Context)>4096||strings.ContainsRune(u.Context,0)||!validDigest(u.SHA256)||!validPreparationText(u.Text){p.Skipped++;p.OmittedReasons["text_or_identity"]++;continue}
  es:=u.Spanish;if es!=""&&!validPreparationText(es){es=""}
  entries=append(entries,PreparationUnit{u.Resource,u.Context,u.Locale,u.Text,es,u.SHA256,preparationPriority(u)})
 }
 sort.Slice(entries,func(i,j int)bool{
  a,b:=entries[i],entries[j];if a.Priority!=b.Priority{return a.Priority<b.Priority}
  if a.Resource!=b.Resource{return a.Resource<b.Resource};if a.Context!=b.Context{return a.Context<b.Context};if a.Locale!=b.Locale{return a.Locale<b.Locale};if a.ResourceSHA!=b.ResourceSHA{return a.ResourceSHA<b.ResourceSHA};if a.Text!=b.Text{return a.Text<b.Text}
  return a.Spanish<b.Spanish
 })
 type identity struct{Resource,Context,Locale,Text,Digest string}
 seen:=map[identity]int{}
 budget:=maxPlanBytes-2048
 for _,u:=range entries{
  k:=identity{u.Resource,u.Context,u.Locale,u.Text,u.ResourceSHA}
  if index,ok:=seen[k];ok{
   // Conflicting authored translations are not silently preferred.
   if p.Units[index].Spanish!=u.Spanish{p.Units[index].Spanish=""}
   p.Skipped++;p.OmittedReasons["duplicate"]++;continue
  }
  raw,e:=json.Marshal(u);if e!=nil{return p,e}
  if len(p.Units)>=maxPlanUnits||len(raw)+1>budget{p.Limited=true;p.Skipped++;p.OmittedReasons["budget"]++;continue}
  budget-=len(raw)+1;seen[k]=len(p.Units);p.Units=append(p.Units,u)
 }
 return p,nil
}

// The same worker and OPUS model files already packaged in Servidor.
// No downloads, second neural engine or arbitrary package paths.
type EngineSource struct{
 Name,SHA256 string
 Size int64
 Open func()(io.ReadCloser,error)
}
var modelAssets=[]string{"model.bin","config.json","source.spm","target.spm","shared_vocabulary.json","source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt","vocabulary.json"}
func IsEngineAssetName(name string)bool{
 if name=="IATraductora.exe"{return true}
 for _,lang:=range []string{"en","ja"}{for _,file:=range modelAssets{if name=="models/opus_"+lang+"_es/"+file{return true}}}
 return false
}
func ValidateEngineSources(sources []EngineSource)error{
 seen:=map[string]bool{};var total int64
 if len(sources)>19{return errors.New("PREPARATION_ENGINE_MANIFEST_INVALID")}
 for _,s:=range sources{
  if !IsEngineAssetName(s.Name)||seen[s.Name]||!validDigest(s.SHA256)||s.Size<=0||s.Size>maxEngineBytes-total||s.Open==nil{return errors.New("PREPARATION_ENGINE_MANIFEST_INVALID")}
  seen[s.Name]=true;total+=s.Size
 }
 if !seen["IATraductora.exe"]{return errors.New("PREPARATION_WORKER_MISSING")}
 for _,lang:=range []string{"en","ja"}{
  prefix:="models/opus_"+lang+"_es/"
  for _,n:=range []string{"model.bin","config.json","source.spm","target.spm","OPUS_LICENSE.txt"}{if !seen[prefix+n]{return errors.New("PREPARATION_MODEL_MISSING")}}
  if !seen[prefix+"shared_vocabulary.json"]&&!seen[prefix+"vocabulary.json"]&&!(seen[prefix+"source_vocabulary.json"]&&seen[prefix+"target_vocabulary.json"]){return errors.New("PREPARATION_VOCABULARY_MISSING")}
 }
 return nil
}
type preparationOwner struct{
 Schema string `json:"schema"`
 GameSHA string `json:"game_sha256"`
 Profile string `json:"profile"`
 DeploymentSHA string `json:"deployment_sha256"`
 PlanSHA string `json:"plan_sha256"`
 Engine map[string]string `json:"engine_sha256"`
}
func copyEngineSource(stage string,s EngineSource)error{
 dir:=filepath.Join(stage,"engine")
 if e:=ensureParents(dir,s.Name);e!=nil{return e}
 dest:=destination(dir,s.Name)
 exists,e:=verifiedExisting(dest,s.SHA256,s.Size,maxEngineBytes);if e!=nil{return errors.New("PREPARATION_ENGINE_EXISTING_CHANGED")}
 if exists{return nil}
 r,e:=s.Open();if e!=nil{return errors.New("PREPARATION_ENGINE_OPEN_FAILED")};defer r.Close()
 if e=publishVerified(dest,r,s.Size,s.SHA256);e!=nil{return errors.New("PREPARATION_ENGINE_SHA_MISMATCH")}
 return nil
}
func stagePreparation(stage,gameSHA,profile string,inv Inventory,sources []EngineSource)error{
 if !isDirectory(stage)||!validDigest(gameSHA)||!profileID.MatchString(profile){return errors.New("PREPARATION_STAGE_INVALID")}
 if e:=ValidateEngineSources(sources);e!=nil{return e}
 p,e:=BuildPreparationPlan(inv,gameSHA);if e!=nil{return e}
 raw,e:=json.Marshal(p);if e!=nil||len(raw)>maxPlanBytes{return errors.New("PREPARATION_PLAN_LIMIT")}
 dep,_,e:=digestFile(filepath.Join(stage,receiptName),maxReceipt);if e!=nil{return errors.New("PREPARATION_DEPLOYMENT_MISSING")}
 if e=ensureDirectory(filepath.Join(stage,"engine"));e!=nil{return errors.New("PREPARATION_ENGINE_DIRECTORY")}
 owner:=preparationOwner{"unity-ra-translation-owner-v1",gameSHA,profile,dep,sha(raw),map[string]string{}}
 ordered:=append([]EngineSource(nil),sources...);sort.Slice(ordered,func(i,j int)bool{return ordered[i].Name<ordered[j].Name})
 for _,s:=range ordered{owner.Engine[s.Name]=s.SHA256}
 data,e:=json.Marshal(owner);if e!=nil{return e}
 // Preflight every existing preparation artifact before copying missing
 // ones. A different model or resource plan requires explicit migration.
 for _,record:=range []struct{name string;data []byte}{{"preparation-v1.json",raw},{"translation-owner-v1.json",data}}{
  if _,e=verifiedExisting(filepath.Join(stage,record.name),sha(record.data),int64(len(record.data)),maxPlanBytes);e!=nil{return errors.New("PREPARATION_REVISION_CHANGED")}
 }
 for _,s:=range ordered{
  if _,e=verifiedExisting(destination(filepath.Join(stage,"engine"),s.Name),s.SHA256,s.Size,maxEngineBytes);e!=nil{return errors.New("PREPARATION_ENGINE_EXISTING_CHANGED")}
 }
 if e=verifyEngineTree(filepath.Join(stage,"engine"),owner.Engine);e!=nil{return e}
 for _,s:=range ordered{if e=copyEngineSource(stage,s);e!=nil{return e}}
 if e=publishOrVerify(filepath.Join(stage,"preparation-v1.json"),raw,maxPlanBytes);e!=nil{return errors.New("PREPARATION_PLAN_WRITE")}
 // The translation receipt is published last before loader activation.
 return publishOrVerify(filepath.Join(stage,"translation-owner-v1.json"),data,maxReceipt)
}
func InstallPrepared(exe string,a *AdapterPackage,sources []EngineSource)error{
 if e:=authorizedAdapter(a);e!=nil{return e}
 if e:=ValidateEngineSources(sources);e!=nil{return e}
 return installCore(exe,a,gameClosed,nil,func(stage,gameSHA string)error{
  ctx,cancel:=context.WithTimeout(context.Background(),30*time.Second);defer cancel()
  inv:=ScanResources(ctx,exe)
  if h,e:=checkGame(exe,a.pin);e!=nil||h!=gameSHA{return errors.New("GAME_CHANGED_DURING_PREPARATION")}
  return stagePreparation(stage,gameSHA,a.pin.ID,inv,sources)
 })
}
func readPreparationFile(path string,cap int64)([]byte,error){
 st,e:=safeStat(path);if e!=nil||!st.Mode().IsRegular()||st.Size()>cap{return nil,errors.New("PREPARATION_RECORD_UNAVAILABLE")}
 f,e:=os.Open(path);if e!=nil{return nil,e};defer f.Close()
 now,e:=f.Stat();if e!=nil||!os.SameFile(st,now){return nil,errors.New("PREPARATION_RECORD_CHANGED")}
 b,e:=io.ReadAll(io.LimitReader(f,cap+1));if e!=nil||int64(len(b))!=st.Size(){return nil,errors.New("PREPARATION_RECORD_CHANGED")}
 return b,nil
}
// Summary is read-only. The status file is the last report, not proof that
// a worker is still running. Do not leak text, credentials, paths or tokens.
func PreparationSummary(exe string)string{
 stage:=stagePath(filepath.Dir(exe));r,e:=readReceipt(stage);if e!=nil{return "[UNITY_RA_PREPARATION_NOT_AVAILABLE]"}
 raw,e:=readPreparationFile(filepath.Join(stage,"translation-owner-v1.json"),65536);if e!=nil{return "[UNITY_RA_PREPARATION_NOT_AVAILABLE]"}
 var owner preparationOwner
 if json.Unmarshal(raw,&owner)!=nil||owner.Schema!="unity-ra-translation-owner-v1"||owner.GameSHA!=r.GameSHA256||owner.Profile!=r.Profile||!validDigest(owner.PlanSHA){return "[UNITY_RA_PREPARATION_OWNER_INVALID]"}
 dep,_,e:=digestFile(filepath.Join(stage,receiptName),maxReceipt);if e!=nil||dep!=owner.DeploymentSHA{return "[UNITY_RA_PREPARATION_OWNER_INVALID]"}
 b,e:=readPreparationFile(filepath.Join(stage,"preparation-v1.json"),maxPlanBytes);if e!=nil||sha(b)!=owner.PlanSHA{return "[UNITY_RA_PREPARATION_PLAN_INVALID]"}
 var p PreparationPlan
 if json.Unmarshal(b,&p)!=nil||p.Schema!="unity-ra-preparation-v1"||p.GameSHA!=owner.GameSHA||p.StartupSeconds!=PreparationSeconds||p.Candidates<0||p.Skipped<0||len(p.Units)>maxPlanUnits||p.Skipped+len(p.Units)!=p.Candidates{return "[UNITY_RA_PREPARATION_PLAN_INVALID]"}
 out:=fmt.Sprintf("[UNITY_RA_PREPARATION_PLAN] Textos preparados para cola: %d | omitidos: %d | límite: %t | ventana inicial: %d s",len(p.Units),p.Skipped,p.Limited,p.StartupSeconds)
 data,e:=readPreparationFile(filepath.Join(stage,"translation-status-v1.json"),8192);if e!=nil{return out+"\r\n[UNITY_RA_OPUS_SESSION_NOT_OBSERVED]"}
 var s struct{
  Schema string `json:"schema"`
  GameSHA string `json:"game_sha256"`
  PlanSHA string `json:"plan_sha256"`
  State string `json:"state"`
  Prepared int `json:"prepared"`
  Hits int `json:"cache_hits"`
  Rejected int `json:"rejected"`
  Pending int `json:"pending"`
  CacheState string `json:"cache_state"`
  BackupState string `json:"backup_state"`
  StatusErrors int `json:"status_write_errors"`
  Presentation *struct{
   Backend string `json:"backend"`
   Observed int `json:"observed"`
   Applied int `json:"applied"`
   Excluded int `json:"excluded"`
   FontRejected int `json:"font_rejected"`
   Errors int `json:"errors"`
   StartupReleased bool `json:"startup_released"`
  } `json:"presentation"`
 }
 if json.Unmarshal(data,&s)!=nil||s.Schema!="unity-ra-status-v1"||s.GameSHA!=owner.GameSHA||s.PlanSHA!=owner.PlanSHA||s.Prepared<0||s.Hits<0||s.Rejected<0||s.Pending<0||s.Prepared>200000||s.Hits>200000||s.Rejected>200000||s.Pending>200000{return out+"\r\n[UNITY_RA_OPUS_STATUS_INVALID]"}
 switch s.State{case "preparing","background","idle","stopped","failed":default:return out+"\r\n[UNITY_RA_OPUS_STATUS_INVALID]"}
 out+=fmt.Sprintf("\r\n[UNITY_RA_OPUS_LAST_REPORT] %s | aceptados: %d | memoria: %d | rechazados: %d | pendientes: %d",s.State,s.Prepared,s.Hits,s.Rejected,s.Pending)
 if s.CacheState!=""||s.BackupState!=""{
  if (s.CacheState!="primary"&&s.CacheState!="recovered")||(s.BackupState!="not-written"&&s.BackupState!="verified"&&s.BackupState!="blocked")||s.StatusErrors<0||int64(s.StatusErrors)>2147483647{return out+"\r\n[UNITY_RA_RECOVERY_REPORT_INVALID]"}
  out+=fmt.Sprintf("\r\n[UNITY_RA_MEMORY_LAST_REPORT] memoria: %s | respaldo: %s | fallos de diagnóstico: %d",s.CacheState,s.BackupState,s.StatusErrors)
 }
 if n:=s.Presentation;n!=nil{
  valid:=n.Backend=="Mono"||n.Backend=="IL2CPP"
  for _,v:=range []int{n.Observed,n.Applied,n.Excluded,n.FontRejected,n.Errors}{if v<0||int64(v)>2147483647{valid=false}}
  if !valid{return out+"\r\n[UNITY_RA_PRESENTATION_REPORT_INVALID]"}
  out+=fmt.Sprintf("\r\n[UNITY_RA_PRESENTATION_LAST_REPORT] %s | observados: %d | aplicados: %d | excluidos: %d | fuente: %d | errores: %d | inicio liberado: %t",n.Backend,n.Observed,n.Applied,n.Excluded,n.FontRejected,n.Errors,n.StartupReleased)
 }else{out+="\r\n[UNITY_RA_PRESENTATION_NOT_OBSERVED]"}
 return out
}
