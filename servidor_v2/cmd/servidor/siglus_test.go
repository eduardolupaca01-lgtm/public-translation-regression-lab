package main

import (
	"archive/zip"
	"bytes"
	"encoding/binary"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestSiglusCSVUnescapeAndEscape(t *testing.T) {
	got, ok := siglusCSVUnescape(`A\nB\rC\tD\\E`)
	expected := "A" + string(rune(10)) + "B" + string(rune(13)) + "C" + string(rune(9)) + `D\E`
	if !ok || got != expected {
		t.Fatalf("unexpected unescape: %q, %v", got, ok)
	}
	input := `A\B` + string(rune(13)) + string(rune(10)) + string(rune(9))
	if escaped := siglusCSVEscape(input); escaped != `A\\B\r\n\t` {
		t.Fatalf("unexpected escape: %q", escaped)
	}
}

func TestSiglusCSVUnescapeBMPJapanese(t *testing.T) {
	got, ok := siglusCSVUnescape("\\u3053\\u3093\\u306b\\u3061\\u306f")
	if !ok || got != "こんにちは" {
		t.Fatalf("BMP Japanese escapes were not decoded: %q, %v", got, ok)
	}
	if !siglusContainsTranslatableText(got) {
		t.Fatal("decoded Japanese text was not recognized as translatable")
	}
}
func TestSiglusCSVUnescapeSurrogatePair(t *testing.T) {
	got, ok := siglusCSVUnescape(`\uD83D\uDE00`)
	if !ok || got != "😀" {
		t.Fatalf("surrogate pair not decoded: %q, %v", got, ok)
	}
	if _, ok = siglusCSVUnescape(`\uD83D`); ok {
		t.Fatal("unpaired surrogate must be rejected")
	}
}

func TestSiglusCSVReadWriteRoundTrip(t *testing.T) {
	filename := filepath.Join(t.TempDir(), "SceneEN.dat.csv")
	records := [][]string{
		{"index", "kind", "original", "replacement"},
		{"0", "1", `こんにちは\n世界`, "Hola mundo"},
	}
	if err := siglusWriteCSV(filename, records); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(filename)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) {
		t.Fatal("UTF-8 BOM was not written")
	}
	read, err := siglusReadCSV(filename)
	if err != nil {
		t.Fatal(err)
	}
	if len(read) != 2 || read[1][2] != records[1][2] || read[1][3] != "Hola mundo" {
		t.Fatalf("CSV round trip mismatch: %#v", read)
	}
}

func TestSiglusContainsJapaneseAndEnglish(t *testing.T) {
	if !siglusContainsTranslatableText("こんにちは") {
		t.Fatal("Japanese text was not recognized")
	}
	if !siglusContainsTranslatableText("Thank you for your help.") {
		t.Fatal("English text was not recognized")
	}
	if siglusContainsTranslatableText("12345……") {
		t.Fatal("non-linguistic symbols were incorrectly recognized")
	}
}

func TestSiglusRuntimeFilesRequiresPinnedAssets(t *testing.T) {
	pkg := &packageReader{
		files:    map[string]*zip.File{},
		manifest: packageManifest{Files: map[string]string{}},
	}
	names := []string{
		siglusPackageWorker, siglusPackageCLI,
		siglusPackageLiveProbe, siglusPackageLiveHook, siglusPackageLiveLicense,
		"models/opus_ja_es/model.bin", "models/opus_ja_es/config.json",
		"models/opus_ja_es/source.spm", "models/opus_ja_es/target.spm",
		"models/opus_ja_es/OPUS_LICENSE.txt",
		"models/opus_en_es/model.bin", "models/opus_en_es/config.json",
		"models/opus_en_es/source.spm", "models/opus_en_es/target.spm",
		"models/opus_en_es/OPUS_LICENSE.txt",
	}
	packageNames := append(append([]string{}, names...), siglusPackageLicense, siglusPackageNotice)
	for _, name := range packageNames {
		pkg.files[name] = &zip.File{}
		pkg.manifest.Files[name] = strings.Repeat("a", 64)
	}
	files, hashes, fingerprint, err := siglusRuntimeFiles(pkg)
	if err != nil {
		t.Fatal(err)
	}
	if len(files) != len(names) || len(hashes) != len(names) || len(fingerprint) != 64 {
		t.Fatalf("runtime inventory mismatch: %d %d %q", len(files), len(hashes), fingerprint)
	}
	delete(pkg.files, siglusPackageCLI)
	if _, _, _, err = siglusRuntimeFiles(pkg); err == nil {
		t.Fatal("missing Siglus CLI should fail closed")
	}
}

