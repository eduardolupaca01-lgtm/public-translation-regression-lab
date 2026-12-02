package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func unityTestPackage(t *testing.T) *packageReader {
	t.Helper()
	entries := map[string]string{
		"unity/UnityR1Runtime.exe":          "MZ-unity-runtime",
		"unity/mono/UnityE1.Mono.dll":       "MZ-mono-plugin",
		"unity/il2cpp/UnityE1.IL2CPP.dll":   "MZ-il2cpp-plugin",
	}
	for _, model := range []string{"opus_en_es", "opus_ja_es"} {
		for _, name := range unityRequiredModelFiles {
			entries["models/"+model+"/"+name] = model + ":" + name
		}
	}
	var buffer bytes.Buffer
	writer := zip.NewWriter(&buffer)
	for name, value := range entries {
		part, err := writer.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := part.Write([]byte(value)); err != nil {
			t.Fatal(err)
		}
	}
	if err := writer.Close(); err != nil {
		t.Fatal(err)
	}
	reader, err := zip.NewReader(bytes.NewReader(buffer.Bytes()), int64(buffer.Len()))
	if err != nil {
		t.Fatal(err)
	}
	pkg := &packageReader{
		archive:  reader,
		files:    make(map[string]*zip.File),
		manifest: packageManifest{Schema: packageSchema, Files: make(map[string]string)},
	}
	for _, file := range reader.File {
		pkg.files[file.Name] = file
		pkg.manifest.Files[file.Name] = unityTestSHA(entries[file.Name])
	}
	return pkg
}

func unityTestSHA(value string) string {
	sum := sha256.Sum256([]byte(value))
	return hex.EncodeToString(sum[:])
}

func TestUnityExtractAssetsAtPublishesOnlyVerifiedFiles(t *testing.T) {
	pkg := unityTestPackage(t)
	root := t.TempDir()
	paths, err := unityExtractAssetsAt(pkg, root)
	if err != nil {
		t.Fatal(err)
	}
	for _, filename := range []string{paths.Runtime, paths.MonoPlugin, paths.IL2CPPPlugin} {
		if !ordinary(filename) {
			t.Fatalf("missing extracted asset: %s", filename)
		}
	}
	for _, model := range []string{"opus_en_es", "opus_ja_es"} {
		for _, name := range unityRequiredModelFiles {
			if !ordinary(filepath.Join(paths.Root, "models", model, name)) {
				t.Fatalf("missing model asset %s/%s", model, name)
			}
		}
	}
	if _, err := unityExtractAssetsAt(pkg, root); err != nil {
		t.Fatalf("verified extraction should be idempotent: %v", err)
	}
	if err := os.WriteFile(paths.MonoPlugin, []byte("foreign replacement"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := unityExtractAssetsAt(pkg, root); err == nil {
		t.Fatal("modified package-owned asset must not be silently overwritten")
	}
}

func TestUnityExtractAssetsAtRejectsIncompletePackage(t *testing.T) {
	pkg := unityTestPackage(t)
	delete(pkg.files, "unity/il2cpp/UnityE1.IL2CPP.dll")
	if _, err := unityExtractAssetsAt(pkg, t.TempDir()); err == nil {
		t.Fatal("incomplete native package must be rejected")
	}
}

func TestUnityValidatePilotCopiesRequiresSeparateIdenticalExecutables(t *testing.T) {
	root := t.TempDir()
	originalDir := filepath.Join(root, "original")
	copyDir := filepath.Join(root, "pilot-copy")
	if err := os.MkdirAll(originalDir, 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(copyDir, 0700); err != nil {
		t.Fatal(err)
	}
	original := filepath.Join(originalDir, "Game.exe")
	pilot := filepath.Join(copyDir, "Game.exe")
	content := []byte("same synthetic Unity executable")
	if err := os.WriteFile(original, content, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(pilot, content, 0600); err != nil {
		t.Fatal(err)
	}
	if err := unityValidatePilotCopies(original, pilot); err != nil {
		t.Fatalf("identical independent copies should pass: %v", err)
	}
	if err := os.WriteFile(pilot, []byte("different executable"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := unityValidatePilotCopies(original, pilot); err == nil {
		t.Fatal("different executable hashes must be rejected")
	}
	if err := unityValidatePilotCopies(original, original); err == nil {
		t.Fatal("the original must never be used as its own pilot copy")
	}
}

func TestUnityValidatePilotCopiesRejectsNestedCopy(t *testing.T) {
	root := t.TempDir()
	originalDir := filepath.Join(root, "original")
	pilotDir := filepath.Join(originalDir, "pilot")
	if err := os.MkdirAll(pilotDir, 0700); err != nil {
		t.Fatal(err)
	}
	original := filepath.Join(originalDir, "Game.exe")
	pilot := filepath.Join(pilotDir, "Game.exe")
	if err := os.WriteFile(original, []byte("same"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(pilot, []byte("same"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := unityValidatePilotCopies(original, pilot); err == nil {
		t.Fatal("nested game directories must be rejected")
	}
}

func TestUnitySessionArgsSelectExactPluginAndSharedStore(t *testing.T) {
	root := t.TempDir()
	mono := filepath.Join(root, "unity", "mono", "UnityE1.Mono.dll")
	if err := os.MkdirAll(filepath.Dir(mono), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(mono, []byte("MZ-plugin"), 0600); err != nil {
		t.Fatal(err)
	}
	paths := unityAssetPaths{Root: root, MonoPlugin: mono}
	args, pluginSHA, err := unitySessionArgs(paths, filepath.Join(root, "copy", "Game.exe"), filepath.Join(root, "original", "Game.exe"), "UnityE1.Mono.dll", 1234)
	if err != nil {
		t.Fatal(err)
	}
	if pluginSHA != unityTestSHA("MZ-plugin") {
		t.Fatalf("unexpected plugin hash %s", pluginSHA)
	}
	joined := strings.Join(args, " ")
	for _, expected := range []string{"--session", "--pilot-confirmed", "--pilot-copy-confirmed", "--game-closed-confirmed", "--parent-pid 1234", "--plugin-sha256 "+pluginSHA} {
		if !strings.Contains(joined, expected) {
			t.Fatalf("missing session argument %q in %s", expected, joined)
		}
	}
	if _, _, err := unitySessionArgs(paths, "copy", "original", "unknown.dll", 1234); err == nil {
		t.Fatal("unknown plugin filename must be rejected")
	}
}
