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

func bgiTestPackage(t *testing.T) *packageReader {
	t.Helper()
	worker := append([]byte("MZ"), make([]byte, 1024)...)
	worker = append(worker, []byte("worker")...)
	launcher := append(bgiTestPE(), make([]byte, 512)...)
	hook := append(bgiTestPE(), make([]byte, 512)...)
	assets := map[string][]byte{
		"IATraductora.exe": worker,
		"bgi/BGI IA.exe": launcher,
		"bgi/bgi_live.dll": hook,
	}
	for _, name := range bgiModelAssets[1:] {
		assets[name] = []byte("model asset: " + name)
	}
	var buffer bytes.Buffer
	writer := zip.NewWriter(&buffer)
	manifest := packageManifest{Schema: packageSchema, Files: make(map[string]string)}
	for name, raw := range assets {
		entry, err := writer.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := entry.Write(raw); err != nil {
			t.Fatal(err)
		}
		sum := sha256.Sum256(raw)
		manifest.Files[name] = hex.EncodeToString(sum[:])
	}
	if err := writer.Close(); err != nil {
		t.Fatal(err)
	}
	archive, err := zip.NewReader(bytes.NewReader(buffer.Bytes()), int64(buffer.Len()))
	if err != nil {
		t.Fatal(err)
	}
	files := make(map[string]*zip.File, len(archive.File))
	for _, file := range archive.File {
		files[file.Name] = file
	}
	return &packageReader{files: files, manifest: manifest}
}

func makeBGIGame(t *testing.T) (string, []byte, []byte) {
	t.Helper()
	root := t.TempDir()
	exe := filepath.Join(root, "shuffle.exe")
	exeRaw := bgiTestPE()
	if err := os.WriteFile(exe, exeRaw, 0600); err != nil {
		t.Fatal(err)
	}
	arc := filepath.Join(root, "data01000.arc")
	arcRaw := make([]byte, 0x10+0x20+16)
	copy(arcRaw[:12], "PackFile    ")
	arcRaw[12] = 1
	copy(arcRaw[0x10:0x20], "scenario")
	arcRaw[0x24] = 16
	copy(arcRaw[0x30:], "DSC FORMAT 1.00")
	if err := os.WriteFile(arc, arcRaw, 0600); err != nil {
		t.Fatal(err)
	}
	return exe, exeRaw, arcRaw
}

func TestBGIInstallCreatesDedicatedLauncherWithoutChangingGame(t *testing.T) {
	exe, originalExe, originalArc := makeBGIGame(t)
	root := filepath.Dir(exe)
	if err := bgiInstallPackage(exe, bgiTestPackage(t)); err != nil {
		t.Fatal(err)
	}
	if got, _ := os.ReadFile(exe); !bytes.Equal(got, originalExe) {
		t.Fatal("original game executable was modified")
	}
	if got, _ := os.ReadFile(filepath.Join(root, "data01000.arc")); !bytes.Equal(got, originalArc) {
		t.Fatal("original BGI archive was modified")
	}
	if _, err := os.Stat(filepath.Join(root, bgiLauncherName)); err != nil {
		t.Fatal("BGI IA.exe was not installed")
	}
	if _, err := os.Stat(filepath.Join(root, filepath.FromSlash(bgiEngineRelative), "bgi_live.dll")); err != nil {
		t.Fatal("BGI hook was not installed")
	}
	if _, err := os.Stat(filepath.Join(root, filepath.FromSlash(bgiBridgeRelative))); err != nil {
		t.Fatal("BGI bridge placeholder was not installed")
	}
	if status, err := bgiInspectInstall(root); err != nil || status == "" {
		t.Fatalf("install status failed: %q %v", status, err)
	}

	cacheDir := filepath.Join(root, "IA Traductora", ".local", "BGI", "cache")
	if err := os.MkdirAll(cacheDir, 0700); err != nil {
		t.Fatal(err)
	}
	cache := filepath.Join(cacheDir, "translation-memory-v2.sqlite3")
	if err := os.WriteFile(cache, []byte("persistent-memory"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := bgiRestore(root); err != nil {
		t.Fatal(err)
	}
	if got, _ := os.ReadFile(exe); !bytes.Equal(got, originalExe) {
		t.Fatal("restore changed original game executable")
	}
	if got, _ := os.ReadFile(filepath.Join(root, "data01000.arc")); !bytes.Equal(got, originalArc) {
		t.Fatal("restore changed original archive")
	}
	if _, err := os.Stat(filepath.Join(root, bgiLauncherName)); !os.IsNotExist(err) {
		t.Fatal("BGI launcher remains after restore")
	}
	if _, err := os.Stat(filepath.Join(root, filepath.FromSlash(bgiEngineRelative))); !os.IsNotExist(err) {
		t.Fatal("BGI engine files remain after restore")
	}
	if got, err := os.ReadFile(cache); err != nil || string(got) != "persistent-memory" {
		t.Fatal("BGI translation memory was not preserved")
	}
}

func TestBGIRestoreRefusesModifiedOwnedLauncher(t *testing.T) {
	exe, _, _ := makeBGIGame(t)
	root := filepath.Dir(exe)
	if err := bgiInstallPackage(exe, bgiTestPackage(t)); err != nil {
		t.Fatal(err)
	}
	launcher := filepath.Join(root, bgiLauncherName)
	if err := os.WriteFile(launcher, []byte("foreign replacement"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := bgiRestore(root); err == nil {
		t.Fatal("restore removed a modified launcher")
	}
	if _, err := os.Stat(filepath.Join(root, bgiReceiptName)); err != nil {
		t.Fatal("receipt was removed after refusing restore")
	}
}

func TestBGIInstallRefusesForeignLauncher(t *testing.T) {
	exe, originalExe, _ := makeBGIGame(t)
	root := filepath.Dir(exe)
	foreign := filepath.Join(root, bgiLauncherName)
	if err := os.WriteFile(foreign, []byte("foreign"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := bgiInstallPackage(exe, bgiTestPackage(t)); err == nil {
		t.Fatal("installer overwrote a foreign launcher")
	}
	if got, _ := os.ReadFile(exe); !bytes.Equal(got, originalExe) {
		t.Fatal("installer modified game executable on refusal")
	}
	if got, _ := os.ReadFile(foreign); string(got) != "foreign" {
		t.Fatal("installer modified foreign launcher")
	}
}

func TestBGIStatusNeverPresentsStaleReadyAsActive(t *testing.T) {
	exe, _, _ := makeBGIGame(t)
	root := filepath.Dir(exe)
	if err := bgiInstallPackage(exe, bgiTestPackage(t)); err != nil { t.Fatal(err) }
	stale := []byte(`{"schema":"ia-traductora-startup-v1","code":"IA_BGI_SESSION_READY"}`)
	statusFile := filepath.Join(root, filepath.FromSlash(bgiStatusRelative))
	if err := os.WriteFile(statusFile, stale, 0600); err != nil { t.Fatal(err) }
	got, err := bgiInspectInstall(root)
	if err != nil { t.Fatal(err) }
	if !strings.Contains(got, "sesión anterior finalizada") {
		t.Fatalf("stale ready marker reported as an active session: %q", got)
	}
}
