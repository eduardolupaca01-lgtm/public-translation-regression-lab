package srpgra

import (
    "crypto/sha256"
    "encoding/binary"
    "encoding/hex"
    "encoding/json"
    "io"
    "os"
    "path/filepath"
)
const LiveLauncher="SRPG IA.exe"
const LivePlanSchema="servidor-srpg-live-script-v1"
func(r InPlaceReceipt) LaunchName()string{
    if r.LauncherName==LiveLauncher{return LiveLauncher};return Launcher
}
type LivePlan struct{
    Schema string `json:"schema"`
    Original string `json:"original"`
    Offset int64 `json:"offset"`
    ScriptOffset int64 `json:"script_offset"`
    InsertOffset int64 `json:"insert_offset"`
    Count uint32 `json:"script_count"`
    Added int64 `json:"added"`
    RecordSHA string `json:"record_sha256"`
}
// Reconstruct exactly the original resource prefix, not a whole game copy.
// Only the project offset, script count and our one appended script record
// may differ. Whole-archive hash validation is performed by VerifyInPlace.
func copyOriginalPrefix(game string,r InPlaceReceipt,out io.Writer)error{
    live:=filepath.Join(game,"data.dts");h,e:=InspectPacked(live);if e!=nil{return e}
    f,e:=os.Open(live);if e!=nil{return Err("DTS_READ")};defer f.Close()
    hash:=sha256.New();dst:=io.MultiWriter(out,hash)
    copyN:=func(n int64)error{if n<0{return Err("LIVE_PLAN_BOUNDS")};_,e:=io.CopyN(dst,f,n);if e!=nil{return Err("DTS_READ")};return nil}
    if h.Project==r.Offset{
        if e=copyN(r.Offset);e!=nil{return e}
    }else{
        raw,e:=readSmall(filepath.Join(State(game),"native-plan.json"),4096);if e!=nil{return e}
        var p LivePlan
        if json.Unmarshal(raw,&p)!=nil||p.Schema!=LivePlanSchema||p.Original!=r.DataSHA||p.Offset!=r.Offset||p.ScriptOffset<168||p.InsertOffset<p.ScriptOffset+4||p.InsertOffset>r.Offset-4||p.Count<1||p.Count>4096||p.Added<16||p.Added>1<<20||h.Project!=r.Offset+p.Added||!validHash(p.RecordSHA){return Err("LIVE_PLAN_INVALID")}
        var header [168]byte
        if _,e=io.ReadFull(f,header[:]);e!=nil{return Err("DTS_READ")}
        if int64(binary.LittleEndian.Uint32(header[164:]))+168!=p.ScriptOffset{return Err("LIVE_SCRIPT_OFFSET")}
        binary.LittleEndian.PutUint32(header[20:],uint32(r.Offset-168))
        if _,e=dst.Write(header[:]);e!=nil{return e}
        if e=copyN(p.ScriptOffset-168);e!=nil{return e}
        var count [4]byte
        if _,e=io.ReadFull(f,count[:]);e!=nil||binary.LittleEndian.Uint32(count[:])!=p.Count+1{return Err("LIVE_SCRIPT_COUNT")}
        binary.LittleEndian.PutUint32(count[:],p.Count)
        if _,e=dst.Write(count[:]);e!=nil{return e}
        if e=copyN(p.InsertOffset-p.ScriptOffset-4);e!=nil{return e}
        record:=sha256.New()
        if _,e=io.CopyN(record,f,p.Added);e!=nil||hex.EncodeToString(record.Sum(nil))!=p.RecordSHA{return Err("LIVE_SCRIPT_CHANGED")}
        if e=copyN(r.Offset-p.InsertOffset);e!=nil{return e}
    }
    if hex.EncodeToString(hash.Sum(nil))!=r.PrefixSHA{return Err("DTS_PREFIX_CHANGED")}
    return nil
}
