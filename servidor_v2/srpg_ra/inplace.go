// SRPG RA03: an owned archive-tail backup, never a second game.
package srpgra

import (
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "fmt"
    "io"
    "os"
    "path/filepath"
    "strings"
    "time"
)

const InPlaceSchema="servidor-srpg-ra03-inplace-v1"
const BackupTail="original-project.bin"
type InPlaceReceipt struct {
    Schema string `json:"schema"`
    Original string `json:"original"`
    OriginalSHA string `json:"original_sha256"`
    DataSHA string `json:"data_sha256"`
    PrefixSHA string `json:"prefix_sha256"`
    BackupSHA string `json:"backup_sha256"`
    Offset int64 `json:"offset"`
    Files map[string]string `json:"files"`
    OriginalFiles map[string]string `json:"original_files"`
    Catalog map[string]string `json:"catalog"`
    Active bool `json:"active"`
    LauncherName string `json:"launcher_name,omitempty"`
}
type ArchiveState struct {
    Schema string `json:"schema"`
    Current string `json:"current"`
    Pending string `json:"pending,omitempty"`
    Fields int `json:"applied_fields"`
    Published int `json:"published"`
}
func InPlaceInstalled(game string)bool{
    _,e:=os.Lstat(filepath.Join(State(game),"inplace.json"));return !os.IsNotExist(e)
}
func writeInPlace(path string,v interface{},exclusive bool)error{
    b,e:=json.MarshalIndent(v,"","  ");if e!=nil{return Err("RECEIPT")}
    if exclusive{return writeExclusive(path,b)}
    if e=ordinary(path,false);e!=nil{return e}
    f,e:=os.CreateTemp(filepath.Dir(path),".srpg-receipt-");if e!=nil{return Err("RECEIPT_WRITE")}
    tmp:=f.Name();defer os.Remove(tmp)
    _,we:=f.Write(b);se:=f.Sync();ce:=f.Close()
    if we!=nil||se!=nil||ce!=nil||os.Rename(tmp,path)!=nil{return Err("RECEIPT_WRITE")};return nil
}
func backupProject(path,backup string,h PackedHeader)(string,string,string,error){
    if e:=ordinary(path,false);e!=nil{return "","","",e}
    f,e:=os.Open(path);if e!=nil{return "","","",Err("DTS_READ")};defer f.Close()
    all,prefix,tail:=sha256.New(),sha256.New(),sha256.New()
    n,e:=io.CopyN(io.MultiWriter(all,prefix),f,h.Project);if e!=nil||n!=h.Project{return "","","",Err("DTS_READ")}
    out,e:=os.OpenFile(backup,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return "","","",Err("BACKUP_WRITE")}
    n,e=io.Copy(io.MultiWriter(all,tail,out),io.LimitReader(f,ProjectLimit+1));se:=out.Sync();ce:=out.Close()
    if e!=nil||se!=nil||ce!=nil||n!=h.Size-h.Project{return "","","",Err("BACKUP_WRITE")}
    return hex.EncodeToString(all.Sum(nil)),hex.EncodeToString(prefix.Sum(nil)),hex.EncodeToString(tail.Sum(nil)),nil
}
func ReadInPlace(game string)(InPlaceReceipt,error){
    var r InPlaceReceipt
    b,e:=readSmall(filepath.Join(State(game),"inplace.json"),1<<20);if e!=nil{return r,e}
    if json.Unmarshal(b,&r)!=nil||r.Schema!=InPlaceSchema||!safeName(r.Original)||!validHash(r.OriginalSHA)||!validHash(r.DataSHA)||!validHash(r.PrefixSHA)||!validHash(r.BackupSHA)||r.Offset<168||r.Offset>4<<30||len(r.Files)!=len(PackedRequired())||len(r.Catalog)==0||len(r.Catalog)>4096{return r,Err("INPLACE_RECEIPT")}
    if r.LauncherName!=""&&r.LauncherName!=LiveLauncher{return r,Err("INPLACE_RECEIPT")}
    for _,n:=range PackedRequired(){if !validHash(r.Files[n]){return r,Err("INPLACE_RECEIPT")}}
    if r.OriginalFiles[r.Original]!=r.OriginalSHA||!validHash(r.OriginalFiles["runtime.rts"]){return r,Err("INPLACE_RECEIPT")}
    for n,h:=range r.OriginalFiles{if (n!=r.Original&&n!="runtime.rts"&&n!="system.dat")||!validHash(h){return r,Err("INPLACE_RECEIPT")}}
    for n,h:=range r.Catalog{if !safeCatalog(n)||!validHash(h){return r,Err("INPLACE_RECEIPT")}}
    return r,nil
}
func VerifyInPlace(game string,active bool)(InPlaceReceipt,error){
    r,e:=ReadInPlace(game);if e!=nil{return r,e};if r.Active!=active{return r,Err("STATE_MISMATCH")}
    root:=State(game)
    for _,n:=range PackedRequired(){h,e:=digest(filepath.Join(root,filepath.FromSlash(n)));if e!=nil||h!=r.Files[n]{return r,Err("ASSET_HASH")}}
    for n,want:=range r.OriginalFiles{h,e:=digest(filepath.Join(game,n));if e!=nil||h!=want{return r,Err("ORIGINAL_CHANGED")}}
    h,e:=digest(filepath.Join(root,BackupTail));if e!=nil||h!=r.BackupSHA{return r,Err("BACKUP_CHANGED")}
    c,e:=catalogHashes(filepath.Join(root,"catalog"));if e!=nil||len(c)!=len(r.Catalog){return r,Err("CATALOG_CHANGED")}
    for n,h:=range r.Catalog{if c[n]!=h{return r,Err("CATALOG_CHANGED")}}
    archive,e:=InspectPacked(filepath.Join(game,"data.dts"));if e!=nil{return r,e}
    if archive.Project!=r.Offset{
        if r.LauncherName!=LiveLauncher{return r,Err("DTS_HEADER_CHANGED")}
        if e=copyOriginalPrefix(game,r,io.Discard);e!=nil{return r,e}
    }
    raw,e:=readSmall(filepath.Join(root,"archive-state.json"),4096);if e!=nil{return r,e}
    var a ArchiveState
    if json.Unmarshal(raw,&a)!=nil||a.Schema!=InPlaceSchema||!validHash(a.Current)||(a.Pending!=""&&!validHash(a.Pending)){return r,Err("ARCHIVE_RECEIPT")}
    actual,e:=digest(filepath.Join(game,"data.dts"));if e!=nil||(actual!=a.Current&&actual!=a.Pending){return r,Err("DTS_FOREIGN_CHANGE")}
    if !active&&actual!=r.DataSHA{return r,Err("RESTORE_NOT_COMPLETE")}
    if active{h,e=digest(filepath.Join(game,r.LaunchName()));if e!=nil||h!=r.Files[LauncherAsset]{return r,Err("LAUNCHER_HASH")}}
    return r,nil
}
func publishDirectory(stage,root string)error{
    for i:=0;i<8;i++{
        if _,e:=os.Lstat(root);!os.IsNotExist(e){return Err("STATE_EXISTS")}
        if os.Rename(stage,root)==nil{return nil}
        time.Sleep(time.Duration(i+1)*125*time.Millisecond)
    }
    return Err("STATE_PUBLISH")
}
func InstallInPlace(selected string,assets map[string]Asset)error{
    p,e:=Inspect(selected);if e!=nil{return e};if !packedProfile(p){return Err("DTS_PROFILE_UNSUPPORTED")}
    game:=filepath.Dir(p.Game);root:=State(game);if e=ensureClosed(filepath.Base(p.Game));e!=nil{return e}
    if len(assets)!=len(PackedRequired()){return Err("PACKAGE_SET")}
    for _,n:=range PackedRequired(){if _,ok:=assets[n];!ok{return Err("PACKAGE_SET")}}
    if InPlaceInstalled(game){
        release,e:=lock(game);if e!=nil{return e};defer release()
        r,e:=VerifyInPlace(game,false);if e!=nil{return e}
        if !strings.EqualFold(r.Original,filepath.Base(p.Game)){return Err("ORIGINAL_CHANGED")}
        for n,a:=range assets{if a.SHA!=r.Files[n]{return Err("RESTORED_VERSION_CHANGED")}}
        if e=extract(filepath.Join(game,r.LaunchName()),assets[LauncherAsset]);e!=nil{return e}
        r.Active=true
        if e=writeInPlace(filepath.Join(root,"inplace.json"),r,false);e!=nil{_ = os.Remove(filepath.Join(game,r.LaunchName()));return e}
        return nil
    }
    if _,e=os.Lstat(root);!os.IsNotExist(e){return Err("OLD_INSTALLATION_RESTORE_FIRST")}
    for _,n:=range []string{Launcher,LiveLauncher}{if _,e=os.Lstat(filepath.Join(game,n));!os.IsNotExist(e){return Err("FOREIGN_LAUNCHER")}}
    for _,n:=range []string{"Script","Plugin","Material","Graphics","UI","Audio","Fonts","Video","localization.dat"}{
        if _,e=os.Lstat(filepath.Join(game,n));!os.IsNotExist(e){return Err("PACKED_EXTERNAL_RESOURCES_UNSUPPORTED")}
    }
    parent:=filepath.Dir(root);if e=os.Mkdir(parent,0700);e!=nil&&!os.IsExist(e){return Err("STATE_PATH")}
    if e=ordinary(parent,true);e!=nil{return e}
    releasePublication,e:=publicationLock(parent);if e!=nil{return e};defer releasePublication()
    if _,e=os.Lstat(root);!os.IsNotExist(e){return Err("STATE_EXISTS")}
    stage,e:=os.MkdirTemp(parent,".srpg-inplace-");if e!=nil{return Err("STAGE")};defer os.RemoveAll(stage)
    r:=InPlaceReceipt{Schema:InPlaceSchema,Original:filepath.Base(p.Game),Files:map[string]string{},OriginalFiles:map[string]string{},Active:true,LauncherName:LiveLauncher}
    for _,n:=range PackedRequired(){
        dest:=filepath.Join(stage,filepath.FromSlash(n));if e=os.MkdirAll(filepath.Dir(dest),0700);e!=nil{return Err("STAGE")}
        if e=extract(dest,assets[n]);e!=nil{return e};r.Files[n]=assets[n].SHA
    }
    for _,n:=range []string{r.Original,"runtime.rts","system.dat"}{
        src:=filepath.Join(game,n)
        if _,e=os.Lstat(src);n=="system.dat"&&os.IsNotExist(e){continue}
        h,e:=digest(src);if e!=nil{return e};r.OriginalFiles[n]=h
    }
    r.OriginalSHA=r.OriginalFiles[r.Original]
    dts:=filepath.Join(game,"data.dts");head,e:=InspectPacked(dts);if e!=nil{return e};r.Offset=head.Project
    r.DataSHA,r.PrefixSHA,r.BackupSHA,e=backupProject(dts,filepath.Join(stage,BackupTail),head);if e!=nil{return e}
    catalog:=filepath.Join(stage,"catalog");if e=os.Mkdir(catalog,0700);e!=nil{return Err("STAGE")}
    if e=codecInspect(filepath.Join(stage,filepath.FromSlash(Codec)),dts,catalog);e!=nil{return e}
    r.Catalog,e=catalogHashes(catalog);if e!=nil{return e}
    h,e:=digest(dts);if e!=nil||h!=r.DataSHA{return Err("ORIGINAL_CHANGED")}
    if e=ensureClosed(r.Original);e!=nil{return e}
    if e=writeInPlace(filepath.Join(stage,"inplace.json"),r,true);e!=nil{return e}
    if e=writeInPlace(filepath.Join(stage,"archive-state.json"),ArchiveState{Schema:InPlaceSchema,Current:r.DataSHA},true);e!=nil{return e}
    return publishInPlaceInstallation(stage,game,r,assets[LauncherAsset],retryStageMove)
}
// The old RA02 clone is retired only after validating its ownership and
// complete executable/archive/runtime hashes. Its own saves and memory are
// retained; they are never copied over the original game's progress.
func RetireLegacy(game string)error{
    release,e:=lock(game);if e!=nil{return e};defer release()
    r,e:=ReadPackedReceipt(game);if e!=nil{return e}
    if e=ensureClosed(r.Original);e!=nil{return e}
    if _,e=VerifyPacked(game,r.Active);e!=nil{return e}
    root:=State(game);clone:=filepath.Join(root,"juego")
    want:=r.DataSHA
    if raw,e:=readSmall(filepath.Join(root,"playback.json"),4096);e==nil{
        var p struct{Schema string `json:"schema"`; Original string `json:"original"`; SHA string `json:"sha256"`}
        if json.Unmarshal(raw,&p)!=nil||p.Schema!=PackedSchema||p.Original!=r.DataSHA||!validHash(p.SHA){return Err("LEGACY_PLAYBACK_RECEIPT")};want=p.SHA
    }else if _,e=os.Lstat(filepath.Join(root,"playback.json"));!os.IsNotExist(e){return Err("LEGACY_PLAYBACK_RECEIPT")}
    owned:=map[string]string{r.Original:r.OriginalSHA,"data.dts":want,"runtime.rts":r.OriginalFiles["runtime.rts"]}
    for n,h:=range owned{got,e:=digest(filepath.Join(clone,n));if e!=nil||got!=h{return Err("LEGACY_COPY_CHANGED")}}
    retired:=filepath.Join(filepath.Dir(root),"SRPG-RA02-respaldo")
    if _,e=os.Lstat(retired);!os.IsNotExist(e){return Err("LEGACY_BACKUP_EXISTS")}
    if r.Active{
        if e=os.Remove(filepath.Join(game,Launcher));e!=nil{return Err("RESTORE_LAUNCHER")}
    }
    if e=publishDirectory(root,retired);e!=nil{
        if r.Active{_ = copyLauncherBack(root,game)}
        return e
    }
    // The lock travels with the old directory. Keep all unknown files and
    // user progress; only remove the three exact verified duplicate binaries.
    defer os.Remove(filepath.Join(retired,"session.lock"))
    for n,h:=range owned{
        path:=filepath.Join(retired,"juego",n);got,e:=digest(path)
        if e!=nil||got!=h{return Err("LEGACY_CLEANUP_INCOMPLETE")}
        if e=os.Remove(path);e!=nil{return Err("LEGACY_CLEANUP_INCOMPLETE")}
    }
    return nil
}
func copyLauncherBack(root,game string)error{
    _,e:=copyOwned(filepath.Join(root,filepath.FromSlash(LauncherAsset)),filepath.Join(game,Launcher),32<<20);return e
}
func InPlaceStatus(selected string)string{
    game:=filepath.Dir(selected);r,e:=ReadInPlace(game);if e!=nil{return "["+e.Error()+"]"}
    if _,e=VerifyInPlace(game,r.Active);e!=nil{return "["+e.Error()+"]"}
    s:="[SRPG_PROFILE] SDTS 1209 | SRPG RA11 experimental | archivo original y partidas originales."
    if !r.Active{return s+"\r\n[SRPG_RESTORED] data.dts original verificado; memoria conservada."}
    s+=fmt.Sprintf("\r\n[SRPG_NATIVE_INSTALLED] %d catalogos; sin segundo juego. Abrir %s.",len(r.Catalog),r.LaunchName())
    raw,e:=readSmall(filepath.Join(State(game),"inplace-status.json"),32<<10);if e!=nil{return s+"\r\n[SRPG_PREPARATION_PENDING] Instalado; abre el lanzador para preparar traducciones."}
    var report struct{Schema string `json:"schema"`;Phase string `json:"phase"`;Error string `json:"error"`;Counts map[string]int `json:"counts"`}
    if json.Unmarshal(raw,&report)!=nil||report.Schema!=InPlaceSchema{return s+"\r\n[SRPG_REPORT_INVALID]"}
    switch report.Phase{case "preparing","prepared","playing","stopped","restored","failed","native-starting","native-connected","native-not-observed":s+="\r\n[SRPG_LAST_REPORT] "+report.Phase}
    for _,n:=range []string{"candidates","ready","memory","glossary","rejected","deferred","published","applied_fields","opus_calls","opus_call_errors","service_deferred","quality_errors","unsupported_text","captured","applied","hud","hooks","scan_complete","initial_complete","pending","static_fallback","reply_rows","reply_errors","fit_rejected","lookup_hits","message_applied","max_tick_ms","reply_bytes","f10_toggles","reply_applied","reply_revision","reply_reads","reply_header_errors","reply_missing","reply_unique","reply_published","reply_acked","reply_retries","warm_seed_fields","warm_seed_texts","warm_reads","warm_hits","warm_unique","warm_errors","scroll_applied","warm_index_rows","warm_index_failed","static_snapshot","static_snapshot_failed","recovery_rows","late_pages","late_unique","message_missing","fit_unique","scene_hint","map_hint","fit_recovered","recovery_saved","late_waiting","late_controls","late_geometry","late_parser","late_fit","focus_sent","page_candidates","page_memory","page_ready","page_requested","page_applied","page_unique","terminal_index","local_recovered","local_saved"}{if x,ok:=report.Counts[n];ok&&x>=0&&x<=10000000{s+=fmt.Sprintf(" | %s: %d",n,x)}}
    if report.Error!=""&&strings.HasPrefix(report.Error,"SRPG_")&&len(report.Error)<100&&strings.IndexFunc(report.Error,func(r rune)bool{return !(r>='A'&&r<='Z'||r>='0'&&r<='9'||r=='_')})<0{s+="\r\n["+report.Error+"]"}
    if r.LauncherName==LiveLauncher{return s+"\r\nRA11: prioridad inicial, memoria local y paginas independientes; terminal_index reconoce el final nativo. No certifica cobertura total."}
    return s+"\r\nTraduccion estatica de datos nativos; presentacion no certificada."
}

