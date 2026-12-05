package srpgra

// Packed SRPG publication. A Windows sharing denial on the directory is
// not a denial of create-only file publication. Validate the entire stage
// first. Never follow links, replace an existing destination, relax ACLs,
// or remove unknown files. The installation receipt is published last.
import (
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "errors"
    "io"
    "io/fs"
    "os"
    "path/filepath"
    "reflect"
    "sort"
    "strconv"
    "strings"
    "syscall"
    "time"
)
type publicationEntry struct { rel,sha string; size int64 }

func publicationError(op string,e error)error{
    var n syscall.Errno
    if errors.As(e,&n){return Err(op+"_OS_"+strconv.FormatUint(uint64(n),10))}
    return Err(op)
}
func publicationBlocked(e error)bool{
    var n syscall.Errno
    return errors.Is(e,os.ErrPermission)||(errors.As(e,&n)&&(n==5||n==32||n==33))
}
func publicationEntries(stage string,r InPlaceReceipt)([]publicationEntry,error){
    if e:=ordinary(stage,true);e!=nil{return nil,e}
    raw,e:=readSmall(filepath.Join(stage,"inplace.json"),1<<20);if e!=nil{return nil,e}
    var actual InPlaceReceipt
    if json.Unmarshal(raw,&actual)!=nil||!reflect.DeepEqual(actual,r)||r.Schema!=InPlaceSchema||!r.Active{return nil,Err("STAGE_RECEIPT")}
    state,e:=readSmall(filepath.Join(stage,"archive-state.json"),4096);if e!=nil{return nil,e}
    var a ArchiveState
    if json.Unmarshal(state,&a)!=nil||a!=(ArchiveState{Schema:InPlaceSchema,Current:r.DataSHA}){return nil,Err("STAGE_ARCHIVE_RECEIPT")}
    if len(r.Files)!=len(PackedRequired())||len(r.Catalog)==0||len(r.Catalog)>4096||!validHash(r.BackupSHA){return nil,Err("STAGE_SET")}
    expected:=map[string]string{BackupTail:r.BackupSHA,"archive-state.json":hashBytes(state),"inplace.json":hashBytes(raw)}
    for _,n:=range PackedRequired(){if !validHash(r.Files[n]){return nil,Err("STAGE_SET")};expected[n]=r.Files[n]}
    for n,h:=range r.Catalog{if !safeCatalog(n)||!validHash(h){return nil,Err("STAGE_CATALOG")};expected["catalog/"+n]=h}
    dirs:=map[string]bool{".":true}
    for n:=range expected{for parent:=filepath.Dir(filepath.FromSlash(n));parent!=".";parent=filepath.Dir(parent){dirs[filepath.ToSlash(parent)]=true}}
    entries:=[]publicationEntry{}
    e=filepath.WalkDir(stage,func(path string,d fs.DirEntry,walkErr error)error{
        if walkErr!=nil{return publicationError("STAGE_WALK",walkErr)}
        rel,e:=filepath.Rel(stage,path);if e!=nil{return Err("STAGE_PATH")};rel=filepath.ToSlash(rel)
        if d.IsDir(){
            if !dirs[rel]{
                // The typed exporter creates category directories even
                // when a game has no records in those categories.
                if !strings.HasPrefix(rel,"catalog/"){return Err("STAGE_FOREIGN_DIRECTORY")}
                for _,part:=range strings.Split(rel,"/"){if !safeName(part){return Err("STAGE_PATH")}}
            }
            return ordinary(path,true)
        }
        want,ok:=expected[rel];if !ok{return Err("STAGE_FOREIGN_FILE")}
        if e=ordinary(path,false);e!=nil{return e}
        st,e:=os.Stat(path);if e!=nil||st.Size()<0||st.Size()>MaxAsset{return Err("STAGE_SIZE")}
        got,e:=digest(path);if e!=nil||got!=want{return Err("STAGE_HASH")}
        entries=append(entries,publicationEntry{rel,want,st.Size()});return nil
    })
    if e!=nil{return nil,e};if len(entries)!=len(expected){return nil,Err("STAGE_MISSING_FILE")}
    sort.Slice(entries,func(i,j int)bool{
        if entries[i].rel=="inplace.json"{return false};if entries[j].rel=="inplace.json"{return true}
        return entries[i].rel<entries[j].rel
    })
    return entries,nil
}
func verifyPublication(root string,r InPlaceReceipt,expected []publicationEntry)error{
    actual,e:=publicationEntries(root,r);if e!=nil{return e}
    if !reflect.DeepEqual(actual,expected){return Err("STATE_VERIFY")};return nil
}

