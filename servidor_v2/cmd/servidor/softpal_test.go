package main

import (
    "bytes"
    "encoding/binary"
    "os"
    "path/filepath"
    "testing"
)

func softpalTestTextTable() []byte {
    data:=make([]byte,16)
    copy(data[:12],"_TEXT_LIST__")
    binary.LittleEndian.PutUint32(data[12:16],2)
    for i,entry:=range []string{"Original title","Dialogue with <br> protected"} {
        block:=make([]byte,4)
        binary.LittleEndian.PutUint32(block,uint32(i))
        data=append(data,block...)
        data=append(data,[]byte(entry)...)
        data=append(data,0)
    }
    // The reference archive appends a second language after the source table.
    return append(data,[]byte("another locale")...)
}
func softpalTestPAC() []byte {
    type entry struct {name string; data []byte}
    all:=[]entry{
        {"POINT.DAT",append([]byte("$POINT_LIST_****"),[]byte{4,0,0,0}...)},
        {"SCRIPT.SRC",append([]byte("Sv20"),bytes.Repeat([]byte{0},60)...)},
        {"TEXT.DAT",append([]byte("$TEXT_LIST__"),bytes.Repeat([]byte{0},36)...)},
    }
    result:=make([]byte,0x800+40*len(all)+4)
    copy(result[:4],"PAC ")
    binary.LittleEndian.PutUint32(result[8:],uint32(len(all)))
    var previous uint32
    for i,item:=range all{
        idx:=0x800+40*i
        binary.LittleEndian.PutUint32(result[idx:],previous)
        copy(result[idx+4:],item.name)
        binary.LittleEndian.PutUint32(result[idx+36:],uint32(len(item.data)))
        previous=uint32(len(result))
        result=append(result,item.data...)
    }
    return append(result,0,0,0,0)
}
func softpalTestGame(t *testing.T) (string,string) {
    t.Helper()
    root:=t.TempDir()
    if err:=os.Mkdir(filepath.Join(root,"dll"),0700);err!=nil{t.Fatal(err)}
    exe:=filepath.Join(root,"trial.exe")
    game:=append([]byte("MZ"),bytes.Repeat([]byte{0},254)...)
    game=append(game,[]byte("PAL.dll")...)
    if err:=os.WriteFile(exe,game,0600);err!=nil{t.Fatal(err)}
    dll:=append([]byte("MZ"),bytes.Repeat([]byte{0},254)...)
    if err:=os.WriteFile(filepath.Join(root,"dll","PAL.dll"),dll,0600);err!=nil{t.Fatal(err)}
    if err:=os.WriteFile(filepath.Join(root,"data.pac"),softpalTestPAC(),0600);err!=nil{t.Fatal(err)}
    return root,exe
}

func TestSoftpalPackagedDetection(t *testing.T){
    _,exe:=softpalTestGame(t)
    p,e:=detectSoftpal(exe)
    if e!=nil{t.Fatal(e)}
    if p.Source!="packaged"||p.PACEntries!=3||p.ReadyForPatch||p.TextMarker!="$TEXT_LIST__"{
        t.Fatalf("unexpected packaged profile: %+v",p)
    }
}
func TestSoftpalLooseOverridesArePaired(t *testing.T){
    root,exe:=softpalTestGame(t)
    if err:=os.Mkdir(filepath.Join(root,"data"),0700);err!=nil{t.Fatal(err)}
    script:=append([]byte("Sv20"),bytes.Repeat([]byte{1},60)...)
    text:=softpalTestTextTable()
    if err:=os.WriteFile(filepath.Join(root,"data","script.src"),script,0600);err!=nil{t.Fatal(err)}
    if _,e:=detectSoftpal(exe);e!=softpalBadSource{t.Fatalf("half-patch accepted: %v",e)}
    if err:=os.WriteFile(filepath.Join(root,"data","TEXT.DAT"),text,0600);err!=nil{t.Fatal(err)}
    profile,e:=detectSoftpal(exe)
    if e!=nil||profile.Source!="loose"||profile.TextSHA256!=softpalHash(text)||profile.OriginalTextEntries!=2{
        t.Fatalf("unexpected loose profile: %+v, %v",profile,e)
    }
}
func TestSoftpalRejectsCorruptedPACAndSymlinks(t *testing.T){
    root,exe:=softpalTestGame(t)
    pac:=softpalTestPAC()
    pac[8]=0xff
    os.WriteFile(filepath.Join(root,"data.pac"),pac,0600)
    if _,e:=detectSoftpal(exe);e!=softpalBadArchive{t.Fatalf("corrupt PAC accepted: %v",e)}
    pac=softpalTestPAC()
    pac[0x800+36]=0xff
    os.WriteFile(filepath.Join(root,"data.pac"),pac,0600)
    if _,e:=detectSoftpal(exe);e!=softpalBadArchive{t.Fatalf("invalid length accepted: %v",e)}
}
func TestSoftpalRejectsForeignExecutables(t *testing.T){
    root,exe:=softpalTestGame(t)
    os.WriteFile(exe,append([]byte("MZ"),bytes.Repeat([]byte{0},256)...),0600)
    if _,e:=detectSoftpal(exe);e!=softpalBadEngine{t.Fatalf("foreign EXE accepted: %v",e)}
    os.Remove(filepath.Join(root,"dll","PAL.dll"))
    if _,e:=detectSoftpal(exe);e!=softpalBadEngine{t.Fatalf("missing PAL.dll accepted: %v",e)}
}
func TestSoftpalPACRejectsTraversal(t *testing.T){
    pac:=softpalTestPAC()
    copy(pac[0x800+4:],[]byte("../unsafe.dat"))
    if _,e:=softpalPACFiles(pac);e!=softpalBadArchive{t.Fatalf("unsafe index accepted: %v",e)}
}

func TestSoftpalIndexedTableRejectsBrokenIDs(t *testing.T) {
    original:=softpalTestTextTable()
    entries,e:=softpalIndexedTextList(original)
    if e!=nil||entries!=2{t.Fatalf("valid indexed table rejected: %v, %d",e,entries)}
    broken:=append([]byte(nil),original...)
    broken[16]=5
    if _,e:=softpalIndexedTextList(broken);e!=softpalBadSource{
        t.Fatalf("bad text index accepted: %v",e)
    }
    broken=append([]byte(nil),original...)
    binary.LittleEndian.PutUint32(broken[12:16],100001)
    if _,e:=softpalIndexedTextList(broken);e!=softpalBadSource{
        t.Fatalf("excessive index count accepted: %v",e)
    }
}