func TestSiglusDetectEngineAcceptsSceneENAndMultiplePacks(t *testing.T) {
	root := t.TempDir()
	exe := filepath.Join(root, "SiglusEngine_SteamEN.exe")
	raw := make([]byte, 0x200)
	copy(raw[:2], "MZ")
	binary.LittleEndian.PutUint32(raw[60:64], 0x80)
	copy(raw[0x80:0x86], []byte{'P', 'E', 0, 0, 0, 0})
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x014c)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x010b)
	if err := os.WriteFile(exe, raw, 0600); err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{"SceneEN.pck", "Scene.pck"} {
		if err := os.WriteFile(filepath.Join(root, name), make([]byte, 64), 0600); err != nil {
			t.Fatal(err)
		}
	}
	detected, err := siglusDetectEngine(exe)
	if err != nil {
		t.Fatal(err)
	}
	if len(detected.ScenePCKs) != 2 {
		t.Fatalf("expected both Scene*.pck files, got %#v", detected.ScenePCKs)
	}
	if filepath.Base(detected.ScenePCKs[0]) != "Scene.pck" ||
		filepath.Base(detected.ScenePCKs[1]) != "SceneEN.pck" {
		t.Fatalf("scene packages were not sorted: %#v", detected.ScenePCKs)
	}
}

func TestSiglusDetectEngineRejectsNonPE(t *testing.T) {
	root := t.TempDir()
	exe := filepath.Join(root, "SiglusEngine_SteamEN.exe")
	if err := os.WriteFile(exe, append([]byte("MZ"), make([]byte, 62)...), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "SceneEN.pck"), make([]byte, 64), 0600); err != nil {
		t.Fatal(err)
	}
	_, err := siglusDetectEngine(exe)
	if err == nil || err.Error() != "IA_SIGLUS_ENGINE_EXE_NO_PE" {
		t.Fatalf("expected PE rejection, got %v", err)
	}
}

func TestSiglusFindExtractDirRequiresSingleOutput(t *testing.T) {
	root := t.TempDir()
	first := filepath.Join(root, "output_20261210_100000_000000000")
	if err := os.Mkdir(first, 0700); err != nil {
		t.Fatal(err)
	}
	got, err := siglusFindExtractDir(root)
	if err != nil || got != first {
		t.Fatalf("single extraction not found: %q %v", got, err)
	}
	if err := os.Mkdir(filepath.Join(root, "output_20261210_100001_000000000"), 0700); err != nil {
		t.Fatal(err)
	}
	if _, err = siglusFindExtractDir(root); err == nil {
		t.Fatal("ambiguous extraction directories must fail")
	}
}

func TestSiglusFindOutputPCKKeepsSceneENName(t *testing.T) {
	root := t.TempDir()
	name := "SceneEN.pck"
	path := filepath.Join(root, name)
	if err := os.WriteFile(path, make([]byte, 64), 0600); err != nil {
		t.Fatal(err)
	}
	got, err := siglusFindOutputPCK(root, name)
	if err != nil || got != path {
		t.Fatalf("SceneEN output was not found: %q %v", got, err)
	}
}

func TestSiglusCountDatFiles(t *testing.T) {
	root := t.TempDir()
	for _, name := range []string{"a.dat", "b.dat", "c.dat.csv"} {
		if err := os.WriteFile(filepath.Join(root, name), []byte("fixture"), 0600); err != nil {
			t.Fatal(err)
		}
	}
	count, err := siglusCountDatFiles(root)
	if err != nil || count != 2 {
		t.Fatalf("unexpected DAT count: %d %v", count, err)
	}
}

