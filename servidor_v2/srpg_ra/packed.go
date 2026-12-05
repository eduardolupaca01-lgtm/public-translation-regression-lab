// Native packed SRPG profile. No blind text replacement or original archive edits.
package srpgra

import (
    "crypto/sha256"
    "encoding/binary"
    "encoding/hex"
    "encoding/json"
    "fmt"
    "io"
    "io/fs"
    "os"
    "os/exec"
    "path/filepath"
    "sort"
    "strings"
    "time"
    "context"
)

const PackedSchema="servidor-srpg-ra02-packed-v1"
const ProjectLimit=int64(128<<20)

type PackedHeader struct{
    Version uint32
    Encrypted uint32
    Flags uint32
    Project int64
    Size int64
}
func InspectPacked(path string)(PackedHeader,error){
    var h PackedHeader
    if e:=ordinary(path,false);e!=nil{return h,e}
    f,e:=os.Open(path);if e!=nil{return h,Err("DTS_READ")};defer f.Close()
    st,e:=f.Stat();if e!=nil{return h,Err("DTS_READ")};h.Size=st.Size()
    var raw [168]byte
    if _,e=io.ReadFull(f,raw[:]);e!=nil||string(raw[:4])!="SDTS"{return h,Err("DTS_SIGNATURE")}
    h.Encrypted=binary.LittleEndian.Uint32(raw[4:]);h.Version=binary.LittleEndian.Uint32(raw[8:])
    h.Flags=binary.LittleEndian.Uint32(raw[16:]);off:=binary.LittleEndian.Uint32(raw[20:]);h.Project=int64(off)+168
    if h.Version!=1209||h.Encrypted>1||h.Flags!=63{return h,Err("DTS_PROFILE_UNSUPPORTED")}
    if h.Size>4<<30||h.Project<168||h.Project>=h.Size||h.Size-h.Project<32||h.Size-h.Project>ProjectLimit{return h,Err("DTS_BOUNDS")}
    for i:=24;i<168;i+=4{if binary.LittleEndian.Uint32(raw[i:])>off{return h,Err("DTS_OFFSETS")}}
    return h,nil
}
type PackedReceipt struct{
    Schema string `json:"schema"`
    Original string `json:"original"`
    OriginalSHA string `json:"original_sha256"`
    DataSHA string `json:"data_sha256"`
    Files map[string]string `json:"files"`
    OriginalFiles map[string]string `json:"original_files"`
    Catalog map[string]string `json:"catalog"`
    Active bool `json:"active"`
}
func PackedRequired()[]string{
    a:=append(Required(),Codec,CodecLicense,LauncherAsset);sort.Strings(a);return a
}
func packedReceiptPath(game string)string{return filepath.Join(State(game),"packed.json")}
func IsPackedInstalled(game string)bool{_,e:=os.Lstat(packedReceiptPath(game));return !os.IsNotExist(e)}
func validHash(s string)bool{_,e:=hex.DecodeString(s);return len(s)==64&&e==nil}
func safeCatalog(rel string)bool{
    if rel==""||rel!=filepath.ToSlash(filepath.Clean(filepath.FromSlash(rel)))||strings.HasPrefix(rel,"/")||strings.ContainsAny(rel,":\\\x00")||!strings.HasSuffix(strings.ToLower(rel),".json"){return false}
    for _,part:=range strings.Split(rel,"/"){if !safeName(part){return false}}
    return true
}
func catalogHashes(root string)(map[string]string,error){
    result:=map[string]string{};total:=int64(0)
    if e:=ordinary(root,true);e!=nil{return nil,e}
    e:=filepath.WalkDir(root,func(path string,d fs.DirEntry,e error)error{
        if e!=nil{return Err("CATALOG_READ")}
        if d.IsDir(){return ordinary(path,true)}
        if e=ordinary(path,false);e!=nil{return e}
        rel,_:=filepath.Rel(root,path);rel=filepath.ToSlash(rel)
        if !safeCatalog(rel)||len(result)>=4096{return Err("CATALOG_PATH")}
        st,e:=os.Stat(path);if e!=nil||st.Size()>16<<20{return Err("CATALOG_SIZE")}
        total+=st.Size();if total>128<<20{return Err("CATALOG_SIZE")}
        raw,e:=readSmall(path,16<<20);if e!=nil||!json.Valid(raw){return Err("CATALOG_JSON")}
        result[rel]=hashBytes(raw);return nil
    })
    if e!=nil{return nil,e};if len(result)==0{return nil,Err("CATALOG_EMPTY")};return result,nil
}
func copyOwned(src,dst string,max int64)(string,error){
    if e:=ordinary(src,false);e!=nil{return "",e}
    f,e:=os.Open(src);if e!=nil{return "",Err("COPY_READ")};defer f.Close()
    st,e:=f.Stat();if e!=nil||st.Size()<0||st.Size()>max{return "",Err("COPY_SIZE")}
    if e=ordinary(filepath.Dir(dst),true);e!=nil{return "",e}
    out,e:=os.OpenFile(dst,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return "",Err("COPY_WRITE")}
    h:=sha256.New();n,we:=io.Copy(io.MultiWriter(out,h),io.LimitReader(f,max+1));se:=out.Sync();ce:=out.Close()
    if we!=nil||se!=nil||ce!=nil||n!=st.Size(){_ = os.Remove(dst);return "",Err("COPY_FAILED")}
    return hex.EncodeToString(h.Sum(nil)),nil
}
func copySave(src,dst string)error{
    if _,e:=os.Lstat(src);os.IsNotExist(e){return nil}
    if e:=ordinary(src,true);e!=nil{return e}
    files:=0;total:=int64(0)
    return filepath.WalkDir(src,func(path string,d fs.DirEntry,e error)error{
        if e!=nil{return Err("SAVE_READ")}
        rel,e:=filepath.Rel(src,path);if e!=nil{return Err("SAVE_PATH")}
        out:=filepath.Join(dst,rel)
        if d.IsDir(){if e=ordinary(path,true);e!=nil{return e};return os.Mkdir(out,0700)}
        if e=ordinary(path,false);e!=nil{return e}
        st,e:=os.Stat(path);if e!=nil{return Err("SAVE_READ")}
        files++;total+=st.Size();if files>1024||total>512<<20{return Err("SAVE_LIMIT")}
        _,e=copyOwned(path,out,64<<20);return e
    })
}
func packedProfile(p Profile)bool{return p.Packed&&p.Version==1209}
func writePackedReceipt(path string,r PackedReceipt,exclusive bool)error{
    raw,e:=json.MarshalIndent(r,"","  ");if e!=nil{return Err("RECEIPT")}
    if exclusive{return writeExclusive(path,raw)}
    if e=ordinary(path,false);e!=nil{return e}
    f,e:=os.CreateTemp(filepath.Dir(path),".srpg-packed-receipt-");if e!=nil{return Err("RECEIPT_WRITE")}
    tmp:=f.Name();defer os.Remove(tmp)
    _,we:=f.Write(raw);se:=f.Sync();ce:=f.Close()
    if we!=nil||se!=nil||ce!=nil||os.Rename(tmp,path)!=nil{return Err("RECEIPT_WRITE")};return nil
}
func ReadPackedReceipt(game string)(PackedReceipt,error){
    var r PackedReceipt
    b,e:=readSmall(packedReceiptPath(game),1<<20);if e!=nil{return r,e}
    if json.Unmarshal(b,&r)!=nil||r.Schema!=PackedSchema||!safeName(r.Original)||!validHash(r.OriginalSHA)||!validHash(r.DataSHA)||len(r.Files)!=len(PackedRequired())||len(r.Catalog)==0||len(r.Catalog)>4096{return r,Err("PACKED_RECEIPT")}
    for _,n:=range PackedRequired(){if !validHash(r.Files[n]){return r,Err("PACKED_RECEIPT")}}
    if r.OriginalFiles[r.Original]!=r.OriginalSHA||r.OriginalFiles["data.dts"]!=r.DataSHA||!validHash(r.OriginalFiles["runtime.rts"]){return r,Err("PACKED_RECEIPT")}
    for n,h:=range r.OriginalFiles{
        if n!=r.Original&&n!="data.dts"&&n!="runtime.rts"&&n!="system.dat"{return r,Err("PACKED_RECEIPT")}
        if !validHash(h){return r,Err("PACKED_RECEIPT")}
    }
    for n,h:=range r.Catalog{if !safeCatalog(n)||!validHash(h){return r,Err("PACKED_RECEIPT")}}
    return r,nil
}
func VerifyPacked(game string,active bool)(PackedReceipt,error){
    r,e:=ReadPackedReceipt(game);if e!=nil{return r,e}
    if active!=r.Active{return r,Err("STATE_MISMATCH")}
    root:=State(game)
    for _,n:=range PackedRequired(){
        h,e:=digest(filepath.Join(root,filepath.FromSlash(n)));if e!=nil||h!=r.Files[n]{return r,Err("ASSET_HASH")}
    }
    for n,want:=range r.OriginalFiles{
        h,e:=digest(filepath.Join(game,n));if e!=nil||h!=want{return r,Err("ORIGINAL_CHANGED")}
        if n!="data.dts"{h,e=digest(filepath.Join(root,"juego",n));if e!=nil||h!=want{return r,Err("CLONE_CHANGED")}}
    }
    catalog,e:=catalogHashes(filepath.Join(root,"catalog"));if e!=nil||len(catalog)!=len(r.Catalog){return r,Err("CATALOG_CHANGED")}
    for n,h:=range r.Catalog{if catalog[n]!=h{return r,Err("CATALOG_CHANGED")}}
    if _,e=InspectPacked(filepath.Join(root,"juego","data.dts"));e!=nil{return r,Err("CLONE_DTS")}
    if active{
        h,e:=digest(filepath.Join(game,Launcher));if e!=nil||h!=r.Files[LauncherAsset]{return r,Err("LAUNCHER_HASH")}
    }else if _,e=os.Lstat(filepath.Join(game,Launcher));!os.IsNotExist(e){return r,Err("FOREIGN_LAUNCHER")}
    return r,nil
}
func codecInspect(codec,original,out string)error{
    // The codec is a build-pinned parser, never a game executable.
    ctx,cancel:=context.WithTimeout(context.Background(),180*time.Second);defer cancel()
    c:=exec.CommandContext(ctx,codec,"inspect",original,out);c.Dir=filepath.Dir(codec)
    c.Stdout=io.Discard;c.Stderr=io.Discard;hideCodec(c)
    if e:=c.Run();e!=nil{return Err("DTS_TYPED_ROUNDTRIP_FAILED")}
    return nil
}
func InstallPacked(selected string,assets map[string]Asset)error{
    p,e:=Inspect(selected);if e!=nil{return e};if !packedProfile(p){return Err("DTS_PROFILE_UNSUPPORTED")}
    game:=filepath.Dir(p.Game);root:=State(game)
    if len(assets)!=len(PackedRequired()){return Err("PACKAGE_SET")}
    for _,n:=range PackedRequired(){if _,ok:=assets[n];!ok{return Err("PACKAGE_SET")}}
    if _,e=os.Lstat(root);e==nil{
        release,e:=lock(game);if e!=nil{return e};defer release()
        r,e:=VerifyPacked(game,false);if e!=nil{return e}
        if !strings.EqualFold(r.Original,filepath.Base(p.Game)){return Err("ORIGINAL_CHANGED")}
        for n,a:=range assets{if a.SHA!=r.Files[n]{return Err("RESTORED_VERSION_CHANGED")}}
        if e=extract(filepath.Join(game,Launcher),assets[LauncherAsset]);e!=nil{return e}
        r.Active=true
        if e=writePackedReceipt(packedReceiptPath(game),r,false);e!=nil{_ = os.Remove(filepath.Join(game,Launcher));return e}
        return nil
    }else if !os.IsNotExist(e){return Err("STATE_PATH")}
    if _,e=os.Lstat(filepath.Join(game,Launcher));!os.IsNotExist(e){return Err("FOREIGN_LAUNCHER")}
    // This first packed profile supports a fully archived release. No guessing
    // about external plugins, encrypted .srk resources or author localization.
    for _,n:=range []string{"Script","Plugin","Material","Graphics","UI","Audio","Fonts","Video","localization.dat"}{
        if _,e=os.Lstat(filepath.Join(game,n));!os.IsNotExist(e){return Err("PACKED_EXTERNAL_RESOURCES_UNSUPPORTED")}
    }
    parent:=filepath.Dir(root);if e=os.Mkdir(parent,0700);e!=nil&&!os.IsExist(e){return Err("STATE_PATH")}
    if e=ordinary(parent,true);e!=nil{return e}
    stage,e:=os.MkdirTemp(parent,".srpg-packed-");if e!=nil{return Err("STAGE")};defer os.RemoveAll(stage)
    r:=PackedReceipt{Schema:PackedSchema,Original:filepath.Base(p.Game),Files:map[string]string{},OriginalFiles:map[string]string{},Active:true}
    for _,n:=range PackedRequired(){
        a:=assets[n];dest:=filepath.Join(stage,filepath.FromSlash(n))
        if e=os.MkdirAll(filepath.Dir(dest),0700);e!=nil{return Err("STAGE")}
        if e=extract(dest,a);e!=nil{return e};r.Files[n]=a.SHA
    }
    catalog:=filepath.Join(stage,"catalog")
    if e=os.Mkdir(catalog,0700);e!=nil{return Err("STAGE")}
    // This is a required per-game parser/serializer identity gate.
    if e=codecInspect(filepath.Join(stage,filepath.FromSlash(Codec)),filepath.Join(game,"data.dts"),catalog);e!=nil{return e}
    r.Catalog,e=catalogHashes(catalog);if e!=nil{return e}
    clone:=filepath.Join(stage,"juego");if e=os.Mkdir(clone,0700);e!=nil{return Err("STAGE")}
    for _,n:=range []string{r.Original,"data.dts","runtime.rts","system.dat","game.ini","environment.evs","language.dat"}{
        src:=filepath.Join(game,n);_,se:=os.Lstat(src)
        required:=n==r.Original||n=="data.dts"||n=="runtime.rts"
        if !required&&os.IsNotExist(se){continue}
        h,e:=copyOwned(src,filepath.Join(clone,n),4<<30);if e!=nil{return e}
        if required||n=="system.dat"{r.OriginalFiles[n]=h}
    }
    r.OriginalSHA=r.OriginalFiles[r.Original];r.DataSHA=r.OriginalFiles["data.dts"]
    if e=copySave(filepath.Join(game,"Save"),filepath.Join(clone,"Save"));e!=nil{return e}
    for n,h:=range r.OriginalFiles{v,e:=digest(filepath.Join(game,n));if e!=nil||v!=h{return Err("ORIGINAL_CHANGED")}}
    if e=writePackedReceipt(filepath.Join(stage,"packed.json"),r,true);e!=nil{return e}
    // Publish the state first, but remove it if exclusive launcher publication
    // fails. Only our newly created stage and launcher are touched.
    if _,e=os.Lstat(root);!os.IsNotExist(e){return Err("STATE_EXISTS")}
    if e=os.Rename(stage,root);e!=nil{return Err("STATE_PUBLISH")}
    if e=extract(filepath.Join(game,Launcher),assets[LauncherAsset]);e!=nil{_ = os.RemoveAll(root);return e}
    return nil
}
func RestorePacked(game string)error{
    release,e:=lock(game);if e!=nil{return e};defer release()
    r,e:=VerifyPacked(game,true);if e!=nil{return e}
    b,e:=readSmall(filepath.Join(game,Launcher),32<<20);if e!=nil{return e}
    if e=os.Remove(filepath.Join(game,Launcher));e!=nil{return Err("RESTORE_LAUNCHER")}
    r.Active=false
    if e=writePackedReceipt(packedReceiptPath(game),r,false);e!=nil{_ = writeExclusive(filepath.Join(game,Launcher),b);return e}
    return nil
}
func PackedStatus(selected string)string{
    p,e:=Inspect(selected);if e!=nil{return "["+e.Error()+"]"}
    game:=filepath.Dir(p.Game);s:=p.Summary()
    if !IsPackedInstalled(game){return s+"\r\n[SRPG_NOT_INSTALLED]"}
    r,e:=ReadPackedReceipt(game);if e!=nil{return s+"\r\n["+e.Error()+"]"}
    if _,e=VerifyPacked(game,r.Active);e!=nil{return s+"\r\n["+e.Error()+"]"}
    if !r.Active{return s+"\r\n[SRPG_RESTORED] Original intacto; memoria y partida de copia conservadas."}
    s+=fmt.Sprintf("\r\n[SRPG_PACKED_TYPED_ROUNDTRIP_VERIFIED] %d archivos de texto exportados. Abrir %s.",len(r.Catalog),Launcher)
    raw,e:=readSmall(filepath.Join(State(game),"packed-status.json"),32<<10);if e!=nil{return s+"\r\n[SRPG_SESSION_NOT_OBSERVED]"}
    var report struct{Schema string `json:"schema"`;Phase string `json:"phase"`;Counts map[string]int `json:"counts"`}
    if json.Unmarshal(raw,&report)!=nil||report.Schema!=PackedSchema{return s+"\r\n[SRPG_REPORT_INVALID]"}
    switch report.Phase{case "preparing","prepared","playing","stopped","SRPG_TYPED_APPLY_FAILED","SRPG_PACKED_WORKER_FAILED":s+="\r\n[SRPG_LAST_REPORT] "+report.Phase}
    for _,n:=range []string{"candidates","ready","memory","rejected","published","deferred","applied_fields"}{if x,ok:=report.Counts[n];ok&&x>=0&&x<=10000000{s+=fmt.Sprintf(" | %s: %d",n,x)}}
    return s+"\r\nDatos traducidos en copia privada; no certifica presentacion visible."
}
