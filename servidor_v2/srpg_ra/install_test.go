package srpgra

import (
    "bytes"
    "io"
    "os"
    "path/filepath"
    "testing"
)
func fixture(t *testing.T)string{
    t.Helper();root:=t.TempDir();b:=make([]byte,256);copy(b,[]byte("MZ"));b[60]=128;copy(b[128:],[]byte("PE\x00\x00"))
    for _,d:=range []string{"Script","Plugin","Material","Localization/English","Save"}{if e:=os.MkdirAll(filepath.Join(root,filepath.FromSlash(d)),0700);e!=nil{t.Fatal(e)}}
    for name,data:=range map[string][]byte{"game.exe":b,"data.dts":[]byte("synthetic native data"),"runtime.rts":[]byte("synthetic resources"),"Script/fixture.js":[]byte("var TextRenderer={drawText:function(){}};function ScriptCall_Draw(){}"),"Localization/English/players.json":[]byte("[{\"id\":1,\"name\":\"Guardian\"}]"),"Save/save01.sav":[]byte("unchanged save")}{
        if e:=os.WriteFile(filepath.Join(root,filepath.FromSlash(name)),data,0600);e!=nil{t.Fatal(e)}
    }
    return filepath.Join(root,"game.exe")
}
func assets()map[string]Asset{
    a:=map[string]Asset{}
    for _,n:=range Required(){b:=[]byte("fixture asset "+n);copyBytes:=append([]byte{},b...);a[n]=Asset{SHA:hashBytes(b),Size:int64(len(b)),Open:func()(io.ReadCloser,error){return io.NopCloser(bytes.NewReader(copyBytes)),nil}}}
    return a
}
func TestSRPGIndependentLifecycle(t *testing.T){
    selected:=fixture(t);game:=filepath.Dir(selected);a:=assets()
    p,e:=Inspect(selected);if e!=nil||!p.Eligible{t.Fatalf("%+v %v",p,e)}
    data,_:=os.ReadFile(filepath.Join(game,"data.dts"));save,_:=os.ReadFile(filepath.Join(game,"Save","save01.sav"))
    if e=Install(selected,a);e!=nil{t.Fatal(e)}
    if _,e=Verify(game);e!=nil{t.Fatal(e)}
    if e=Install(selected,a);e==nil{t.Fatal("overwrite accepted")}
    if e=os.WriteFile(filepath.Join(State(game),"memory.sqlite3"),[]byte("memory"),0600);e!=nil{t.Fatal(e)}
    release,e:=lock(game);if e!=nil{t.Fatal(e)}
    if e=Restore(game);e==nil{t.Fatal("active restoration accepted")};release()
    if e=Restore(game);e!=nil{t.Fatal(e)}
    if _,e=os.Stat(pluginPath(game));!os.IsNotExist(e){t.Fatal("plugin still active")}
    if e=Install(selected,a);e!=nil{t.Fatal(e)}
    if _,e=Verify(game);e!=nil{t.Fatal(e)}
    for path,want:=range map[string][]byte{filepath.Join(game,"data.dts"):data,filepath.Join(game,"Save","save01.sav"):save,filepath.Join(State(game),"memory.sqlite3"):[]byte("memory")}{
        b,e:=os.ReadFile(path);if e!=nil||!bytes.Equal(b,want){t.Fatal("original or memory changed")}
    }
}
func TestSRPGRejectPackedForeignAndAmbiguous(t *testing.T){
    selected:=fixture(t);game:=filepath.Dir(selected)
    if e:=os.RemoveAll(filepath.Join(game,"Script"));e!=nil{t.Fatal(e)}
    p,e:=Inspect(selected);if e!=nil||p.Eligible{t.Fatal("packed route accepted")}
    if e=Install(selected,assets());e==nil{t.Fatal("packed installation accepted")}
    selected=fixture(t);game=filepath.Dir(selected)
    if e=os.WriteFile(pluginPath(game),[]byte("foreign"),0600);e!=nil{t.Fatal(e)}
    if e=Install(selected,assets());e==nil{t.Fatal("foreign script overwritten")}
    b,_:=os.ReadFile(pluginPath(game));if string(b)!="foreign"{t.Fatal("foreign script changed")}
    selected=fixture(t);game=filepath.Dir(selected)
    if e=os.Mkdir(filepath.Join(game,"Localization","Japanese"),0700);e!=nil{t.Fatal(e)}
    if e=os.WriteFile(filepath.Join(game,"Localization","Japanese","players.json"),[]byte("[]"),0600);e!=nil{t.Fatal(e)}
    p,e=Inspect(selected);if e!=nil||p.Eligible{t.Fatal("ambiguous source accepted")}
}
func TestSRPGRejectCorruptAssetBeforePublication(t *testing.T){
    selected:=fixture(t);game:=filepath.Dir(selected);a:=assets()
    z:=a["engine/IATraductora.exe"];z.SHA=string(bytes.Repeat([]byte{'a'},64));a["engine/IATraductora.exe"]=z
    if e:=Install(selected,a);e==nil||e.Error()!="SRPG_PACKAGE_HASH"{t.Fatalf("wrong rejection: %v",e)}
    if _,e:=os.Stat(pluginPath(game));!os.IsNotExist(e){t.Fatal("plugin leaked")}
    if _,e:=os.Stat(State(game));!os.IsNotExist(e){t.Fatal("receipt leaked")}
}

func TestSRPGOrdinaryUnicodePathsAndPEErrors(t *testing.T){
    root:=filepath.Join(t.TempDir(),"Partida de prueba á日本")
    if e:=os.Mkdir(root,0700);e!=nil{t.Fatal(e)}
    selected:=filepath.Join(root,"Juego de prueba.exe")
    b:=make([]byte,256);copy(b,[]byte("MZ"));b[60]=128;copy(b[128:],[]byte("PE\x00\x00"))
    if e:=os.WriteFile(selected,b,0600);e!=nil{t.Fatal(e)}
    if e:=ordinary(root,true);e!=nil{t.Fatalf("ordinary directory: %v",e)}
    if e:=ordinary(selected,false);e!=nil{t.Fatalf("ordinary file: %v",e)}
    if e:=checkPE(selected);e!=nil{t.Fatalf("valid PE: %v",e)}
    if e:=checkPE(filepath.Join(root,"missing.exe"));e==nil||e.Error()!="SRPG_MISSING_FILE"{t.Fatalf("wrong missing-path diagnosis: %v",e)}
    b[128]='X';if e:=os.WriteFile(selected,b,0600);e!=nil{t.Fatal(e)}
    if e:=checkPE(selected);e==nil||e.Error()!="SRPG_EXE_INVALID"{t.Fatalf("invalid PE accepted: %v",e)}
}
func TestSRPGRefusesSymlinkAncestors(t *testing.T){
    root:=t.TempDir();real:=filepath.Join(root,"real");link:=filepath.Join(root,"link")
    if e:=os.Mkdir(real,0700);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(filepath.Join(real,"file"),[]byte("fixture"),0600);e!=nil{t.Fatal(e)}
    if e:=os.Symlink(real,link);e!=nil{t.Skipf("host does not allow symlinks: %v",e)}
    if e:=ordinary(link,true);e==nil||e.Error()!="SRPG_LINK_REFUSED"{t.Fatalf("link directory not rejected: %v",e)}
    if e:=ordinary(filepath.Join(link,"file"),false);e==nil||e.Error()!="SRPG_LINK_REFUSED"{t.Fatalf("link ancestor not rejected: %v",e)}
}
