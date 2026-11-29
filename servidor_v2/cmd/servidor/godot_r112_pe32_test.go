package main

import (
	"bytes"
	"debug/pe"
	"os"
	"path/filepath"
	"testing"
)

func TestGodotR112PinCannotAdmitUnknownFiles(t *testing.T) {
	if godotLegacyPE32Pin("1.0.0")!="" || godotLegacyPE32Pin("2.1.6")!="" || godotLegacyPE32Pin("4.3.0")!="" { t.Fatal("unexpected pin") }
	p:=filepath.Join(t.TempDir(),"Game.exe")
	raw:=make([]byte,1000001)
	copy(raw,godotR11PE32Fixture())
	if err:=os.WriteFile(p,raw,0600);err!=nil{t.Fatal(err)}
	f,err:=os.Open(p);if err!=nil{t.Fatal(err)};defer f.Close()
	for _,v:=range []string{"1.1.0","2.0.0","1.0.0","2.1.6","4.3.0"}{
		if godotLegacyPinnedPE32(godotDetection{Kind:"external-pck",Version:v,PackFormat:0},f){t.Fatal("unknown bytes admitted",v)}
	}
}

// The focused Windows job supplies actual, independently downloaded
// official templates. No synthetic PE can satisfy this test.
func TestGodotR112OfficialPE32(t *testing.T) {
	base:=os.Getenv("GODOT_R112_OFFICIAL_PE32_DIR")
	if base==""{t.Skip("official templates supplied by focused Windows preflight")}
	for _,tc:=range []struct{folder,version string;major,minor uint32}{
		{"1.1","1.1.0",1,1},{"2.0","2.0.0",2,0},
	}{
		t.Run(tc.folder,func(t *testing.T){
			raw,err:=os.ReadFile(filepath.Join(base,tc.folder,"templates","windows_32_release.exe"));if err!=nil{t.Fatal(err)}
			if hash(raw)!=godotLegacyPE32Pin(tc.version){t.Fatal("original SHA256 differs")}
			root:=t.TempDir();exe:=filepath.Join(root,"Game.exe");pack:=filepath.Join(root,"data.pck")
			if err=os.WriteFile(exe,raw,0600);err!=nil{t.Fatal(err)}
			pck:=legacyR8Pack(t,tc.major,tc.minor,map[string][]byte{
				"res://engine.cfg":[]byte("[application]\nmain_scene=\"res://main.scn\"\n"),
				"res://main.scn":[]byte("synthetic"),
			})
			if err=os.WriteFile(pack,pck,0600);err!=nil{t.Fatal(err)}
			f,err:=os.Open(exe);if err!=nil{t.Fatal(err)}
			image,parseErr:=pe.NewFile(f)
			if parseErr!=nil{t.Logf("R112_GENERAL_PE_ERROR %s: %v",tc.folder,parseErr)}else{
				t.Logf("R112_GENERAL_PE_HEADER %s: machine=0x%x flags=0x%x optional=%T",tc.folder,image.Machine,image.Characteristics,image.OptionalHeader)
				image.Close()
			}
			t.Logf("R112_BOUNDED_PE_REASON %s: %q",tc.folder,godotLegacyPE32Reason(f))
			d:=godotDetection{Kind:"external-pck",Version:tc.version,PackFormat:0}
			if !godotLegacyPinnedPE32(d,f){f.Close();t.Fatal("exact pinned PE32 refused")}
			other:=d;other.Version="1.0.0"
			if godotLegacyPinnedPE32(other,f){f.Close();t.Fatal("wrong family admitted")}
			other=d;other.Kind="embedded-pck"
			if godotLegacyPinnedPE32(other,f){f.Close();t.Fatal("wrong layout admitted")}
			other=d;other.PackOffset=1
			if godotLegacyPinnedPE32(other,f){f.Close();t.Fatal("wrong offset admitted")}
			f.Close()
			candidate,err:=detectGodot(exe)
			if err!=nil||!godotLegacyCandidate(candidate)||candidate.installable(){t.Fatal(candidate,err)}
			original,err:=os.ReadFile(exe);if err!=nil||!bytes.Equal(original,raw){t.Fatal("read-only detector modified original",err)}
			changed:=append([]byte(nil),raw...);changed[len(changed)-1]^=1
			if err=os.WriteFile(exe,changed,0600);err!=nil{t.Fatal(err)}
			f,err=os.Open(exe);if err!=nil{t.Fatal(err)}
			if godotLegacyPinnedPE32(d,f){f.Close();t.Fatal("modified original accepted by pin")}
			f.Close()
			if err=os.WriteFile(exe,raw,0600);err!=nil{t.Fatal(err)}
			if err=os.WriteFile(pack,legacyR8Pack(t,tc.major,tc.minor,map[string][]byte{"res://override.cfg":[]byte("foreign")}),0600);err!=nil{t.Fatal(err)}
			if got,err:=detectGodot(exe);err==nil&&godotLegacyCandidate(got){t.Fatal("unsafe PCK admitted")}
			t.Log("GODOT_R112_OFFICIAL_PE32_DETECTOR_PASS",tc.version)
		})
	}
}
