package main

import (
    "os"
    "path/filepath"
    "strings"
    "testing"
)

func softpalRestoreFixture(t *testing.T,partial bool)(string,[]byte,[]byte){
    t.Helper()
    root:=t.TempDir()
    script0:=[]byte("Sv20\x00\x01\x02\x03original")
    text0:=[]byte("_TEXT_LIST__example original")
    script1:=[]byte("Sv20\x00\x01\x02\x03spanish!")
    text1:=[]byte("_TEXT_LIST__example original,translated")
    dataDir:=filepath.Join(root,"data")
    if e:=os.MkdirAll(dataDir,0700);e!=nil{t.Fatal(e)}
    game:=append([]byte("MZ"),make([]byte,256)...)
    if e:=os.WriteFile(filepath.Join(root,"trial.exe"),game,0600);e!=nil{t.Fatal(e)}
    appliedText:=text1
    if partial{appliedText=text0}
    for _,it:=range []struct{n string;b []byte}{
        {"script.src",script1},{"TEXT.DAT",appliedText},
    }{
        if e:=os.WriteFile(filepath.Join(dataDir,it.n),it.b,0600);e!=nil{t.Fatal(e)}
    }
    softpalRoot:=filepath.Join(root,filepath.FromSlash(softpalSideRelative))
    backup:=filepath.Join(softpalRoot,"backup")
    if e:=os.MkdirAll(backup,0700);e!=nil{t.Fatal(e)}
    os.WriteFile(filepath.Join(backup,"script.src.original"),script0,0600)
    os.WriteFile(filepath.Join(backup,"TEXT.DAT.original"),text0,0600)
    launcher:=append([]byte("MZ"),make([]byte,1024)...)
    os.WriteFile(filepath.Join(root,softpalLauncherName),launcher,0600)
    hashes:=make(map[string]string)
    for _,name:=range bgiModelAssets{
        path:=filepath.Join(softpalRoot,"engine",filepath.FromSlash(name))
        if e:=os.MkdirAll(filepath.Dir(path),0700);e!=nil{t.Fatal(e)}
        contents:=[]byte("fixture "+name)
        if e:=os.WriteFile(path,contents,0600);e!=nil{t.Fatal(e)}
        hashes[name]=softpalHash(contents)
    }
    rc:=softpalReceipt{
        Schema:"ia-softpal-install-v1",
        State:"installed",GameEXE:"trial.exe",GameSHA:softpalHash(game),
        OriginalScript:softpalHash(script0),OriginalText:softpalHash(text0),
        NewScript:softpalHash(script1),NewText:softpalHash(text1),
        LauncherSHA:softpalHash(launcher),
        EngineFiles:hashes,Translated:3,Skipped:2,
    }
    if partial{rc.State="prepared"}
    if e:=softpalWriteReceipt(root,rc,false);e!=nil{t.Fatal(e)}
    return root,script0,text0
}

func TestSoftpalRestoreExactAndPartial(t *testing.T){
    for _,partial:=range []bool{false,true}{
        name:="installed"
        if partial{name="prepared"}
        t.Run(name,func(t *testing.T){
            root,origScript,origText:=softpalRestoreFixture(t,partial)
            if e:=softpalRestore(root);e!=nil{t.Fatal(e)}
            script,e:=os.ReadFile(filepath.Join(root,"data","script.src"));if e!=nil{t.Fatal(e)}
            text,e:=os.ReadFile(filepath.Join(root,"data","TEXT.DAT"));if e!=nil{t.Fatal(e)}
            if string(script)!=string(origScript)||string(text)!=string(origText){
                t.Fatal("original game data did not survive restoration")
            }
            if _,e:=os.Lstat(softpalReceiptPath(root));!os.IsNotExist(e){t.Fatal("receipt not cleared")}
            if _,e:=os.Lstat(filepath.Join(root,softpalLauncherName));!os.IsNotExist(e){
                t.Fatal("launcher not cleared")
            }
        })
    }
}
func TestSoftpalRestoreRejectsThirdPartyChange(t *testing.T){
    root,_,_:=softpalRestoreFixture(t,false)
    changed:=filepath.Join(root,"data","TEXT.DAT")
    os.WriteFile(changed,[]byte("modified externally"),0600)
    if e:=softpalRestore(root);e==nil{t.Fatal("foreign change must block restore")}
    if _,e:=os.Lstat(softpalReceiptPath(root));e!=nil{
        t.Fatal("foreign change must preserve receipt")
    }
}

