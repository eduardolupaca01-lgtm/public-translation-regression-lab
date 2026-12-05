package srpgra

import (
    "bytes"
    "encoding/binary"
    "os"
    "path/filepath"
    "testing"
)
func TestRA05NativeScriptOriginalPrefixAndRestore(t *testing.T){
    game,r,original:=ownedInplaceFixture(t)
    root:=State(game);live:=filepath.Join(game,"data.dts")
    // Prepare a synthetic script prefix with a record boundary at 200.
    binary.LittleEndian.PutUint32(original[164:],0)
    binary.LittleEndian.PutUint32(original[168:],2)
    if e:=os.WriteFile(live,original,0600);e!=nil{t.Fatal(e)}
    r.PrefixSHA=hashBytes(original[:r.Offset]);r.DataSHA=hashBytes(original)
    r.LauncherName=LiveLauncher
    if e:=os.Rename(filepath.Join(game,Launcher),filepath.Join(game,LiveLauncher));e!=nil{t.Fatal(e)}
    if e:=writeInPlace(filepath.Join(root,"inplace.json"),r,false);e!=nil{t.Fatal(e)}
    record:=bytes.Repeat([]byte{0x4a},48);insert:=int64(200)
    shifted:=append(append(append([]byte{},original[:insert]...),record...),original[insert:]...)
    binary.LittleEndian.PutUint32(shifted[20:],uint32(r.Offset+int64(len(record))-168))
    binary.LittleEndian.PutUint32(shifted[168:],3)
    plan:=LivePlan{Schema:LivePlanSchema,Original:r.DataSHA,Offset:r.Offset,ScriptOffset:168,InsertOffset:insert,Count:2,Added:int64(len(record)),RecordSHA:hashBytes(record)}
    if e:=writeInPlace(filepath.Join(root,"native-plan.json"),plan,true);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(live,shifted,0600);e!=nil{t.Fatal(e)}
    if e:=writeInPlace(filepath.Join(root,"archive-state.json"),ArchiveState{Schema:InPlaceSchema,Current:hashBytes(shifted)},false);e!=nil{t.Fatal(e)}
    var prefix bytes.Buffer
    if e:=copyOriginalPrefix(game,r,&prefix);e!=nil{t.Fatal(e)}
    if !bytes.Equal(prefix.Bytes(),original[:r.Offset]){t.Fatal("prefix mismatch")}
    if _,e:=VerifyInPlace(game,true);e!=nil{t.Fatal(e)}
    if e:=RestoreInPlaceArchive(game);e!=nil{t.Fatal(e)}
    b,e:=os.ReadFile(live);if e!=nil||!bytes.Equal(b,original){t.Fatal("restore mismatch")}
    if _,e=os.Stat(filepath.Join(game,LiveLauncher));!os.IsNotExist(e){t.Fatal("launcher remained")}
}
