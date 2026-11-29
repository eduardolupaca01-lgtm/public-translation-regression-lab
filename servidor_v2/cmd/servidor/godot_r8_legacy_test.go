package main
import (
 "bytes"
 "crypto/md5"
 "encoding/binary"
 "os"
 "path/filepath"
 "testing"
)

func legacyR8Pack(t *testing.T,major,minor uint32,entries map[string][]byte)[]byte{
 t.Helper();u:=binary.LittleEndian
 header:=make([]byte,88);copy(header,"GDPC")
 u.PutUint32(header[8:],major);u.PutUint32(header[12:],minor);u.PutUint32(header[84:],uint32(len(entries)))
 base:=88
 for name:=range entries{base+=4+len(name)+32}
 var directory,data bytes.Buffer
 for name,raw:=range entries{
  binary.Write(&directory,u,uint32(len(name)));directory.WriteString(name)
  binary.Write(&directory,u,uint64(base+data.Len()));binary.Write(&directory,u,uint64(len(raw)))
  digest:=md5.Sum(raw);directory.Write(digest[:]);data.Write(raw)
 }
 return append(append(header,directory.Bytes()...),data.Bytes()...)
}
func TestGodotR8LegacyV0ReadOnly(t *testing.T){
 for _,v:=range [][2]uint32{{1,0},{1,1},{2,0},{2,1}}{
  p:=filepath.Join(t.TempDir(),"data.pck")
  raw:=legacyR8Pack(t,v[0],v[1],map[string][]byte{"res://engine.cfg":[]byte("[application]\nmain_scene=\"res://main.scn\"\n"),"res://main.scn":[]byte("synthetic")})
  if e:=os.WriteFile(p,raw,0600);e!=nil{t.Fatal(e)}
  if e:=godotPackContract(p,0);e!=nil{t.Fatal(v,e)}
  d,e:=detectGodot(p);if e!=nil||d.installable()||godotLegacyCandidate(d){t.Fatal(d,e)}
  for _,name:=range []string{"res://override.cfg","res://ia_godot_bridge/bridge.gd","res://../bad","res://engine.cfb"}{
   extra:=legacyR8Pack(t,v[0],v[1],map[string][]byte{name:[]byte("collision")})
   if e=os.WriteFile(p,extra,0600);e!=nil{t.Fatal(e)}
   if e=godotPackInventory(p,0,false);e==nil{t.Fatal("accepted unsafe supplemental pack",name)}
  }
  bad:=legacyR8Pack(t,v[0],v[1],map[string][]byte{"res://engine.cfg":[]byte("[application]\nmain_scene=\"res://main.scn\"\nmain_loop_type=\"Other\"\n")})
  if e=os.WriteFile(p,bad,0600);e!=nil{t.Fatal(e)}
  if e=godotPackContract(p,0);e==nil{t.Fatal("accepted alternate main loop")}
 }
}
func TestGodotR8LegacyProfileAndActivation(t *testing.T){
 d:=godotDetection{Kind:"external-pck",Version:"1.0.0",PackFormat:0,ExportReady:true}
 if d.installable()||!godotLegacyCandidate(d)||!bytes.Equal(godotBridgeFor(d),godotBridgeLegacy12){t.Fatal(d)}
 if godotOverrideFor(godotBridgeLegacy12)!=godotLegacyOverride||godotOverrideFor(godotBridgeClassic3)!=godotOverride{t.Fatal("wrong activation")}
 if !godotKnownBridgeSHA(hash(godotBridgeLegacy12)){t.Fatal("unknown legacy ownership")}
 d.Version="2.2.0"
 if godotLegacyCandidate(d){t.Fatal("unknown future family")}
}

func TestGodotFix33PreviousLegacyBridgeRecovery(t *testing.T){
 old:=hash(godotBridgeLegacy12Fix32)
 current:=hash(godotBridgeLegacy12)
 if old==current||!godotKnownBridgeSHA(old)||!godotLegacyHistoricalBridgeSHA(old)||!godotLegacyBridgeSHA(old){
  t.Fatal("exact previous legacy bridge not recognized")
 }
 if godotOverrideFor(godotBridgeLegacy12Fix32)!=godotLegacyOverride{t.Fatal("historical bridge has wrong override")}
 for _,v:=range []string{"1.0.0","1.1.0","2.0.0","2.1.6"}{
  d:=godotDetection{Kind:"external-pck",Version:v,PackFormat:0,ExportReady:true}
  if !godotCanUpgradeBridge(d,old,godotBridgeLegacy12){t.Fatal("previous legacy bridge upgrade blocked",v)}
  if godotCanUpgradeBridge(d,current,godotBridgeLegacy12)||godotCanUpgradeBridge(d,hash([]byte("foreign")),godotBridgeLegacy12){t.Fatal("invalid bridge upgrade allowed",v)}
 }
 if godotCanUpgradeBridge(godotDetection{Kind:"external-pck",Version:"3.6.3",PackFormat:1,ExportReady:true},old,godotBridgeClassic3){t.Fatal("cross-family upgrade allowed")}
}
