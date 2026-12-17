package main

import (
    "archive/zip"
    "bytes"
    "encoding/binary"
    "os"
    "path/filepath"
    "testing"
)

func softpalTestPackage(t *testing.T)*packageReader{
    t.Helper()
    var output bytes.Buffer
    writer:=zip.NewWriter(&output)
    manifest:=packageManifest{Files:make(map[string]string)}
    for _,name:=range bgiModelAssets {
        payload:=[]byte("owned model test "+name)
        if name=="IATraductora.exe"{
            payload=make([]byte,1100)
            copy(payload[:2],"MZ")
        }
        entry,e:=writer.Create(name)
        if e!=nil{t.Fatal(e)}
        if _,e=entry.Write(payload);e!=nil{t.Fatal(e)}
        manifest.Files[name]=softpalHash(payload)
    }
    launch:=make([]byte,1200)
    copy(launch[:2],"MZ")
    binary.LittleEndian.PutUint32(launch[60:64],0x80)
    copy(launch[0x80:0x84],[]byte{'P','E',0,0})
    binary.LittleEndian.PutUint16(launch[0x84:0x86],0x8664)
    binary.LittleEndian.PutUint16(launch[0x80+24:0x80+26],0x20b)
    name:="softpal/SoftPAL IA.exe"
    entry,e:=writer.Create(name)
    if e!=nil{t.Fatal(e)}
    if _,e=entry.Write(launch);e!=nil{t.Fatal(e)}
    manifest.Files[name]=softpalHash(launch)
    if e=writer.Close();e!=nil{t.Fatal(e)}
    reader,e:=zip.NewReader(bytes.NewReader(output.Bytes()),int64(output.Len()))
    if e!=nil{t.Fatal(e)}
    files:=make(map[string]*zip.File)
    for _,entry:=range reader.File{files[entry.Name]=entry}
    return &packageReader{archive:reader,files:files,manifest:manifest}
}

func TestSoftpalQuickInstallDoesNotTranslateBeforePlay(t *testing.T){
    root,game:=softpalTestGame(t)
    old,english,table,_:=softpalPatchFixture()
    pac:=softpalTestPAC()
    location:=bytes.Index(pac,[]byte("Sv20"))
    if location<0{t.Fatal("fixture PAC missing scenario")}
    copy(pac[location:location+len(old)],old)
    if e:=os.WriteFile(filepath.Join(root,"data.pac"),pac,0600);e!=nil{t.Fatal(e)}
    if e:=os.Mkdir(filepath.Join(root,"data"),0700);e!=nil{t.Fatal(e)}
    script:=filepath.Join(root,"data","script.src")
    text:=filepath.Join(root,"data","TEXT.DAT")
    if e:=os.WriteFile(script,english,0600);e!=nil{t.Fatal(e)}
    if e:=os.WriteFile(text,table,0600);e!=nil{t.Fatal(e)}
    pkg:=softpalTestPackage(t)
    if e:=softpalInstallPackage(game,pkg);e!=nil{t.Fatal(e)}
    receipt,e:=softpalReadReceipt(root)
    if e!=nil{t.Fatal(e)}
    if receipt.State!="ready"||receipt.Translated!=0||receipt.Skipped!=3{
        t.Fatalf("installer incorrectly started OPUS: %+v",receipt)
    }
    if receipt.NewText!=receipt.OriginalText||receipt.NewScript!=receipt.OriginalScript{
        t.Fatal("installer rewrote game dialogue before opening the game")
    }
    s,e:=os.ReadFile(script);if e!=nil{t.Fatal(e)}
    x,e:=os.ReadFile(text);if e!=nil{t.Fatal(e)}
    if !bytes.Equal(s,english)||!bytes.Equal(x,table){
        t.Fatal("quick install changed authored game resources")
    }
    batch:=filepath.Join(root,filepath.FromSlash(softpalSideRelative),"batch")
    for _,name:=range []string{"progress.json","results.json","worker.pid"}{
        if _,e:=os.Lstat(filepath.Join(batch,name));!os.IsNotExist(e){
            t.Fatalf("installation started translation before gameplay: %s",name)
        }
    }
    if _,e:=os.Lstat(filepath.Join(root,softpalLauncherName));e!=nil{
        t.Fatal("SoftPAL IA.exe not installed")
    }
    if e:=softpalRestore(root);e!=nil{t.Fatalf("quick installation cannot be restored: %v",e)}
    if _,e:=os.Lstat(softpalReceiptPath(root));!os.IsNotExist(e){
        t.Fatal("receipt not removed by verified Restore")
    }
}
