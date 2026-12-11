package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func writeSiglusLivePEFixture(t *testing.T, filename string) {
	t.Helper()
	raw := make([]byte, 0x200)
	copy(raw[:2], "MZ")
	raw[60] = 0x80
	copy(raw[0x80:0x86], []byte{'P', 'E', 0, 0, 0, 0})
	if err := os.WriteFile(filename, raw, 0600); err != nil {
		t.Fatal(err)
	}
}

func TestSiglusLiveCacheIsExternalAndBoundToGameHashes(t *testing.T) {
	game := t.TempDir()
	engine := filepath.Join(game, "SiglusEngine.exe")
	scene := filepath.Join(game, "Scene.pck")
	writeSiglusLivePEFixture(t, engine)
	if err := os.WriteFile(scene, bytesOf("original-scene", 128), 0600); err != nil {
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
	if strings.HasPrefix(first, game) || !strings.Contains(first, "SiglusBeta") {
		t.Fatalf("live translation memory must be outside the game: %q", first)
	}

	afterEngine, _ := digestFile(engine)
	afterScene, _ := digestFile(scene)
	if beforeEngine != afterEngine || beforeScene != afterScene {
		t.Fatal("cache preparation identity check modified original game files")
	}

	if err := os.WriteFile(scene, bytesOf("changed-scene", 128), 0600); err != nil {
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
