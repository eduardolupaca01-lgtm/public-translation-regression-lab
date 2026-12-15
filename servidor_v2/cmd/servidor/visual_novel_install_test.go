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

func TestVisualNovelInstallAndRestoreRoundTrip(t *testing.T) {
	root := t.TempDir()
	original := []byte(`<!doctype html><html><head><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></head><body>game</body></html>`)
	if err := os.MkdirAll(filepath.Join(root,"data"),0700); err != nil { t.Fatal(err) }
	if err := os.WriteFile(filepath.Join(root,"index.html"),original,0600); err != nil { t.Fatal(err) }
	bridge := []byte(`(function (root) { "use strict"; var schema="ia-visual-novel-live-v1"; })(window);`)
	if err := visualNovelInstallSidecar(root,bridge); err != nil { t.Fatal(err) }
	installed,err := os.ReadFile(filepath.Join(root,"index.html")); if err != nil { t.Fatal(err) }
	if !strings.Contains(string(installed),visualNovelScriptTag) { t.Fatal("loader missing bridge tag") }
	if err := visualNovelRestoreSidecar(root); err != nil { t.Fatal(err) }
	restored,err := os.ReadFile(filepath.Join(root,"index.html")); if err != nil { t.Fatal(err) }
	if string(restored)!=string(original) { t.Fatal("original loader not restored byte-for-byte") }
	if _,err := os.Lstat(filepath.Join(root,visualNovelReceiptName)); !os.IsNotExist(err) { t.Fatal("receipt still exists after restore") }
}

func TestVisualNovelRestoreRefusesModifiedLoader(t *testing.T) {
	root := t.TempDir()
	original := []byte(`<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>x</body></html>`)
	if err := os.MkdirAll(filepath.Join(root,"data"),0700); err != nil { t.Fatal(err) }
	if err := os.WriteFile(filepath.Join(root,"index.html"),original,0600); err != nil { t.Fatal(err) }
	bridge := []byte(`(function (root) { "use strict"; var schema="ia-visual-novel-live-v1"; })(window);`)
	if err := visualNovelInstallSidecar(root,bridge); err != nil { t.Fatal(err) }
	if err := os.WriteFile(filepath.Join(root,"index.html"),[]byte("user edit"),0600); err != nil { t.Fatal(err) }
	if err := visualNovelRestoreSidecar(root); err == nil { t.Fatal("restore overwrote user-modified loader") }
	got,_ := os.ReadFile(filepath.Join(root,"index.html"))
	if string(got)!="user edit" { t.Fatal("modified loader was overwritten") }
}
