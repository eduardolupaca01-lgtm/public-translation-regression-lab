package main

import (
	"bytes"
	"encoding/binary"
	"os"
	"path/filepath"
	"testing"
)

// QA-only reproduction of the official v0 absolute-offset pack layout.
// The real integration test uses only the actual upstream exporters.
func r12EmbedPack(prefix,pack []byte) []byte {
	p:=append([]byte(nil),pack...)
	u:=binary.LittleEndian
	pos:=88
	for i:=uint32(0);i<u.Uint32(p[84:]);i++{
		n:=int(u.Uint32(p[pos:]));pos+=4+n
		u.PutUint64(p[pos:],u.Uint64(p[pos:])+uint64(len(prefix)))
		pos+=32
	}
	out:=append(append([]byte(nil),prefix...),p...)
	var tail [12]byte
	u.PutUint64(tail[:],uint64(len(p)));copy(tail[8:],"GDPC")
	return append(out,tail[:]...)
}

func r12Pack(t *testing.T,major,minor uint32) []byte {
	return legacyR8Pack(t,major,minor,map[string][]byte{
		"res://engine.cfg":[]byte("[application]\nmain_scene=\"res://main.scn\"\n"),
		"res://main.scn":[]byte("synthetic"),
	})
}

func TestGodotR12EmbeddedV0Bounds(t *testing.T) {
	for _,v:=range [][2]uint32{{1,0},{1,1},{2,0},{2,1}}{
		prefix:=bytes.Repeat([]byte{0x31},4096)
		pack:=r12Pack(t,v[0],v[1])
		combined:=r12EmbedPack(prefix,pack)
		p:=filepath.Join(t.TempDir(),"Game.exe")
		if err:=os.WriteFile(p,combined,0600);err!=nil{t.Fatal(err)}
		if err:=godotPackContract(p,int64(len(prefix)));err!=nil{t.Fatal(v,err)}
		f,err:=os.Open(p);if err!=nil{t.Fatal(err)}
		d,found,err:=godotEmbedded(f);f.Close()
		if err!=nil||!found||d.PackOffset!=int64(len(prefix))||!godotAncientPack(d){t.Fatal(v,d,found,err)}
		badFooter:=append([]byte(nil),combined...)
		binary.LittleEndian.PutUint64(badFooter[len(badFooter)-12:],uint64(len(pack)-1))
		// A standalone v0 directory's offsets must not be accepted inside an EXE.
		wrongOffsets:=append(append([]byte(nil),prefix...),pack...)
		wrongOffsets=append(wrongOffsets,combined[len(combined)-12:]...)
		for _,bad:=range [][]byte{badFooter,combined[:len(combined)-12],wrongOffsets}{
			if err=os.WriteFile(p,bad,0600);err!=nil{t.Fatal(err)}
			if err=godotPackContract(p,int64(len(prefix)));err==nil{t.Fatal("invalid embedded layout admitted",v)}
		}
	}
}

func TestGodotR12OfficialPinnedEmbeddedPE32(t *testing.T) {
	base:=os.Getenv("GODOT_R112_OFFICIAL_PE32_DIR")
	if base==""{t.Skip("original public templates supplied by Windows preflight")}
	for _,tc:=range []struct{folder,version string;major,minor uint32}{
		{"1.1","1.1.0",1,1},{"2.0","2.0.0",2,0},
	}{
		t.Run(tc.folder,func(t *testing.T){
			raw,err:=os.ReadFile(filepath.Join(base,tc.folder,"templates","windows_32_release.exe"));if err!=nil{t.Fatal(err)}
			if hash(raw)!=godotLegacyPE32Pin(tc.version){t.Fatal("official template identity differs")}
			combined:=r12EmbedPack(raw,r12Pack(t,tc.major,tc.minor))
			exe:=filepath.Join(t.TempDir(),"Game.exe")
			if err=os.WriteFile(exe,combined,0600);err!=nil{t.Fatal(err)}
			f,err:=os.Open(exe);if err!=nil{t.Fatal(err)}
			d:=godotDetection{Kind:"embedded-pck",Version:tc.version,PackFormat:0,PackOffset:int64(len(raw))}
			if !godotLegacyPinnedEmbeddedPE32(d,f)||godotLegacyPinnedPE32(d,f){f.Close();t.Fatal("exact prefix or layout check failed")}
			wrong:=d;wrong.Version="1.0.0"
			if godotLegacyPinnedEmbeddedPE32(wrong,f){f.Close();t.Fatal("wrong family admitted")}
			wrong=d;wrong.PackOffset--
			if godotLegacyPinnedEmbeddedPE32(wrong,f){f.Close();t.Fatal("wrong prefix length admitted")}
			f.Close()
			got,err:=detectGodot(exe)
			if err!=nil||!godotLegacyCandidate(got)||got.installable()||got.Kind!="embedded-pck"{t.Fatal(got,err)}
			target,err:=godotTargetFor(got)
			if err!=nil||target.Launcher!="Game.exe"||target.Pack!="Game.exe"||target.PackSHA!=hash(combined)||target.LauncherSHA!=target.PackSHA{t.Fatal(target,err)}
			changed:=append([]byte(nil),combined...)
			changed[len(raw)-1]^=1
			if err=os.WriteFile(exe,changed,0600);err!=nil{t.Fatal(err)}
			f,err=os.Open(exe);if err!=nil{t.Fatal(err)}
			if godotLegacyPinnedEmbeddedPE32(d,f){f.Close();t.Fatal("modified executable prefix admitted")}
			f.Close()
			t.Log("GODOT_R12_PINNED_EMBEDDED_DETECTOR_PASS",tc.version)
		})
	}
}