// Remove only exact, verified files created by this publication. Unknown
// content remains, even if that prevents removal of an owned directory.
func cleanupPublication(root string,entries []publicationEntry){
    if ordinary(root,true)!=nil{return}
    dirs:=map[string]bool{root:true}
    for i:=len(entries)-1;i>=0;i--{
        v:=entries[i];path:=filepath.Join(root,filepath.FromSlash(v.rel))
        if h,e:=digest(path);e==nil&&h==v.sha{_ = os.Remove(path)}
        for parent:=filepath.Dir(path);parent!=root;parent=filepath.Dir(parent){dirs[parent]=true}
    }
    names:=make([]string,0,len(dirs));for n:=range dirs{names=append(names,n)}
    sort.Slice(names,func(i,j int)bool{return len(names[i])>len(names[j])})
    for _,n:=range names{if ordinary(n,true)==nil{_ = os.Remove(n)}}
}
func createPublicationParents(root,rel string)error{
    if e:=ordinary(root,true);e!=nil{return e}
    current:=root
    for _,part:=range strings.Split(filepath.ToSlash(filepath.Dir(filepath.FromSlash(rel))),"/"){
        if part=="."{continue};if !safeName(part){return Err("STATE_PATH")}
        current=filepath.Join(current,part)
        if e:=os.Mkdir(current,0700);e!=nil&&!os.IsExist(e){return publicationError("STATE_MKDIR",e)}
        if e:=ordinary(current,true);e!=nil{return e}
    }
    return nil
}
func copyPublicationFile(src,dst string,v publicationEntry)error{
    if e:=ordinary(src,false);e!=nil{return e}
    if e:=ordinary(filepath.Dir(dst),true);e!=nil{return e}
    in,e:=os.Open(src);if e!=nil{return publicationError("STATE_COPY_READ",e)};defer in.Close()
    out,e:=os.OpenFile(dst,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return publicationError("STATE_COPY_CREATE",e)}
    created,e:=out.Stat();if e!=nil{out.Close();return publicationError("STATE_COPY_STAT",e)}
    success:=false
    defer func(){
        if !success{if current,e:=os.Lstat(dst);e==nil&&os.SameFile(created,current)&&ordinary(dst,false)==nil{_ = os.Remove(dst)}}
    }()
    h:=sha256.New()
    n,we:=io.CopyBuffer(io.MultiWriter(out,h),io.LimitReader(in,v.size+1),make([]byte,256<<10));se:=out.Sync();ce:=out.Close()
    for _,e:=range []error{we,se,ce}{if e!=nil{return publicationError("STATE_COPY_IO",e)}}
    if n!=v.size||hex.EncodeToString(h.Sum(nil))!=v.sha{return Err("STATE_COPY_HASH")}
    got,e:=digest(dst);if e!=nil||got!=v.sha{return Err("STATE_COPY_HASH")}
    success=true;return nil
}
func publishInPlaceStage(stage,root string,r InPlaceReceipt,move func(string,string)error)([]publicationEntry,error){
    entries,e:=publicationEntries(stage,r);if e!=nil{return nil,e}
    if _,e=os.Lstat(root);!os.IsNotExist(e){return nil,Err("STATE_EXISTS")}
    e=move(stage,root)
    if e==nil{
        if e=verifyPublication(root,r,entries);e!=nil{cleanupPublication(root,entries);return nil,e}
        return entries,nil
    }
    if !publicationBlocked(e){return nil,publicationError("STATE_MOVE",e)}
    if _,e=os.Lstat(root);!os.IsNotExist(e){return nil,Err("STATE_EXISTS")}
    if e=os.Mkdir(root,0700);e!=nil{return nil,publicationError("STATE_CREATE",e)}
    made:=[]publicationEntry{}
    ok:=false
    defer func(){if !ok{cleanupPublication(root,made)}}()
    for _,v:=range entries{
        if e=createPublicationParents(root,v.rel);e!=nil{return nil,e}
        src:=filepath.Join(stage,filepath.FromSlash(v.rel));dst:=filepath.Join(root,filepath.FromSlash(v.rel))
        if e=copyPublicationFile(src,dst,v);e!=nil{
            // Remove empty directories created for this failed copy, but
            // never remove a foreign file or a nonempty directory.
            for parent:=filepath.Dir(dst);parent!=root;parent=filepath.Dir(parent){if ordinary(parent,true)==nil{_ = os.Remove(parent)}}
            return nil,e
        }
        made=append(made,v)
    }
    if e=verifyPublication(root,r,entries);e!=nil{return nil,e}
    ok=true;return entries,nil
}
func publishInPlaceInstallation(stage,game string,r InPlaceReceipt,launcher Asset,move func(string,string)error)error{
    root:=State(game)
    entries,e:=publishInPlaceStage(stage,root,r,move);if e!=nil{return e}
    success:=false;launcherCreated:=false
    defer func(){
        if !success{
            if launcherCreated{
                path:=filepath.Join(game,r.LaunchName())
                if h,e:=digest(path);e==nil&&h==r.Files[LauncherAsset]{_ = os.Remove(path)}
            }
            cleanupPublication(root,entries)
        }
    }()
    if e=ensureClosed(r.Original);e!=nil{return e}
    if h,e:=digest(filepath.Join(game,"data.dts"));e!=nil||h!=r.DataSHA{return Err("ORIGINAL_CHANGED")}
    // Only startable after all the assets, catalog and archive receipt
    // have passed their exact verification.
    if launcher.SHA!=r.Files[LauncherAsset]{return Err("LAUNCHER_HASH")}
    if e=extract(filepath.Join(game,r.LaunchName()),launcher);e!=nil{return e};launcherCreated=true
    if _,e=VerifyInPlace(game,true);e!=nil{return e}
    success=true;return nil
}
func publicationLock(parent string)(func(),error){
    if e:=ordinary(parent,true);e!=nil{return nil,e}
    path:=filepath.Join(parent,".srpg-publication.lock")
    f,e:=os.OpenFile(path,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600)
    if e!=nil{return nil,publicationError("PUBLICATION_BUSY",e)}
    st,e:=f.Stat();ce:=f.Close()
    if e!=nil||ce!=nil{return nil,Err("PUBLICATION_LOCK")}
    return func(){if now,e:=os.Lstat(path);e==nil&&os.SameFile(st,now){_ = os.Remove(path)}},nil
}
func retryStageMove(src,dst string)error{
    var last error
    for i:=0;i<3;i++{
        if _,e:=os.Lstat(dst);!os.IsNotExist(e){return Err("STATE_EXISTS")}
        last=os.Rename(src,dst)
        if last==nil||!publicationBlocked(last){return last}
        time.Sleep(time.Duration(i+1)*125*time.Millisecond)
    }
    return last
}
