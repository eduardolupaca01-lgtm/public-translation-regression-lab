package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestVisualNovelInjectLoaderPreservesOriginalAndAddsOneBridge(t *testing.T) {
	original := []byte(`<!doctype html><html><head><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></head><body><main>game</main></body></html>`)
	got, err := visualNovelInjectLoader(original)
	if err != nil { t.Fatal(err) }
	if strings.Count(string(got), visualNovelScriptTag) != 1 { t.Fatal("bridge script must be inserted exactly once") }
	if !strings.Contains(string(got), visualNovelScriptTag+"\n</body>") { t.Fatal("bridge must load before body closes") }
	if string(original) == string(got) { t.Fatal("expected a new loader image") }
	if strings.Contains(string(original), visualNovelScriptTag) { t.Fatal("original input was mutated") }
}

func TestVisualNovelInjectLoaderRejectsAmbiguousOrForeignLoader(t *testing.T) {
	cases := [][]byte{
		[]byte(""),
		[]byte(`<html><script src="data/ENGINE.js"></script></html>`),
		[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></body></body>`),
		[]byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><script src="visual_novel_live.js"></script></body>`),
		[]byte(`<html><script src="other.js"></script></body>`),
	}
	for i, input := range cases { if _, err := visualNovelInjectLoader(input); err == nil { t.Fatalf("case %d unexpectedly accepted", i) } }
}

func TestVisualNovelResolveUnderRootRejectsTraversalAndSymlinks(t *testing.T) {
	root := t.TempDir()
	if _, err := visualNovelResolveUnderRoot(root, "../outside"); err == nil { t.Fatal("traversal accepted") }
	if _, err := visualNovelResolveUnderRoot(root, filepath.Join("data", "bridge.js")); err != nil { t.Fatal(err) }
	target := filepath.Join(root, "target")
	if err := os.WriteFile(target, []byte("x"), 0600); err != nil { t.Fatal(err) }
	link := filepath.Join(root, "link")
	if err := os.Symlink(target, link); err != nil { t.Skip("symlinks unavailable") }
	if _, err := visualNovelResolveUnderRoot(root, "link"); err == nil { t.Fatal("symlink accepted") }
}

func TestVisualNovelWriteExclusiveNeverOverwrites(t *testing.T) {
	path := filepath.Join(t.TempDir(), "owned.js")
	if err := visualNovelWriteExclusive(path, []byte("first"), 0600); err != nil { t.Fatal(err) }
	if err := visualNovelWriteExclusive(path, []byte("second"), 0600); err == nil { t.Fatal("overwrite unexpectedly allowed") }
	got, err := os.ReadFile(path); if err != nil { t.Fatal(err) }
	if string(got) != "first" { t.Fatalf("existing file changed: %q", got) }
}

func TestVisualNovelSHA256Stable(t *testing.T) {
	if got := visualNovelSHA256([]byte("abc")); got != "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad" {
		t.Fatalf("unexpected digest: %s", got)
	}
}