func FinishInPlaceRestore(game string)error{
    r,e:=VerifyInPlace(game,false);if e!=nil{return e}
    path:=filepath.Join(game,r.LaunchName())
    if _,e=os.Lstat(path);os.IsNotExist(e){return nil}
    h,e:=digest(path);if e!=nil||h!=r.Files[LauncherAsset]{return Err("FOREIGN_LAUNCHER")}
    if e=os.Remove(path);e!=nil{return Err("RESTORE_LAUNCHER")}
    return nil
}
func InPlaceProgress(selected string)string{
    root:=State(filepath.Dir(selected))
    raw,e:=readSmall(filepath.Join(root,"inplace-status.json"),32<<10);if e!=nil{return ""}
    var p struct{Schema string `json:"schema"`;Phase string `json:"phase"`;Counts map[string]int `json:"counts"`}
    if json.Unmarshal(raw,&p)!=nil||p.Schema!=InPlaceSchema||p.Phase!="preparing"{return ""}
    total:=p.Counts["candidates"];ready:=p.Counts["ready"]+p.Counts["memory"]+p.Counts["glossary"]
    if total<1||total>50000||ready<0||ready>total{return ""}
    return fmt.Sprintf("Preparando textos SRPG: %d/%d | rechazados: %d",ready,total,p.Counts["rejected"])
}

// The launcher verifies its own and the worker's identities once. The
// worker performs the complete receipt, model, backup and archive checks
// before any execution. Avoid doing the same expensive archive scan twice.
func VerifyLiveLaunch(game string)(InPlaceReceipt,error){
    r,e:=ReadInPlace(game);if e!=nil{return r,e}
    if !r.Active||r.LaunchName()!=LiveLauncher{return r,Err("STATE_MISMATCH")}
    for _,v:=range []struct{path,sha string}{{filepath.Join(game,r.LaunchName()),r.Files[LauncherAsset]},{filepath.Join(State(game),"engine","IATraductora.exe"),r.Files["engine/IATraductora.exe"]}}{
        h,e:=digest(v.path);if e!=nil||h!=v.sha{return r,Err("LAUNCH_ASSET_HASH")}
    }
    return r,nil
}
