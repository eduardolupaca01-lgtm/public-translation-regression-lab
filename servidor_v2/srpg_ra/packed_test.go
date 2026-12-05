package srpgra

import (
    "encoding/binary"
    "os"
    "path/filepath"
    "testing"
)
func packedFixture(t *testing.T)string{
    selected:=fixture(t);game:=filepath.Dir(selected)
    for _,n:=range []string{"Script","Plugin","Material","Localization"}{if e:=os.RemoveAll(filepath.Join(game,n));e!=nil{t.Fatal(e)}}
    b:=make([]byte,168+1024+64);copy(b,[]byte("SDTS"))
    binary.LittleEndian.PutUint32(b[4:],1);binary.LittleEndian.PutUint32(b[8:],1209)
    binary.LittleEndian.PutUint32(b[12:],1);binary.LittleEndian.PutUint32(b[16:],63);binary.LittleEndian.PutUint32(b[20:],1024)
    if e:=os.WriteFile(filepath.Join(game,"data.dts"),b,0600);e!=nil{t.Fatal(e)}
    return selected
}
func TestPackedSDTS1209Detection(t *testing.T){
    selected:=packedFixture(t);game:=filepath.Dir(selected)
    p,e:=Inspect(selected);if e!=nil||!p.Packed||!p.Eligible||p.Version!=1209{t.Fatalf("profile %+v %v",p,e)}
    h,e:=InspectPacked(filepath.Join(game,"data.dts"));if e!=nil||h.Project!=1192||h.Size!=1256{t.Fatalf("header %+v %v",h,e)}
    b,e:=os.ReadFile(filepath.Join(game,"data.dts"));if e!=nil{t.Fatal(e)}
    binary.LittleEndian.PutUint32(b[24:],1025)
    if e=os.WriteFile(filepath.Join(game,"data.dts"),b,0600);e!=nil{t.Fatal(e)}
    if _,e=InspectPacked(filepath.Join(game,"data.dts"));e==nil||e.Error()!="SRPG_DTS_OFFSETS"{t.Fatalf("offset accepted: %v",e)}
    p,e=Inspect(selected);if e!=nil||p.Eligible{t.Fatal("malformed packed eligible")}
}
func TestPackedUnsupportedVersionFailsClosed(t *testing.T){
    selected:=packedFixture(t);game:=filepath.Dir(selected);path:=filepath.Join(game,"data.dts")
    b,_:=os.ReadFile(path);binary.LittleEndian.PutUint32(b[8:],1323);_ = os.WriteFile(path,b,0600)
    p,e:=Inspect(selected);if e!=nil||p.Eligible{t.Fatal("unsupported version accepted")}
}
