package srpgra

import("bytes";"os";"path/filepath";"testing")
func TestRA03BackupOnlyProjectTail(t *testing.T){
    selected:=packedFixture(t);game:=filepath.Dir(selected);path:=filepath.Join(game,"data.dts")
    raw,e:=os.ReadFile(path);if e!=nil{t.Fatal(e)}
    h,e:=InspectPacked(path);if e!=nil{t.Fatal(e)}
    backup:=filepath.Join(game,"original-project.bin")
    all,prefix,tail,e:=backupProject(path,backup,h);if e!=nil{t.Fatal(e)}
    if all!=hashBytes(raw)||prefix!=hashBytes(raw[:h.Project])||tail!=hashBytes(raw[h.Project:]){t.Fatal("hash mismatch")}
    b,e:=os.ReadFile(backup);if e!=nil||!bytes.Equal(b,raw[h.Project:]){t.Fatal("wrong backup")}
    if _,e=os.Stat(filepath.Join(game,"juego"));!os.IsNotExist(e){t.Fatal("duplicate game")}
    after,e:=os.ReadFile(path);if e!=nil||!bytes.Equal(after,raw){t.Fatal("original changed")}
}
func TestRA03PublishDirectoryNoOverwrite(t *testing.T){
    root:=t.TempDir();stage:=filepath.Join(root,"stage");dest:=filepath.Join(root,"dest")
    if e:=os.Mkdir(stage,0700);e!=nil{t.Fatal(e)}
    if e:=os.Mkdir(dest,0700);e!=nil{t.Fatal(e)}
    if e:=publishDirectory(stage,dest);e==nil{t.Fatal("foreign state overwritten")}
    if e:=os.Remove(dest);e!=nil{t.Fatal(e)}
    if e:=publishDirectory(stage,dest);e!=nil{t.Fatal(e)}
}

func ownedInplaceFixture(t *testing.T)(string,InPlaceReceipt,[]byte){
    t.Helper()
    selected:=packedFixture(t);game:=filepath.Dir(selected);root:=State(game)
    if e:=os.MkdirAll(root,0700);e!=nil{t.Fatal(e)}
    if e:=os.Mkdir(filepath.Join(root,"catalog"),0700);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(filepath.Join(root,"catalog","map.json"),[]byte("{\"name\":\"Training\"}"),0600);e!=nil{t.Fatal(e)}
    r:=InPlaceReceipt{Schema:InPlaceSchema,Original:filepath.Base(selected),Files:map[string]string{},OriginalFiles:map[string]string{},Active:true}
    for _,n:=range PackedRequired(){
        p:=filepath.Join(root,filepath.FromSlash(n))
        if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{t.Fatal(e)}
        b:=[]byte("fixture "+n)
        if e:=os.WriteFile(p,b,0600);e!=nil{t.Fatal(e)}
        r.Files[n]=hashBytes(b)
    }
    for _,n:=range []string{r.Original,"runtime.rts"}{h,e:=digest(filepath.Join(game,n));if e!=nil{t.Fatal(e)};r.OriginalFiles[n]=h}
    r.OriginalSHA=r.OriginalFiles[r.Original]
    live:=filepath.Join(game,"data.dts");original,e:=os.ReadFile(live);if e!=nil{t.Fatal(e)}
    h,e:=InspectPacked(live);if e!=nil{t.Fatal(e)}
    r.Offset=h.Project;r.DataSHA,r.PrefixSHA,r.BackupSHA,e=backupProject(live,filepath.Join(root,BackupTail),h);if e!=nil{t.Fatal(e)}
    r.Catalog,e=catalogHashes(filepath.Join(root,"catalog"));if e!=nil{t.Fatal(e)}
    if e=writeInPlace(filepath.Join(root,"inplace.json"),r,true);e!=nil{t.Fatal(e)}
    if e=writeInPlace(filepath.Join(root,"archive-state.json"),ArchiveState{Schema:InPlaceSchema,Current:r.DataSHA},true);e!=nil{t.Fatal(e)}
    if e=copyLauncherBack(root,game);e!=nil{t.Fatal(e)}
    return game,r,original
}
func TestRA04RestoreWithoutRunningOldWorker(t *testing.T){
    game,r,original:=ownedInplaceFixture(t);root:=State(game)
    modified:=append(append([]byte{},original[:r.Offset]...),bytes.Repeat([]byte("B"),96)...)
    if e:=os.WriteFile(filepath.Join(game,"data.dts"),modified,0600);e!=nil{t.Fatal(e)}
    if e:=writeInPlace(filepath.Join(root,"archive-state.json"),ArchiveState{Schema:InPlaceSchema,Current:hashBytes(modified),Fields:3,Published:2},false);e!=nil{t.Fatal(e)}
    if e:=RestoreInPlaceArchive(game);e!=nil{t.Fatal(e)}
    after,e:=os.ReadFile(filepath.Join(game,"data.dts"));if e!=nil||!bytes.Equal(after,original){t.Fatal("restore mismatch")}
    if _,e=os.Stat(filepath.Join(game,Launcher));!os.IsNotExist(e){t.Fatal("launcher still installed")}
    if _,e=VerifyInPlace(game,false);e!=nil{t.Fatal(e)}
}
func TestRA04RetiresFailedUnmodifiedInstallation(t *testing.T){
    game,r,original:=ownedInplaceFixture(t);root:=State(game)
    if e:=os.WriteFile(filepath.Join(root,"memory.sqlite3"),[]byte("old memory"),0600);e!=nil{t.Fatal(e)}
    if e:=RetireUnmodifiedInPlace(game);e!=nil{t.Fatal(e)}
    if _,e:=os.Stat(root);!os.IsNotExist(e){t.Fatal("old active state")}
    if _,e:=os.Stat(filepath.Join(game,Launcher));!os.IsNotExist(e){t.Fatal("old launcher")}
    retired:=filepath.Join(filepath.Dir(root),"SRPG-RA03-respaldo")
    b,e:=os.ReadFile(filepath.Join(retired,"memory.sqlite3"));if e!=nil||string(b)!="old memory"{t.Fatal("memory lost")}
    b,e=os.ReadFile(filepath.Join(game,"data.dts"));if e!=nil||!bytes.Equal(b,original)||hashBytes(b)!=r.DataSHA{t.Fatal("original changed")}
}
