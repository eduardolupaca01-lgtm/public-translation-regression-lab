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


func writeElectronVNMFixture(t *testing.T, root string) string {
	t.Helper()
	app := filepath.Join(root, "resources", "app")
	files := map[string]string{
		"Game.exe": "",
		"icudtl.dat": "icu runtime",
		"v8_context_snapshot.bin": "v8 runtime",
		"resources/app/package.json": `{"name":"vnm-electron-fixture","main":"main.js"}`,
		"resources/app/main.js": `const {app, BrowserWindow} = require('electron'); const win = new BrowserWindow({webPreferences:{nodeIntegration:true,contextIsolation:false}}); win.loadFile('index.html');`,
		"resources/app/index.html": `<html><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script><body>game</body></html>`,
		"resources/app/data/ENGINE.js": `window.Renderer_Canvas = function() {}; window.Renderer = function() {};`,
		"resources/app/data/SCRIPTS.js": `com.degica.vnm.default Component_MessageTextRenderer Component_MessageBehavior.prototype.showMessage commandShowChoice commandShowChoices`,
		"resources/app/data/lib/boot.js": "boot",
		"resources/app/data/lib/live2d_21.min.js": "live2d v21",
	}
	for name, content := range files {
		path := filepath.Join(root, filepath.FromSlash(name))
		if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil { t.Fatal(err) }
		data := []byte(content)
		if name == "Game.exe" { data = append([]byte("MZ"), make([]byte, 1024)...)}
		if err := os.WriteFile(path, data, 0600); err != nil { t.Fatal(err) }
	}
	_ = app
	return filepath.Join(root, "Game.exe")
}

func TestVisualNovelMakerDetectsUnpackedElectronDistribution(t *testing.T) {
	root := t.TempDir()
	exe := writeElectronVNMFixture(t, root)
	got, err := detectVisualNovelMaker(exe)
	if err != nil { t.Fatal(err) }
	want := filepath.Join(root, "resources", "app")
	if got.Root != root || got.ContentRoot != want || got.Renderer != "Degica Visual Novel Maker / Electron" {
		t.Fatalf("unexpected Electron detection: %#v", got)
	}
	if got.Engine != filepath.Join(want, "data", "ENGINE.js") || got.Scripts != filepath.Join(want, "data", "SCRIPTS.js") {
		t.Fatalf("engine paths must resolve under resources/app: %#v", got)
	}
}

func TestVisualNovelMakerElectronRequiresNodeIntegration(t *testing.T) {
	root := t.TempDir()
	exe := writeElectronVNMFixture(t, root)
	mainPath := filepath.Join(root, "resources", "app", "main.js")
	if err := os.WriteFile(mainPath, []byte(`const {app,BrowserWindow}=require('electron');new BrowserWindow({webPreferences:{nodeIntegration:false,contextIsolation:true}}).loadFile('index.html');`), 0600); err != nil { t.Fatal(err) }
	if _, err := detectVisualNovelMaker(exe); err == nil {
		t.Fatal("Electron renderer without Node integration must be rejected read-only")
	}
}

func TestVisualNovelMakerElectronDetectionDoesNotRequireLive2DVariantName(t *testing.T) {
	root := t.TempDir()
	exe := writeElectronVNMFixture(t, root)
	if err := os.Remove(filepath.Join(root, "resources", "app", "data", "lib", "live2d_21.min.js")); err != nil { t.Fatal(err) }
	if _, err := detectVisualNovelMaker(exe); err != nil { t.Fatal(err) }
}
