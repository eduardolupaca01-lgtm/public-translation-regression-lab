package srpgra

import (
    "bytes"
    "io"
    "os"
    "path/filepath"
    "testing"
)
func publicationFixture(t *testing.T)(string,string,InPlaceReceipt,Asset,[]byte){
    t.Helper()
    game,r,original:=ownedInplaceFixture(t)
    root:=State(game);stage:=filepath.Join(filepath.Dir(root),".srpg-publication-test")
    b,e:=os.ReadFile(filepath.Join(root,filepath.FromSlash(LauncherAsset)));if e!=nil{t.Fatal(e)}
    if e=os.Remove(filepath.Join(game,Launcher));e!=nil{t.Fatal(e)}
    if e=os.Rename(root,stage);e!=nil{t.Fatal(e)}
    asset:=Asset{SHA:hashBytes(b),Size:int64(len(b)),Open:func()(io.ReadCloser,error){return io.NopCloser(bytes.NewReader(b)),nil}}
    return game,stage,r,asset,original
}
func checkPublished(t *testing.T,game string,original []byte){
    t.Helper()
    if _,e:=VerifyInPlace(game,true);e!=nil{t.Fatal(e)}
    after,e:=os.ReadFile(filepath.Join(game,"data.dts"));if e!=nil||!bytes.Equal(original,after){t.Fatal("original changed")}
    if _,e=os.Stat(filepath.Join(State(game),"juego"));!os.IsNotExist(e){t.Fatal("duplicate game")}
}
func TestSRPGPublicationCreateOnlyFallback(t *testing.T){
    game,stage,r,asset,original:=publicationFixture(t)
    if e:=os.MkdirAll(filepath.Join(stage,"catalog","empty","category"),0700);e!=nil{t.Fatal(e)}
    if e:=publishInPlaceInstallation(stage,game,r,asset,func(string,string)error{return os.ErrPermission});e!=nil{t.Fatal(e)}
    checkPublished(t,game,original)
    if e:=RestoreInPlaceArchive(game);e!=nil{t.Fatal(e)}
}
func TestSRPGPublicationRejectsCorruptAndForeignFiles(t *testing.T){
    game,stage,r,asset,_:=publicationFixture(t)
    if e:=os.WriteFile(filepath.Join(stage,"foreign.txt"),[]byte("unknown"),0600);e!=nil{t.Fatal(e)}
    if e:=publishInPlaceInstallation(stage,game,r,asset,os.Rename);e==nil||e.Error()!="SRPG_STAGE_FOREIGN_FILE"{t.Fatalf("foreign stage: %v",e)}
    if e:=os.Remove(filepath.Join(stage,"foreign.txt"));e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(filepath.Join(stage,BackupTail),[]byte("corrupt"),0600);e!=nil{t.Fatal(e)}
    if e:=publishInPlaceInstallation(stage,game,r,asset,os.Rename);e==nil||e.Error()!="SRPG_STAGE_HASH"{t.Fatalf("corrupt stage: %v",e)}
    if _,e:=os.Stat(State(game));!os.IsNotExist(e){t.Fatal("invalid state published")}
    if _,e:=os.Stat(filepath.Join(game,Launcher));!os.IsNotExist(e){t.Fatal("invalid launcher published")}
}
func TestSRPGPublicationDoesNotAdoptForeignDestination(t *testing.T){
    game,stage,r,asset,_:=publicationFixture(t)
    if e:=os.Mkdir(State(game),0700);e!=nil{t.Fatal(e)}
    foreign:=filepath.Join(State(game),"foreign.txt")
    if e:=os.WriteFile(foreign,[]byte("keep"),0600);e!=nil{t.Fatal(e)}
    if e:=publishInPlaceInstallation(stage,game,r,asset,os.Rename);e==nil||e.Error()!="SRPG_STATE_EXISTS"{t.Fatalf("foreign state: %v",e)}
    if b,e:=os.ReadFile(foreign);e!=nil||string(b)!="keep"{t.Fatal("foreign file changed")}
}
func TestSRPGPublicationRollbackOnLauncherConflict(t *testing.T){
    game,stage,r,asset,original:=publicationFixture(t)
    foreign:=filepath.Join(game,Launcher)
    if e:=os.WriteFile(foreign,[]byte("foreign launcher"),0600);e!=nil{t.Fatal(e)}
    if e:=publishInPlaceInstallation(stage,game,r,asset,func(string,string)error{return os.ErrPermission});e==nil{t.Fatal("foreign launcher accepted")}
    if b,e:=os.ReadFile(foreign);e!=nil||string(b)!="foreign launcher"{t.Fatal("foreign launcher changed")}
    if _,e:=os.Stat(State(game));!os.IsNotExist(e){t.Fatal("incomplete state retained")}
    if b,e:=os.ReadFile(filepath.Join(game,"data.dts"));e!=nil||!bytes.Equal(b,original){t.Fatal("original changed")}
}
