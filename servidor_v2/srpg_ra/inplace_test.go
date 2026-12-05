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
