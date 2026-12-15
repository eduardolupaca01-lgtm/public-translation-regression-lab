package main

import (
	"os"
	"path/filepath"
	"testing"
)

func writeVNMFixture(t *testing.T, root string) string {
	t.Helper()
	files := map[string]string{
		"Game.exe": "MZ fixture",
		"index.html": `<script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script>`,
		"data/ENGINE.js": `window.Renderer_Canvas = function() {}; window.Renderer = function() {};`,
		"data/SCRIPTS.js": `com.degica.vnm.default Component_MessageTextRenderer Component_MessageBehavior.prototype.showMessage commandShowChoice commandShowChoices`,
		"data/lib/boot.js": "boot",
		"data/lib/live2d.min.js": "live2d",
		"nw.dll": "nw",
		"node.dll": "node",
	}
	for name, content := range files {
		path := filepath.Join(root, filepath.FromSlash(name))
		if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil { t.Fatal(err) }
		if err := os.WriteFile(path, []byte(content), 0600); err != nil { t.Fatal(err) }
	}
	return filepath.Join(root, "Game.exe")
}

func TestVisualNovelMakerDetectsObservedDegicaNWJSLayout(t *testing.T) {
	root := t.TempDir()
	exe := writeVNMFixture(t, root)
	got, err := detectVisualNovelMaker(exe)
	if err != nil { t.Fatal(err) }
	if got.Root != root || got.Renderer != "Degica Visual Novel Maker / NW.js" {
		t.Fatalf("unexpected detection: %#v", got)
	}
}

func TestVisualNovelMakerRejectsGenericNWJSWithoutVNMCommands(t *testing.T) {
	root := t.TempDir()
	exe := writeVNMFixture(t, root)
	if err := os.WriteFile(filepath.Join(root, "data", "SCRIPTS.js"), []byte("generic nw.js game"), 0600); err != nil { t.Fatal(err) }
	if _, err := detectVisualNovelMaker(exe); err == nil {
		t.Fatal("generic NW.js game must not be accepted as Visual Novel Maker")
	}
}

func TestVisualNovelMakerRejectsMissingNativeRuntime(t *testing.T) {
	root := t.TempDir()
	exe := writeVNMFixture(t, root)
	if err := os.Remove(filepath.Join(root, "nw.dll")); err != nil { t.Fatal(err) }
	if _, err := detectVisualNovelMaker(exe); err == nil {
		t.Fatal("missing NW.js native runtime must fail closed")
	}
}

func TestVisualNovelMakerDoesNotModifyGameFiles(t *testing.T) {
	root := t.TempDir()
	exe := writeVNMFixture(t, root)
	before, err := os.ReadFile(filepath.Join(root, "data", "SCRIPTS.js"))
	if err != nil { t.Fatal(err) }
	if _, err := detectVisualNovelMaker(exe); err != nil { t.Fatal(err) }
	after, err := os.ReadFile(filepath.Join(root, "data", "SCRIPTS.js"))
	if err != nil { t.Fatal(err) }
	if string(before) != string(after) { t.Fatal("detector modified source scripts") }
}