func TestSoftpalRestoreResumesInterruptedCleanup(t *testing.T){
    root,origScript,origText:=softpalRestoreFixture(t,false)
    rc,e:=softpalReadReceipt(root)
    if e!=nil{t.Fatal(e)}
    rc.State="restoring"
    if e:=softpalWriteReceipt(root,rc,true);e!=nil{t.Fatal(e)}
    script,text:=softpalDataFiles(root)
    if e:=os.WriteFile(script,origScript,0600);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(text,origText,0600);e!=nil{t.Fatal(e)}
    model:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"engine",
        filepath.FromSlash(bgiModelAssets[0]))
    if e:=os.Remove(model);e!=nil{t.Fatal(e)}
    if e:=os.Remove(filepath.Join(root,softpalLauncherName));e!=nil{t.Fatal(e)}
    if e:=os.Remove(filepath.Join(root,filepath.FromSlash(softpalSideRelative),
        "backup","TEXT.DAT.original"));e!=nil{t.Fatal(e)}
    if e:=softpalRestore(root);e!=nil{t.Fatalf("cannot resume cleanup: %v",e)}
    if _,e:=os.Lstat(softpalReceiptPath(root));!os.IsNotExist(e){
        t.Fatal("receipt survived successful resumed cleanup")
    }
}

func TestSoftpalReadyInstallRestoresWithoutRunningOPUS(t *testing.T){
    root,scriptOriginal,textOriginal:=softpalRestoreFixture(t,false)
    script,text:=softpalDataFiles(root)
    if e:=os.WriteFile(script,scriptOriginal,0600);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(text,textOriginal,0600);e!=nil{t.Fatal(e)}
    receipt,e:=softpalReadReceipt(root)
    if e!=nil{t.Fatal(e)}
    receipt.State="ready"
    receipt.NewScript=receipt.OriginalScript
    receipt.NewText=receipt.OriginalText
    receipt.Translated=0
    receipt.Skipped=8093
    if e:=softpalWriteReceipt(root,receipt,true);e!=nil{t.Fatal(e)}
    if state,e:=softpalInspect(root);e!=nil||!strings.Contains(state,"SoftPAL instalado"){
        t.Fatalf("ready state should permit playing without OPUS preparation: %s, %v",state,e)
    }
    batch:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"batch")
    if e:=os.MkdirAll(batch,0700);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(filepath.Join(batch,"worker.lock"),[]byte("1"),0600);e!=nil{t.Fatal(e)}
    ready:=filepath.Join(batch,"live-ready-v3")
    if e:=os.Mkdir(ready,0700);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(filepath.Join(ready,strings.Repeat("a",64)+".json"),[]byte("{}"),0600);e!=nil{t.Fatal(e)}
    if e:=softpalRestore(root);e!=nil{t.Fatal(e)}
    if data,_:=os.ReadFile(script);string(data)!=string(scriptOriginal){t.Fatal("script changed")}
    if data,_:=os.ReadFile(text);string(data)!=string(textOriginal){t.Fatal("text changed")}
    if _,e:=os.Lstat(filepath.Join(batch,"worker.lock"));!os.IsNotExist(e){
        t.Fatal("owned lock file still exists after restoring completed session")
    }
    if _,e:=os.Lstat(ready);!os.IsNotExist(e){t.Fatal("session ready cache remains after Restore")}
}

func TestSoftpalRestorePreservesGameLocalTranslationMemory(t *testing.T){
    root,_,_:=softpalRestoreFixture(t,false)
    folder:=filepath.Join(root,"IA Traductora",".local","SoftPAL","cache")
    if e:=os.MkdirAll(folder,0700);e!=nil{t.Fatal(e)}
    for _,item:=range []struct{name string; contents string}{
        {"translation-memory-v2.sqlite3","SQLite game-local memory"},
        {"translation-memory-v2.sqlite3-wal","game-local pending writes"},
        {"translation-memory-v2.sqlite3-shm","game-local shared memory"},
    }{
        path:=filepath.Join(folder,item.name)
        if e:=os.WriteFile(path,[]byte(item.contents),0600);e!=nil{t.Fatal(e)}
    }
    if e:=softpalRestore(root);e!=nil{t.Fatal(e)}
    for _,item:=range []struct{name string; contents string}{
        {"translation-memory-v2.sqlite3","SQLite game-local memory"},
        {"translation-memory-v2.sqlite3-wal","game-local pending writes"},
        {"translation-memory-v2.sqlite3-shm","game-local shared memory"},
    }{
        bytes,e:=os.ReadFile(filepath.Join(folder,item.name))
        if e!=nil||string(bytes)!=item.contents{
            t.Fatalf("restore erased or changed saved OPUS translations %s: %v",item.name,e)
        }
    }
    if _,e:=os.Stat(filepath.Join(root,"IA Traductora",".local","Rpg","cache","translation-memory-v2.sqlite3"));!os.IsNotExist(e){
        t.Fatal("SoftPAL must not write translation memory in the RPG engine")
    }
}
