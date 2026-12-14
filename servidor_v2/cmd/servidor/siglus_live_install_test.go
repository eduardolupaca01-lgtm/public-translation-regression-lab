package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func siglusLiveTestPE32() []byte {
	raw := make([]byte, 0x200)
	copy(raw[:2], "MZ")
	binary.LittleEndian.PutUint32(raw[60:64], 0x80)
	copy(raw[0x80:0x84], []byte{'P', 'E', 0, 0})
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x014c)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x010b)
	return raw
}

func siglusLiveTestPackage(t *testing.T) *packageReader {
	t.Helper()
	assets := map[string][]byte{
		siglusPackageWorker:      []byte("siglus worker fixture"),
		siglusPackageCLI:         []byte("siglus ssu fixture"),
		siglusPackageLicense:     []byte("UNICODE LICENSE V3\nUnicode, Inc.\n"),
		siglusPackageNotice:      []byte("SiglusSceneScriptUtility 0.5.10\n3aaf4ae98c9e269cc4bcf04d8b3860c425a06bdf\n"),
		siglusPackageLiveProbe:   siglusLiveTestPE32(),
		siglusPackageLiveHook:    siglusLiveTestPE32(),
		siglusPackageLiveLicense: []byte("Copyright (C) 2009-2017 Tsuda Kageyu.\nRedistribution and use in source and binary forms.\n"),
	}
	for _, language := range []string{"opus_ja_es", "opus_en_es"} {
		for _, name := range []string{
			"model.bin", "config.json", "source.spm", "target.spm", "OPUS_LICENSE.txt",
		} {
			assets["models/"+language+"/"+name] = []byte(language + "/" + name)
		}
	}

	var buffer bytes.Buffer
	writer := zip.NewWriter(&buffer)
	for name, raw := range assets {
		entry, err := writer.Create(name)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = entry.Write(raw); err != nil {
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
	files := make(map[string]*zip.File, len(reader.File))
	for _, item := range reader.File {
		files[item.Name] = item
	}
	manifest := packageManifest{Schema: packageSchema, Files: make(map[string]string, len(assets))}
	for name, raw := range assets {
		manifest.Files[name] = hash(raw)
	}
	return &packageReader{archive: reader, files: files, manifest: manifest}
}

func siglusLiveTestGame(t *testing.T) (string, string, string) {
	t.Helper()
	root := t.TempDir()
	engine := filepath.Join(root, "SiglusEngine_SteamEN.exe")
	scene := filepath.Join(root, "SceneEN.pck")
	if err := os.WriteFile(engine, siglusLiveTestPE32(), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(scene, bytes.Repeat([]byte("original-scene"), 16), 0600); err != nil {
		t.Fatal(err)
	}
	return root, engine, scene
}

func withSiglusLiveCache(t *testing.T) {
	t.Helper()
	old := siglusUserCacheDir
	cache := filepath.Join(t.TempDir(), "user-cache")
	siglusUserCacheDir = func() (string, error) { return cache, nil }
	t.Cleanup(func() { siglusUserCacheDir = old })
}

func TestSiglusLivePatchManifestAcceptsOnlyVerifiedTemporaryScenePatch(t *testing.T) {
	root, _, scene := siglusLiveTestGame(t)
	original := []byte("original SceneEN.pck bytes")
	patched := []byte("translated SceneEN.pck bytes")
	backupRoot := filepath.Join(siglusLivePatchRoot(siglusDetection{Root: root}), "backups")
	if err := os.MkdirAll(backupRoot, 0700); err != nil {
		t.Fatal(err)
	}
	backup := filepath.Join(backupRoot, "SceneEN.pck.original.bak")
	if err := os.WriteFile(backup, original, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(scene, patched, 0600); err != nil {
		t.Fatal(err)
	}
	manifest := siglusLivePatchManifest{
		Schema:   "ia-siglus-live-scene-patches-v1",
		GameRoot: root,
		Entries: []siglusLivePatchManifestEntry{{
			Scene:          filepath.Base(scene),
			Backup:         "backups/SceneEN.pck.original.bak",
			OriginalSHA256: hash(original),
			PatchedSHA256:  hash(patched),
		}},
	}
	raw, err := json.Marshal(manifest)
	if err != nil {
		t.Fatal(err)
	}
	manifestPath := filepath.Join(siglusLivePatchRoot(siglusDetection{Root: root}), "scene-patches.json")
	if err = os.WriteFile(manifestPath, raw, 0600); err != nil {
		t.Fatal(err)
	}
	detection := siglusDetection{Root: root}
	if !siglusLivePatchManifestMatches(detection, filepath.Base(scene), hash(original), hash(patched)) {
		t.Fatal("valid temporary scene patch with verified backup was rejected")
	}
	if err = os.WriteFile(backup, []byte("tampered backup"), 0600); err != nil {
		t.Fatal(err)
	}
	if siglusLivePatchManifestMatches(detection, filepath.Base(scene), hash(original), hash(patched)) {
		t.Fatal("patch manifest accepted a backup whose SHA-256 no longer matches the original")
	}
}

func TestSiglusLiveInstallVerifyAndRestoreKeepsGameOriginal(t *testing.T) {
	withSiglusLiveCache(t)
	root, engine, scene := siglusLiveTestGame(t)
	beforeEngine, err := digestFile(engine)
	if err != nil {
		t.Fatal(err)
	}
	beforeScene, err := digestFile(scene)
	if err != nil {
		t.Fatal(err)
	}
	pkg := siglusLiveTestPackage(t)
	defer pkg.Close()

	if err = siglusInstallLive(engine, pkg); err != nil {
		t.Fatal(err)
	}
	if !siglusLiveInstallExists(engine) {
		t.Fatal("active SIGLUS LIVE receipt was not detected")
	}
	worker, cli, launcher, hook, cacheRoot, err := siglusVerifyLiveInstallation(engine, pkg)
	if err != nil {
		t.Fatal(err)
	}
	for _, filename := range []string{worker, cli, launcher, hook} {
		if !ordinary(filename) {
			t.Fatalf("verified runtime file is missing: %s", filename)
		}
	}
	if strings.HasPrefix(cacheRoot, root) {
		t.Fatalf("translation cache must stay outside the game: %s", cacheRoot)
	}
	detection, err := siglusDetectEngine(engine)
	if err != nil {
		t.Fatal(err)
	}
	receipt, err := siglusLiveReadReceipt(siglusLivePaths(detection).Receipt)
	if err != nil {
		t.Fatal(err)
	}
	if receipt.CacheKey == "" || receipt.CacheKey != filepath.Base(cacheRoot) {
		t.Fatalf("launcher receipt is not bound to this game's cache: %q != %q", receipt.CacheKey, filepath.Base(cacheRoot))
	}
	if filepath.Base(launcher) != siglusLiveLauncherName ||
		filepath.Base(hook) != siglusLiveHookName {
		t.Fatalf("unexpected launcher or hook path: %s %s", launcher, hook)
	}

	// Reinstalling the same package is idempotent and does not replace files.
	launcherBefore, _ := digestFile(launcher)
	if err = siglusInstallLive(engine, pkg); err != nil {
		t.Fatal(err)
	}
	launcherAfter, _ := digestFile(launcher)
	if launcherBefore != launcherAfter {
		t.Fatal("idempotent install changed the launcher bytes")
	}

	if err = siglusRestoreLive(engine); err != nil {
		t.Fatal(err)
	}
	if siglusLiveInstallExists(engine) {
		t.Fatal("restored SIGLUS LIVE installation is still marked active")
	}
	for _, filename := range []string{launcher, hook, filepath.Join(root, brandFolder, "SIGLUS", siglusLiveLicenseName)} {
		if _, statErr := os.Lstat(filename); !os.IsNotExist(statErr) {
			t.Fatalf("owned adapter file remains after restore: %s (%v)", filename, statErr)
		}
	}
	afterEngine, _ := digestFile(engine)
	afterScene, _ := digestFile(scene)
	if beforeEngine != afterEngine || beforeScene != afterScene {
		t.Fatal("SIGLUS LIVE install/restore modified the original engine or Scene*.pck")
	}
	if err = siglusRestoreLive(engine); err != nil {
		t.Fatalf("restoring an already restored adapter should be idempotent: %v", err)
	}
}

func TestSiglusLiveInstallReportsProgressStages(t *testing.T) {
	withSiglusLiveCache(t)
	_, engine, _ := siglusLiveTestGame(t)
	pkg := siglusLiveTestPackage(t)
	defer pkg.Close()
	var stages []string
	if err := siglusInstallLiveWithProgress(engine, pkg, func(stage string) {
		stages = append(stages, stage)
	}); err != nil {
		t.Fatal(err)
	}
	joined := strings.Join(stages, "\n")
	for _, expected := range []string{
		"Verificando SiglusEngine.exe",
		"Preparando runtime OPUS",
		"Copiando launcher, hook y licencia",
		"Verificando archivos instalados",
	} {
		if !strings.Contains(joined, expected) {
			t.Fatalf("missing install progress stage %q in %q", expected, joined)
		}
	}
}

func TestSiglusLiveInstallRejectsForeignLauncher(t *testing.T) {
	withSiglusLiveCache(t)
	root, engine, _ := siglusLiveTestGame(t)
	foreign := filepath.Join(root, siglusLiveLauncherName)
	if err := os.WriteFile(foreign, []byte("not ours"), 0600); err != nil {
		t.Fatal(err)
	}
	pkg := siglusLiveTestPackage(t)
	defer pkg.Close()
	err := siglusInstallLive(engine, pkg)
	if err == nil || err.Error() != "IA_SIGLUS_LIVE_ARCHIVO_AJENO_EXISTE" {
		t.Fatalf("expected foreign launcher rejection, got %v", err)
	}
	raw, _ := os.ReadFile(foreign)
	if string(raw) != "not ours" {
		t.Fatal("foreign launcher was overwritten")
	}
}

func TestSiglusLiveRestoreRefusesModifiedOwnedFile(t *testing.T) {
	withSiglusLiveCache(t)
	root, engine, _ := siglusLiveTestGame(t)
	pkg := siglusLiveTestPackage(t)
	defer pkg.Close()
	if err := siglusInstallLive(engine, pkg); err != nil {
		t.Fatal(err)
	}
	hook := filepath.Join(root, brandFolder, "SIGLUS", siglusLiveHookName)
	if err := os.WriteFile(hook, []byte("modified after install"), 0600); err != nil {
		t.Fatal(err)
	}
	err := siglusRestoreLive(engine)
	if err == nil || err.Error() != "IA_SIGLUS_LIVE_ARCHIVO_AJENO_MODIFICADO" {
		t.Fatalf("expected modified-owned-file rejection, got %v", err)
	}
	raw, _ := os.ReadFile(hook)
	if string(raw) != "modified after install" {
		t.Fatal("restore removed a file whose hash no longer matched the receipt")
	}
}

func TestSiglusLiveRestoreRefusesChangedGameIdentity(t *testing.T) {
	withSiglusLiveCache(t)
	root, engine, scene := siglusLiveTestGame(t)
	pkg := siglusLiveTestPackage(t)
	defer pkg.Close()
	if err := siglusInstallLive(engine, pkg); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(scene, bytes.Repeat([]byte("updated-scene"), 16), 0600); err != nil {
		t.Fatal(err)
	}
	err := siglusRestoreLive(engine)
	if err == nil || err.Error() != "IA_SIGLUS_LIVE_JUEGO_CAMBIO" {
		t.Fatalf("expected game-identity mismatch, got %v", err)
	}
	if !ordinary(filepath.Join(root, siglusLiveLauncherName)) {
		t.Fatal("restore removed the launcher after the selected game identity changed")
	}
}

func TestSiglusLiveInstallRejectsX64GameEngine(t *testing.T) {
	withSiglusLiveCache(t)
	root, engine, _ := siglusLiveTestGame(t)
	raw, _ := os.ReadFile(engine)
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x8664)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x020b)
	if err := os.WriteFile(engine, raw, 0600); err != nil {
		t.Fatal(err)
	}
	pkg := siglusLiveTestPackage(t)
	defer pkg.Close()
	err := siglusInstallLive(engine, pkg)
	if err == nil || err.Error() != "IA_SIGLUS_ENGINE_ARQUITECTURA_NO_COMPATIBLE" {
		t.Fatalf("expected x64 engine rejection, got %v", err)
	}
	if _, statErr := os.Lstat(filepath.Join(root, siglusLiveLauncherName)); !os.IsNotExist(statErr) {
		t.Fatal("launcher was installed for an unsupported engine architecture")
	}
}


func TestSiglusPackageX86PEGate(t *testing.T) {
	valid := siglusLiveTestPE32()
	if !siglusPackageX86PE(valid) {
		t.Fatal("valid x86 PE32 image was rejected")
	}
	x64 := append([]byte(nil), valid...)
	binary.LittleEndian.PutUint16(x64[0x84:0x86], 0x8664)
	binary.LittleEndian.PutUint16(x64[0x98:0x9a], 0x020b)
	if siglusPackageX86PE(x64) {
		t.Fatal("x64 PE32+ image was accepted as an x86 live adapter")
	}
	badSignature := append([]byte(nil), valid...)
	copy(badSignature[0x80:0x84], []byte{'N', 'O', 'P', 'E'})
	if siglusPackageX86PE(badSignature) {
		t.Fatal("invalid PE signature was accepted")
	}
}


func siglusLiveServerPackageFile(t *testing.T, assets map[string][]byte) string {
	t.Helper()
	assets["padding.bin"] = bytes.Repeat([]byte{0x31, 0x72, 0xa5, 0x09}, 1024)
	var archive bytes.Buffer
	writer := zip.NewWriter(&archive)
	write := func(name string, data []byte, method uint16) {
		header := &zip.FileHeader{Name: name, Method: method}
		header.SetMode(0600)
		entry, err := writer.CreateHeader(header)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = entry.Write(data); err != nil {
			t.Fatal(err)
		}
	}
	manifest := packageManifest{Schema: packageSchema, Files: make(map[string]string, len(assets))}
	for name, data := range assets {
		manifest.Files[name] = hash(data)
		write(name, data, zip.Deflate)
	}
	manifestBytes, err := json.Marshal(manifest)
	if err != nil {
		t.Fatal(err)
	}
	write("manifest.json", manifestBytes, zip.Deflate)
	if err = writer.Close(); err != nil {
		t.Fatal(err)
	}

	zipBytes := archive.Bytes()
	digest := sha256.Sum256(zipBytes)
	footer := make([]byte, 56)
	binary.LittleEndian.PutUint64(footer[:8], uint64(len(zipBytes)))
	copy(footer[8:40], digest[:])
	copy(footer[40:], []byte(packageMagic))
	filename := filepath.Join(t.TempDir(), "Servidor.exe")
	if err = os.WriteFile(filename, append(append([]byte{}, zipBytes...), footer...), 0600); err != nil {
		t.Fatal(err)
	}
	return filename
}

func siglusLiveServerPackageAssets() map[string][]byte {
	assets := map[string][]byte{
		"IATraductora.exe": []byte("base worker fixture"),
		"IATraductora.js": []byte("base plugin fixture"),
		siglusPackageWorker: []byte("siglus worker fixture"),
		siglusPackageCLI: []byte("siglus cli fixture"),
		siglusPackageLicense: []byte("UNICODE LICENSE V3\nUnicode, Inc.\n"),
		siglusPackageNotice: []byte("SiglusSceneScriptUtility 0.5.10\n3aaf4ae98c9e269cc4bcf04d8b3860c425a06bdf\n"),
		siglusPackageLiveProbe: siglusLiveTestPE32(),
		siglusPackageLiveHook: siglusLiveTestPE32(),
		siglusPackageLiveLicense: []byte("Copyright (C) 2009-2017 Tsuda Kageyu.\nRedistribution and use in source and binary forms.\n"),
	}
	for _, language := range []string{"opus_ja_es", "opus_en_es"} {
		for _, name := range []string{"model.bin", "config.json", "source.spm", "target.spm", "OPUS_LICENSE.txt"} {
			assets["models/"+language+"/"+name] = []byte(language + "/" + name)
		}
	}
	return assets
}

func TestReadPackageAcceptsVerifiedSiglusLiveX86Assets(t *testing.T) {
	filename := siglusLiveServerPackageFile(t, siglusLiveServerPackageAssets())
	pkg, err := readPackage(filename)
	if err != nil {
		t.Fatal(err)
	}
	defer pkg.Close()
	if pkg.files[siglusPackageLiveProbe] == nil ||
		pkg.files[siglusPackageLiveHook] == nil ||
		pkg.files[siglusPackageLiveLicense] == nil {
		t.Fatal("validated package did not retain all SIGLUS LIVE assets")
	}
}

func TestReadPackageRejectsIncompleteSiglusLiveAssets(t *testing.T) {
	assets := siglusLiveServerPackageAssets()
	delete(assets, siglusPackageLiveHook)
	filename := siglusLiveServerPackageFile(t, assets)
	if _, err := readPackage(filename); err == nil ||
		err.Error() != "IA_SIGLUS_LIVE_PAQUETE_INCOMPLETO" {
		t.Fatalf("expected incomplete live adapter rejection, got %v", err)
	}
}

func TestReadPackageRejectsX64SiglusLiveHook(t *testing.T) {
	assets := siglusLiveServerPackageAssets()
	x64 := append([]byte(nil), assets[siglusPackageLiveHook]...)
	binary.LittleEndian.PutUint16(x64[0x84:0x86], 0x8664)
	binary.LittleEndian.PutUint16(x64[0x98:0x9a], 0x020b)
	assets[siglusPackageLiveHook] = x64
	filename := siglusLiveServerPackageFile(t, assets)
	if _, err := readPackage(filename); err == nil ||
		err.Error() != "IA_SIGLUS_LIVE_HOOK_X86_INVALIDO" {
		t.Fatalf("expected x64 hook rejection, got %v", err)
	}
}


func TestSiglusLiveStartupHandshakeReturnsWhenHookIsInstalled(t *testing.T) {
	var state siglusLiveStartupState
	if err := state.Observe("SIGLUS_LIVE_HOOK_INSTALLED"); err != nil {
		t.Fatal(err)
	}
	if !state.Ready() {
		t.Fatal("the game must be allowed to continue as soon as the native hook is installed")
	}
	if err := state.Observe("SIGLUS_LIVE_WORKER_STARTED"); err != nil {
		t.Fatal(err)
	}
	if err := state.Observe("SIGLUS_LIVE_WORKER_WARMING"); err != nil {
		t.Fatal(err)
	}
	if !state.Ready() {
		t.Fatal("OPUS warming must not block the original game")
	}
	if err := state.Observe("SIGLUS_LIVE_WORKER_READY; cache snapshot checked"); err != nil {
		t.Fatal(err)
	}
	if !state.Ready() {
		t.Fatal("the hook remains ready after the worker connects")
	}
}

func TestSiglusLiveWorkerFailureDoesNotBlockOriginalGame(t *testing.T) {
	var state siglusLiveStartupState
	if err := state.Observe("SIGLUS_LIVE_WORKER_START_FAILED"); err != nil {
		t.Fatalf("worker failure is informational, not fatal to the game: %v", err)
	}
	if state.Ready() {
		t.Fatal("worker failure alone cannot claim that the hook is installed")
	}
	if err := state.Observe("SIGLUS_LIVE_HOOK_INSTALLED"); err != nil {
		t.Fatal(err)
	}
	if !state.Ready() {
		t.Fatal("the original game must launch even if the optional worker failed")
	}
}

func TestSiglusLiveStartupHandshakeRejectsHookAndInjectionFailures(t *testing.T) {
	cases := []struct {
		line string
		want string
	}{
		{"SIGLUS_LIVE_INJECTION_FAILED", "IA_SIGLUS_LIVE_HOOK_NOT_CONFIRMED"},
		{"SIGLUS_LIVE_HOOK_NOT_INSTALLED", "IA_SIGLUS_LIVE_HOOK_NOT_CONFIRMED"},
		{"SIGLUS_LIVE_ORIGINAL_THREAD_RESUME_FAILED", "IA_SIGLUS_LIVE_HOOK_NOT_CONFIRMED"},
	}
	for _, test := range cases {
		var state siglusLiveStartupState
		err := state.Observe(test.line)
		if err == nil || err.Error() != test.want {
			t.Fatalf("%q: expected %s, got %v", test.line, test.want, err)
		}
		if state.Ready() {
			t.Fatalf("%q must not report an active native hook", test.line)
		}
	}
}