func TestSiglusPublishSceneKeepsOriginalBackup(t *testing.T) {
	root := t.TempDir()
	scene := filepath.Join(root, "SceneEN.pck")
	rebuilt := filepath.Join(root, "rebuilt.pck")
	if err := os.WriteFile(scene, []byte("original"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(rebuilt, []byte("translated"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := siglusPublishScene(rebuilt, scene); err != nil {
		t.Fatal(err)
	}
	current, _ := os.ReadFile(scene)
	backup, _ := os.ReadFile(scene + ".siglus-original")
	if string(current) != "translated" || string(backup) != "original" {
		t.Fatalf("publication did not preserve backup: %q %q", current, backup)
	}
}

func TestSiglusUniqueDestination(t *testing.T) {
	parent := t.TempDir()
	root := filepath.Join(parent, "VisualNovel")
	first, err := siglusUniqueDestination(root)
	if err != nil || first != filepath.Join(parent, "VisualNovel-Siglus-ES-Beta") {
		t.Fatalf("unexpected first destination: %q %v", first, err)
	}
	if err = os.Mkdir(first, 0700); err != nil {
		t.Fatal(err)
	}
	second, err := siglusUniqueDestination(root)
	if err != nil || second != filepath.Join(parent, "VisualNovel-Siglus-ES-Beta-2") {
		t.Fatalf("unexpected collision destination: %q %v", second, err)
	}
}

func TestSiglusWorkerResponseProtocol(t *testing.T) {
	var response siglusWorkerResponse
	if err := json.Unmarshal([]byte(`{"results":[{"id":4,"translated":"Hola"}]}`), &response); err != nil {
		t.Fatal(err)
	}
	if len(response.Results) != 1 || response.Results[0].ID != 4 || response.Results[0].Translated != "Hola" {
		t.Fatalf("worker JSON protocol mismatch: %#v", response)
	}
}

func TestSiglusDetectEngineIdentifiesModOverlayWithoutBaseScene(t *testing.T) {
	root := t.TempDir()
	exe := filepath.Join(root, "SiglusEngine_SteamEN.exe")
	raw := make([]byte, 0x200)
	copy(raw[:2], "MZ")
	binary.LittleEndian.PutUint32(raw[60:64], 0x80)
	copy(raw[0x80:0x86], []byte{'P', 'E', 0, 0, 0, 0})
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x014c)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x010b)
	if err := os.WriteFile(exe, raw, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "GameexeEN.dat"), []byte("overlay fixture"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.Mkdir(filepath.Join(root, "g00"), 0700); err != nil {
		t.Fatal(err)
	}
	if _, err := siglusDetectEngine(exe); err == nil ||
		err.Error() != "IA_SIGLUS_OVERLAY_REQUIRES_BASE_GAME" {
		t.Fatalf("expected mod overlay error, got %v", err)
	}
}

func TestSiglusDetectEngineRejectsMissingScenePackage(t *testing.T) {
	root := t.TempDir()
	exe := filepath.Join(root, "SiglusEngine_SteamEN.exe")
	raw := make([]byte, 0x200)
	copy(raw[:2], "MZ")
	binary.LittleEndian.PutUint32(raw[60:64], 0x80)
	copy(raw[0x80:0x86], []byte{'P', 'E', 0, 0, 0, 0})
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x014c)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x010b)
	if err := os.WriteFile(exe, raw, 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := siglusDetectEngine(exe); err == nil || err.Error() != "IA_SIGLUS_SCENE_PCK_NO_ENCONTRADO" {
		t.Fatalf("expected missing scene package error, got %v", err)
	}
}

func TestSiglusDetectEngineRejectsModOverlayWithoutBaseScene(t *testing.T) {
	root := t.TempDir()
	exe := filepath.Join(root, "SiglusEngine_SteamEN.exe")
	raw := make([]byte, 0x200)
	copy(raw[:2], "MZ")
	binary.LittleEndian.PutUint32(raw[60:64], 0x80)
	copy(raw[0x80:0x86], []byte{'P', 'E', 0, 0, 0, 0})
	binary.LittleEndian.PutUint16(raw[0x84:0x86], 0x014c)
	binary.LittleEndian.PutUint16(raw[0x98:0x9a], 0x010b)
	if err := os.WriteFile(exe, raw, 0600); err != nil { t.Fatal(err) }
	if err := os.WriteFile(filepath.Join(root, "GameexeEN.dat"), make([]byte, 128), 0600); err != nil { t.Fatal(err) }
	if err := os.Mkdir(filepath.Join(root, "g00"), 0700); err != nil { t.Fatal(err) }
	if _, err := siglusDetectEngine(exe); err == nil || err.Error() != "IA_SIGLUS_OVERLAY_REQUIRES_BASE_GAME" {
		t.Fatalf("expected overlay/base-game diagnostic, got %v", err)
	}
}
