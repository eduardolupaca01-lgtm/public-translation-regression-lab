package main

import (
	"encoding/binary"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func writeSiglusLivePEFixture(t *testing.T, filename string) {
	t.Helper()
	raw := make([]byte, 0x200)
	copy(raw[:2], "MZ")
	binary.LittleEndian.PutUint32(raw[60:64], 0x80)
	copy(raw[0x80:0x84], []byte{'P', 'E', 0, 0})
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x014c)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x010b)
	if err := os.WriteFile(filename, raw, 0600); err != nil {
		t.Fatal(err)
	}
}

func TestSiglusLiveCacheIsExternalAndBoundToGameHashes(t *testing.T) {
	withSiglusLiveCache(t)
	game := t.TempDir()
	engine := filepath.Join(game, "SiglusEngine.exe")
	scene := filepath.Join(game, "Scene.pck")
	writeSiglusLivePEFixture(t, engine)
	if err := os.WriteFile(scene, siglusTestBytes("original-scene", 128), 0600); err != nil {
		t.Fatal(err)
	}

	beforeEngine, err := digestFile(engine)
	if err != nil {
		t.Fatal(err)
	}
	beforeScene, err := digestFile(scene)
	if err != nil {
		t.Fatal(err)
	}
	detection, err := siglusDetectEngine(engine)
	if err != nil {
		t.Fatal(err)
	}
	first, err := siglusCacheRoot(detection)
	if err != nil {
		t.Fatal(err)
	}
	relative, relErr := filepath.Rel(game, first)
	if relErr != nil || relative == ".." || strings.HasPrefix(relative, ".."+string(os.PathSeparator)) ||
		!strings.Contains(first, filepath.Join(brandFolder, "SIGLUS", ".local")) {
		t.Fatalf("live translation memory must be isolated inside the game folder: %q", first)
	}

	afterEngine, _ := digestFile(engine)
	afterScene, _ := digestFile(scene)
	if beforeEngine != afterEngine || beforeScene != afterScene {
		t.Fatal("cache preparation identity check modified original game files")
	}

	if err := os.WriteFile(scene, siglusTestBytes("changed-scene", 128), 0600); err != nil {
		t.Fatal(err)
	}
	changed, err := siglusCacheRoot(detection)
	if err != nil {
		t.Fatal(err)
	}
	if first == changed {
		t.Fatal("changing Scene*.pck must create a different translation-memory namespace")
	}
}

func bytesOf(value string, size int) []byte {
	out := make([]byte, size)
	copy(out, value)
	return out
}

func siglusTestBytes(value string, size int) []byte {
	out := make([]byte, size)
	copy(out, value)
	return out
}
