package main

import (
	"encoding/binary"
	"os"
	"path/filepath"
	"testing"
)

func bgiTestPE() []byte {
	raw := make([]byte, 0x300)
	copy(raw[:2], "MZ")
	binary.LittleEndian.PutUint32(raw[0x3c:0x40], 0x80)
	copy(raw[0x80:0x84], "PE\x00\x00")
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x014c)
	binary.LittleEndian.PutUint16(raw[0x86:0x88], 1)
	binary.LittleEndian.PutUint16(raw[0x94:0x96], 0xe0)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x010b)
	copy(raw[0x100:], "Ethornell - Buriko General Interpreter ver 1.69 ( build : 480 )\x00gdi32.dll\x00TextOutA\x00")
	return raw
}

func bgiTestPackFile(path string) {
	count := uint32(1)
	base := uint32(0x10 + 0x20*count)
	raw := make([]byte, int(base)+16)
	copy(raw[:12], "PackFile    ")
	binary.LittleEndian.PutUint32(raw[12:16], count)
	copy(raw[0x10:0x20], "scenario")
	binary.LittleEndian.PutUint32(raw[0x20:0x24], 0)
	binary.LittleEndian.PutUint32(raw[0x24:0x28], 16)
	copy(raw[base:], "DSC FORMAT 1.00")
	_ = os.WriteFile(path, raw, 0600)
}

func bgiTestArc20(path string) {
	count := uint32(1)
	base := uint32(0x10 + 0x80*count)
	raw := make([]byte, int(base)+16)
	copy(raw[:12], "BURIKO ARC20")
	binary.LittleEndian.PutUint32(raw[12:16], count)
	copy(raw[0x10:0x70], "script/scene.bgi")
	binary.LittleEndian.PutUint32(raw[0x70:0x74], 0)
	binary.LittleEndian.PutUint32(raw[0x74:0x78], 16)
	copy(raw[base:], "DSC FORMAT 1.00")
	_ = os.WriteFile(path, raw, 0600)
}

func TestBGIArchiveDetectionPackFileAndARC20(t *testing.T) {
	root := t.TempDir()
	pack := filepath.Join(root, "data01000.arc")
	bgiTestPackFile(pack)
	got, ok := bgiInspectArchive(pack)
	if !ok || got.Format != "PackFile" || got.Entries != 1 || got.ScriptEntries != 1 {
		t.Fatalf("PackFile not detected: %#v ok=%v", got, ok)
	}
	arc20 := filepath.Join(root, "data02000.arc")
	bgiTestArc20(arc20)
	got, ok = bgiInspectArchive(arc20)
	if !ok || got.Format != "BURIKO ARC20" || got.Entries != 1 || got.ScriptEntries != 1 {
		t.Fatalf("ARC20 not detected: %#v ok=%v", got, ok)
	}
}

func TestBGIRejectsInvalidArchiveOffsets(t *testing.T) {
	root := t.TempDir()
	pack := filepath.Join(root, "broken.arc")
	bgiTestPackFile(pack)
	raw, _ := os.ReadFile(pack)
	binary.LittleEndian.PutUint32(raw[0x20:0x24], 0xfffffff0)
	_ = os.WriteFile(pack, raw, 0600)
	if _, ok := bgiInspectArchive(pack); ok {
		t.Fatal("archive with an out-of-range entry was accepted")
	}
}

func TestBGIDetectsEthornellReferenceProfile(t *testing.T) {
	root := t.TempDir()
	exe := filepath.Join(root, "shuffle.exe")
	if err := os.WriteFile(exe, bgiTestPE(), 0600); err != nil { t.Fatal(err) }
	bgiTestPackFile(filepath.Join(root, "data01000.arc"))
	got, err := detectBGI(exe)
	if err != nil { t.Fatal(err) }
	if got.Version != "1.69" || got.Build != "480" || got.Architecture != "x86" || got.ScriptEntries != 1 {
		t.Fatalf("unexpected BGI profile: %#v", got)
	}
}

func TestBGIRequiresEngineTextHookAndArchiveMarkers(t *testing.T) {
	root := t.TempDir()
	exe := filepath.Join(root, "game.exe")
	raw := bgiTestPE()
	copy(raw, "MZ")
	copy(raw[0x100:], "some other engine")
	if err := os.WriteFile(exe, raw, 0600); err != nil { t.Fatal(err) }
	bgiTestPackFile(filepath.Join(root, "data.arc"))
	if _, err := detectBGI(exe); err != bgiErrEngine {
		t.Fatalf("expected engine rejection, got %v", err)
	}

	raw = bgiTestPE()
	clear(raw[0x100:])
	copy(raw[0x100:], "Ethornell - Buriko General Interpreter")
	if err := os.WriteFile(exe, raw, 0600); err != nil { t.Fatal(err) }
	// No TextOutA import marker.
	if _, err := detectBGI(exe); err != bgiErrTextAPI {
		t.Fatalf("expected text API rejection, got %v", err)
	}
}
