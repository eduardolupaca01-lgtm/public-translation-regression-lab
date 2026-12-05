package srpgra

import (
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "io"
    "os"
    "path/filepath"
    "fmt"
)

// Restore a verified archive using the owned encrypted tail. No old worker
// executable is run, so a failed older build can be safely restored.
func RestoreInPlaceArchive(game string)error{
    release,e:=lock(game);if e!=nil{return e};defer release()
    r,e:=ReadInPlace(game);if e!=nil{return e}
    if e=ensureClosed(r.Original);e!=nil{return e}
    if _,e=VerifyInPlace(game,r.Active);e!=nil{return e}
    root:=State(game);live:=filepath.Join(game,"data.dts")
    if r.Active{
        raw,e:=readSmall(filepath.Join(root,"archive-state.json"),4096);if e!=nil{return e}
        var s ArchiveState
        if json.Unmarshal(raw,&s)!=nil||s.Schema!=InPlaceSchema{return Err("ARCHIVE_RECEIPT")}
        actual,e:=digest(live);if e!=nil||(actual!=s.Current&&actual!=s.Pending){return Err("DTS_FOREIGN_CHANGE")}
        if actual!=r.DataSHA{
            stage,e:=os.CreateTemp(root,".srpg-restore-");if e!=nil{return Err("RESTORE_STAGE")}
            tmp:=stage.Name();defer os.Remove(tmp)
            src,e:=os.Open(live);if e!=nil{stage.Close();return Err("DTS_READ")}
            h:=sha256.New();prefix:=sha256.New()
            n,we:=io.CopyN(io.MultiWriter(stage,h,prefix),src,r.Offset);src.Close()
            if we!=nil||n!=r.Offset||hex.EncodeToString(prefix.Sum(nil))!=r.PrefixSHA{stage.Close();return Err("DTS_PREFIX_CHANGED")}
            tail,e:=os.Open(filepath.Join(root,BackupTail));if e!=nil{stage.Close();return Err("BACKUP_READ")}
            _,we=io.Copy(io.MultiWriter(stage,h),io.LimitReader(tail,ProjectLimit+1));tail.Close()
            se:=stage.Sync();ce:=stage.Close()
            if we!=nil||se!=nil||ce!=nil||hex.EncodeToString(h.Sum(nil))!=r.DataSHA{return Err("RESTORE_IDENTITY")}
            journal:=ArchiveState{Schema:InPlaceSchema,Current:actual,Pending:r.DataSHA,Fields:s.Fields,Published:s.Published}
            if e=writeInPlace(filepath.Join(root,"archive-state.json"),journal,false);e!=nil{return e}
            if e=ensureClosed(r.Original);e!=nil{return e}
            if got,e:=digest(live);e!=nil||got!=actual{return Err("DTS_FOREIGN_CHANGE")}
            if e=os.Rename(tmp,live);e!=nil{return Err("RESTORE_PUBLISH")}
        }
        if got,e:=digest(live);e!=nil||got!=r.DataSHA{return Err("RESTORE_IDENTITY")}
        if e=writeInPlace(filepath.Join(root,"archive-state.json"),ArchiveState{Schema:InPlaceSchema,Current:r.DataSHA},false);e!=nil{return e}
        r.Active=false
        if e=writeInPlace(filepath.Join(root,"inplace.json"),r,false);e!=nil{return e}
    }
    return FinishInPlaceRestore(game)
}

// Preserve old memory, receipts and original tail. The replacement route
// is only entered when the live archive is exactly the original.
func RetireUnmodifiedInPlace(game string)error{
    release,e:=lock(game);if e!=nil{return e};defer release()
    r,e:=ReadInPlace(game);if e!=nil{return e}
    if e=ensureClosed(r.Original);e!=nil{return e}
    if _,e=VerifyInPlace(game,r.Active);e!=nil{return e}
    if actual,e:=digest(filepath.Join(game,"data.dts"));e!=nil||actual!=r.DataSHA{return Err("RESTORE_FIRST")}
    root:=State(game);parent:=filepath.Dir(root);retired:=""
    for i:=1;i<=100;i++{
        name:="SRPG-RA03-respaldo";if i>1{name=fmt.Sprintf("%s-%d",name,i)}
        candidate:=filepath.Join(parent,name);if _,e=os.Lstat(candidate);os.IsNotExist(e){retired=candidate;break}
    }
    if retired==""{return Err("LEGACY_BACKUP_EXISTS")}
    launcher:=filepath.Join(game,Launcher);removed:=false
    if _,e=os.Lstat(launcher);!os.IsNotExist(e){
        h,e:=digest(launcher);if e!=nil||h!=r.Files[LauncherAsset]{return Err("FOREIGN_LAUNCHER")}
        if e=os.Remove(launcher);e!=nil{return Err("RESTORE_LAUNCHER")};removed=true
    }
    if e=publishDirectory(root,retired);e!=nil{if removed{_ = copyLauncherBack(root,game)};return e}
    _ = os.Remove(filepath.Join(retired,"session.lock"))
    return nil
}
