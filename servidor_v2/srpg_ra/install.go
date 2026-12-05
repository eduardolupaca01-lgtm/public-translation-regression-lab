// Package srpgra is the independent Servidor SRPG Studio RA01 adapter.
// This first route requires a real loose Script/Plugin/Material layout and
// explicit native localization exports. Packed game data is never rewritten.
package srpgra

import (
    "bytes"
    "crypto/sha256"
    _ "embed"
    "encoding/binary"
    "encoding/hex"
    "encoding/json"
    "errors"
    "fmt"
    "io"
    "io/fs"
    "os"
    "path/filepath"
    "sort"
    "strings"
)

const Schema="servidor-srpg-ra01-v1"
const Plugin="ServidorSRPG_RA01.js"
const Category="ServidorSRPG"
const MaxAsset=int64(512<<20)
var ModelFiles=[]string{"model.bin","source.spm","target.spm","config.json","shared_vocabulary.json","source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt"}
//go:embed adapter.js
var adapter []byte

type Profile struct {
    Game string
    Source string
    Loose bool
    Eligible bool
    Packed bool
    Version uint32
    Encrypted uint32
}
type Asset struct {
    SHA string
    Size int64
    Open func()(io.ReadCloser,error)
}
type Receipt struct {
    Schema string `json:"schema"`
    Original string `json:"original"`
    OriginalSHA string `json:"original_sha256"`
    DataSHA string `json:"data_sha256"`
    Source string `json:"source"`
    PluginSHA string `json:"plugin_sha256"`
    Files map[string]string `json:"files"`
    Active bool `json:"active"`
}
func Err(code string)error{return errors.New("SRPG_"+code)}
func State(game string)string{return filepath.Join(game,"IA Traductora","SRPG")}
func pluginPath(game string)string{return filepath.Join(game,"Plugin",Plugin)}
func cacheDir(game string)string{return filepath.Join(game,"Material",Category)}
func cachePath(game string)string{return filepath.Join(cacheDir(game),"cache.txt")}
func receiptPath(game string)string{return filepath.Join(State(game),"installation.json")}
func safeName(name string)bool{
    return name!=""&&name!="."&&name!=".."&&filepath.Base(name)==name&&!strings.ContainsAny(name,"/:\\\x00")&&!strings.HasSuffix(name,".")&&!strings.HasSuffix(name," ")
}
func ordinary(path string,dir bool)error{
    abs,e:=filepath.Abs(path);if e!=nil{return Err("PATH")}
    var leaf os.FileInfo
    for cur:=abs;;cur=filepath.Dir(cur){
        st,e:=os.Lstat(cur);if e!=nil{return Err("MISSING_FILE")}
        if st.Mode()&os.ModeSymlink!=0||redirected(st){return Err("LINK_REFUSED")}
        if cur==abs{leaf=st}
        if cur==abs&&!dir{
            if !st.Mode().IsRegular(){return Err("FILE_TYPE")}
        }else if !st.IsDir(){return Err("PATH_TYPE")}
        if cur==filepath.Dir(cur){break}
    }
    // A legitimate Windows path may have a different 8.3/long spelling.
    // Reject links/reparse points above and compare actual file identity.
    current,e:=os.Stat(abs)
    if e!=nil||leaf==nil||!os.SameFile(leaf,current){return Err("PATH_IDENTITY_CHANGED")}
    return nil
}
func digest(path string)(string,error){
    if e:=ordinary(path,false);e!=nil{return "",e}
    f,e:=os.Open(path);if e!=nil{return "",Err("READ")};defer f.Close()
    st,e:=f.Stat();if e!=nil||st.Size()<1||st.Size()>4<<30{return "",Err("SIZE")}
    h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return "",Err("READ")};return hex.EncodeToString(h.Sum(nil)),nil
}
func hashBytes(b []byte)string{h:=sha256.Sum256(b);return hex.EncodeToString(h[:])}
func readSmall(path string,limit int64)([]byte,error){
    if e:=ordinary(path,false);e!=nil{return nil,e}
    f,e:=os.Open(path);if e!=nil{return nil,Err("READ")};defer f.Close()
    b,e:=io.ReadAll(io.LimitReader(f,limit+1));if e!=nil||int64(len(b))>limit{return nil,Err("SIZE")};return b,nil
}
func checkPE(path string)error{
    if e:=ordinary(path,false);e!=nil{return e}
    f,e:=os.Open(path);if e!=nil{return Err("EXE_READ")};defer f.Close()
    var head [64]byte;if _,e=io.ReadFull(f,head[:]);e!=nil||string(head[:2])!="MZ"{return Err("EXE_INVALID")}
    at:=binary.LittleEndian.Uint32(head[60:]);if at<64||at>1<<20{return Err("EXE_INVALID")}
    var signature [4]byte;_,e=f.ReadAt(signature[:],int64(at))
    if e!=nil||string(signature[:])!="PE\x00\x00"{return Err("EXE_INVALID")}
    return nil
}
func scriptEvidence(game string)bool{
    path:=filepath.Join(game,"Script");if ordinary(path,true)!=nil{return false}
    seen,scanned:=0,int64(0);renderer,host:=false,false
    _=filepath.WalkDir(path,func(p string,d fs.DirEntry,e error)error{
        if e!=nil{return nil}
        if d.Type()&os.ModeSymlink!=0{return nil}
        if d.IsDir(){return nil}
        if strings.ToLower(filepath.Ext(p))!=".js"{return nil}
        seen++;if seen>1024||scanned>32<<20{return fs.SkipAll}
        b,e:=readSmall(p,2<<20);if e!=nil{return nil};scanned+=int64(len(b))
        renderer=renderer||(bytes.Contains(b,[]byte("TextRenderer"))&&bytes.Contains(b,[]byte("drawText")))
        host=host||bytes.Contains(b,[]byte("ScriptCall_Initialize"))||bytes.Contains(b,[]byte("ScriptCall_Draw"))
        if renderer&&host{return fs.SkipAll};return nil
    })
    return renderer&&host
}
func sourceFolder(game string)string{
    base:=filepath.Join(game,"Localization");if ordinary(base,true)!=nil{return ""}
    entries,e:=os.ReadDir(base);if e!=nil||len(entries)>100{return ""}
    var candidates []string
    for _,d:=range entries{
        if !d.IsDir()||!safeName(d.Name()){continue}
        name:=strings.ToLower(d.Name())
        if name=="es"||name=="spanish"||name=="espanol"||name=="español"{continue}
        dir:=filepath.Join(base,d.Name());if ordinary(dir,true)!=nil{continue}
        count,found:=0,false
        _=filepath.WalkDir(dir,func(p string,de fs.DirEntry,e error)error{
            if e!=nil{return nil};if de.Type()&os.ModeSymlink!=0{return nil}
            count++;if count>2000{return fs.SkipAll};if de.IsDir(){return nil}
            switch strings.ToLower(de.Name()){
            case "players.json","items.json","weapons.json","classes.json","skills.json":
                if ordinary(p,false)==nil{found=true;return fs.SkipAll}
            };return nil
        })
        if found{candidates=append(candidates,d.Name())}
    }
    if len(candidates)!=1{return ""};return candidates[0]
}
func Inspect(selected string)(Profile,error){
    abs,e:=filepath.Abs(selected);if e!=nil||!safeName(filepath.Base(abs))||strings.ToLower(filepath.Ext(abs))!=".exe"{return Profile{},Err("EXE_INVALID")}
    if e=checkPE(abs);e!=nil{return Profile{},e}
    game:=filepath.Dir(abs);if ordinary(filepath.Join(game,"data.dts"),false)!=nil{return Profile{},Err("DATA_DTS_NOT_FOUND")}
    if ordinary(filepath.Join(game,"runtime.rts"),false)!=nil&&ordinary(filepath.Join(game,"game.ini"),false)!=nil&&!scriptEvidence(game){return Profile{},Err("ENGINE_EVIDENCE_INSUFFICIENT")}
    loose:=ordinary(filepath.Join(game,"Plugin"),true)==nil&&ordinary(filepath.Join(game,"Material"),true)==nil&&scriptEvidence(game)
    source:=sourceFolder(game)
    if loose&&source!=""{return Profile{Game:abs,Source:source,Loose:true,Eligible:true},nil}
    if h,e:=InspectPacked(filepath.Join(game,"data.dts"));e==nil&&ordinary(filepath.Join(game,"runtime.rts"),false)==nil{return Profile{Game:abs,Packed:true,Version:h.Version,Encrypted:h.Encrypted,Eligible:true},nil}
    return Profile{Game:abs,Source:source,Loose:loose,Eligible:false},nil
}
func (p Profile) Summary()string{
    if p.Packed{return fmt.Sprintf("[SRPG_PROFILE] SDTS %d | cifrado: %d | SRPG RA12 empaquetado experimental.\r\n[SRPG_TYPED_PREFLIGHT_REQUIRED] Se valida el proyecto y se conserva un respaldo reversible del texto; sin copia del juego.",p.Version,p.Encrypted)}
    if !p.Loose{return "[SRPG_PROFILE] SRPG Studio candidato por archivos nativos.\r\n[SRPG_PACKED_OR_UNKNOWN_SCRIPT] No se modifican data.dts ni runtime.rts."}
    if p.Source==""{return "[SRPG_PROFILE] Script/Plugin/Material accesibles.\r\n[SRPG_LOCALIZATION_SOURCE_REQUIRED] Se requiere una unica exportacion JSON de origen."}
    return "[SRPG_PROFILE] Script/Plugin/Material y exportacion JSON identificados.\r\n[SRPG_RA01_ELIGIBLE_EXPERIMENTAL] Ruta de cache nativa; no certifica ejecucion ni cobertura total."
}
func Required()[]string{
    a:=[]string{"engine/IATraductora.exe"}
    for _,lang:=range []string{"opus_en_es","opus_ja_es"}{for _,n:=range ModelFiles{a=append(a,"engine/models/"+lang+"/"+n)}}
    sort.Strings(a);return a
}
func writeExclusive(path string,b []byte)error{
    if e:=ordinary(filepath.Dir(path),true);e!=nil{return e}
    f,e:=os.OpenFile(path,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return Err("OWNED_PATH_EXISTS")}
    _,we:=f.Write(b);se:=f.Sync();ce:=f.Close()
    if we!=nil||se!=nil||ce!=nil{_ = os.Remove(path);return Err("WRITE")};return nil
}
func atomicReceipt(path string,r Receipt)error{
    raw,e:=json.MarshalIndent(r,"","  ");if e!=nil{return Err("RECEIPT")}
    if e=ordinary(path,false);e!=nil{return e}
    f,e:=os.CreateTemp(filepath.Dir(path),".srpg-receipt-");if e!=nil{return Err("RECEIPT_WRITE")};tmp:=f.Name();defer os.Remove(tmp)
    _,we:=f.Write(raw);se:=f.Sync();ce:=f.Close()
    if we!=nil||se!=nil||ce!=nil||os.Rename(tmp,path)!=nil{return Err("RECEIPT_WRITE")};return nil
}
func ReadReceipt(game string)(Receipt,error){
    var r Receipt
    b,e:=readSmall(receiptPath(game),128<<10);if e!=nil{return r,e}
    if json.Unmarshal(b,&r)!=nil||r.Schema!=Schema||!safeName(r.Original)||!safeName(r.Source)||len(r.OriginalSHA)!=64||len(r.DataSHA)!=64||r.PluginSHA!=hashBytes(adapter)||len(r.Files)!=len(Required()){return r,Err("RECEIPT_INVALID")}
    for _,n:=range Required(){if len(r.Files[n])!=64{return r,Err("RECEIPT_INVALID")}}
    return r,nil
}
func verify(game string,active bool)(Receipt,error){
    r,e:=ReadReceipt(game);if e!=nil{return r,e}
    if r.Active!=active{return r,Err("STATE_MISMATCH")}
    p,e:=Inspect(filepath.Join(game,r.Original));if e!=nil||!p.Eligible||p.Packed||p.Source!=r.Source{return r,Err("PROFILE_CHANGED")}
    for _,x:=range []struct{path,sha string}{{filepath.Join(game,r.Original),r.OriginalSHA},{filepath.Join(game,"data.dts"),r.DataSHA}}{
        h,e:=digest(x.path);if e!=nil||h!=x.sha{return r,Err("ORIGINAL_CHANGED")}
    }
    for _,n:=range Required(){h,e:=digest(filepath.Join(State(game),filepath.FromSlash(n)));if e!=nil||h!=r.Files[n]{return r,Err("ASSET_HASH")}}
    if active{
        h,e:=digest(pluginPath(game));if e!=nil||h!=r.PluginSHA{return r,Err("PLUGIN_CHANGED")}
    }else if _,e:=os.Lstat(pluginPath(game));!os.IsNotExist(e){return r,Err("FOREIGN_PLUGIN")}
    if ordinary(cacheDir(game),true)!=nil||ordinary(cachePath(game),false)!=nil{return r,Err("CACHE_OWNERSHIP")}
    owner,e:=readSmall(filepath.Join(cacheDir(game),"owner.txt"),128)
    if e!=nil||string(owner)!=Schema+"\n"+r.OriginalSHA+"\n"{return r,Err("CACHE_OWNERSHIP")}
    return r,nil
}
func Verify(game string)(Receipt,error){return verify(game,true)}
func lock(game string)(func(),error){
    if e:=ordinary(State(game),true);e!=nil{return nil,e}
    path:=filepath.Join(State(game),"session.lock")
    f,e:=os.OpenFile(path,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return nil,Err("SESSION_BUSY")}
    _=f.Close();return func(){_ = os.Remove(path)},nil
}
func extract(path string,a Asset)error{
    if a.Size<1||a.Size>MaxAsset||len(a.SHA)!=64||a.Open==nil{return Err("PACKAGE_ASSET")}
    if e:=ordinary(filepath.Dir(path),true);e!=nil{return e}
    in,e:=a.Open();if e!=nil{return Err("PACKAGE_READ")};defer in.Close()
    out,e:=os.OpenFile(path,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if e!=nil{return Err("WRITE")}
    h:=sha256.New();n,we:=io.Copy(io.MultiWriter(out,h),io.LimitReader(in,a.Size+1));se:=out.Sync();ce:=out.Close()
    if we!=nil||se!=nil||ce!=nil||n!=a.Size||hex.EncodeToString(h.Sum(nil))!=a.SHA{_ = os.Remove(path);return Err("PACKAGE_HASH")};return nil
}
func Install(selected string,assets map[string]Asset)error{
    p,e:=Inspect(selected);if e!=nil{return e};if !p.Eligible||p.Packed{return Err("ROUTE_NOT_READY")}
    game:=filepath.Dir(p.Game)
    if _,e=os.Lstat(State(game));e==nil{
        release,e:=lock(game);if e!=nil{return e};defer release()
        r,e:=verify(game,false);if e!=nil{return e}
        if !strings.EqualFold(r.Original,filepath.Base(p.Game)){return Err("ORIGINAL_CHANGED")}
        for _,n:=range Required(){if a,ok:=assets[n];!ok||a.SHA!=r.Files[n]{return Err("RESTORED_VERSION_CHANGED")}}
        if e=writeExclusive(pluginPath(game),adapter);e!=nil{return e}
        r.Active=true;if e=atomicReceipt(receiptPath(game),r);e!=nil{_ = os.Remove(pluginPath(game));return e};return nil
    }else if !os.IsNotExist(e){return Err("STATE_PATH")}
    for _,path:=range []string{pluginPath(game),cacheDir(game)}{if _,e:=os.Lstat(path);!os.IsNotExist(e){return Err("FOREIGN_PATH")}}
    if len(assets)!=len(Required()){return Err("PACKAGE_SET")}
    exeHash,e:=digest(p.Game);if e!=nil{return e};dataHash,e:=digest(filepath.Join(game,"data.dts"));if e!=nil{return e}
    parent:=filepath.Dir(State(game))
    if e=os.Mkdir(parent,0700);e!=nil&&!os.IsExist(e){return Err("STATE_PATH")}
    if e=ordinary(parent,true);e!=nil{return e}
    stage,e:=os.MkdirTemp(parent,".srpg-install-");if e!=nil{return Err("STAGE")};defer os.RemoveAll(stage)
    r:=Receipt{Schema:Schema,Original:filepath.Base(p.Game),OriginalSHA:exeHash,DataSHA:dataHash,Source:p.Source,PluginSHA:hashBytes(adapter),Files:map[string]string{},Active:true}
    for _,n:=range Required(){
        a,ok:=assets[n];if !ok{return Err("PACKAGE_SET")}
        dest:=filepath.Join(stage,filepath.FromSlash(n));if e=os.MkdirAll(filepath.Dir(dest),0700);e!=nil{return Err("STAGE")}
        if e=extract(dest,a);e!=nil{return e};r.Files[n]=a.SHA
    }
    raw,_:=json.MarshalIndent(r,"","  ");if e=writeExclusive(filepath.Join(stage,"installation.json"),raw);e!=nil{return e}
    // Own only a freshly created directory and plugin. Never replace a
    // foreign folder or script. Keep the staged state until publication.
    if e=os.Mkdir(cacheDir(game),0700);e!=nil{return Err("FOREIGN_PATH")}
    committed:=false;madePlugin:=false
    defer func(){if !committed{
        if madePlugin{_ = os.Remove(pluginPath(game))}
        _ = os.Remove(cachePath(game));_ = os.Remove(filepath.Join(cacheDir(game),"owner.txt"));_ = os.Remove(cacheDir(game))
    }}()
    if e=writeExclusive(filepath.Join(cacheDir(game),"owner.txt"),[]byte(Schema+"\n"+exeHash+"\n"));e!=nil{return e}
    if e=writeExclusive(cachePath(game),[]byte("SERVIDOR_SRPG_RA01\t0\n"));e!=nil{return e}
    if e=writeExclusive(pluginPath(game),adapter);e!=nil{return e};madePlugin=true
    if _,e=os.Lstat(State(game));!os.IsNotExist(e){return Err("STATE_EXISTS")}
    if e=os.Rename(stage,State(game));e!=nil{return Err("STATE_PUBLISH")}
    committed=true;return nil
}
func Restore(game string)error{
    release,e:=lock(game);if e!=nil{return e};defer release()
    r,e:=Verify(game);if e!=nil{return e}
    // Remove the sole active integration. The owned cache, models and
    // receipt remain inactive for a verified reinstall and durable memory.
    if e=os.Remove(pluginPath(game));e!=nil{return Err("RESTORE_PLUGIN")}
    r.Active=false
    if e=atomicReceipt(receiptPath(game),r);e!=nil{_ = writeExclusive(pluginPath(game),adapter);return e}
    return nil
}
func Status(selected string)string{
    p,e:=Inspect(selected);if e!=nil{return "["+e.Error()+"]"}
    game:=filepath.Dir(p.Game);s:=p.Summary()
    r,e:=ReadReceipt(game)
    if e!=nil{
        if _,err:=os.Lstat(State(game));os.IsNotExist(err){return s+"\r\n[SRPG_NOT_INSTALLED]"}
        return s+"\r\n[SRPG_RECEIPT_INVALID]"
    }
    if _,e=verify(game,r.Active);e!=nil{return s+"\r\n["+e.Error()+"]"}
    if !r.Active{return s+"\r\n[SRPG_RESTORED] Plugin desactivado; memoria y modelos conservados."}
    s+=fmt.Sprintf("\r\n[SRPG_FILES_VERIFIED] %d/%d + plugin. Abrir Jugar SRPG con IA.exe.",len(r.Files),len(Required()))
    raw,e:=readSmall(filepath.Join(State(game),"status.json"),32<<10);if e!=nil{return s+"\r\n[SRPG_SESSION_NOT_OBSERVED]"}
    var report struct{Schema string `json:"schema"`;Phase string `json:"phase"`;Counts map[string]int `json:"counts"`}
    if json.Unmarshal(raw,&report)!=nil||report.Schema!=Schema{return s+"\r\n[SRPG_REPORT_INVALID]"}
    switch report.Phase{
    case "preparing","playing","prepared","stopped","failed":s+="\r\n[SRPG_LAST_REPORT] "+report.Phase
    default:s+="\r\n[SRPG_REPORT_UNKNOWN]"
    }
    for _,k:=range []string{"candidates","ready","memory","rejected","published","skipped","partial"}{if n,ok:=report.Counts[k];ok&&n>=0&&n<=1000000{s+=fmt.Sprintf(" | %s: %d",k,n)}}
    return s+"\r\nCache preparada no equivale a traduccion visible certificada."
}
