package main

import (
	"archive/zip"
	"errors"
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
		"unity/mono/UnityR1.Mono.dll":       "MZ-mono-plugin",
		"unity/il2cpp/UnityR1.IL2CPP.dll":   "MZ-il2cpp-plugin",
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
	delete(pkg.files, "unity/il2cpp/UnityR1.IL2CPP.dll")
	if _, err := unityExtractAssetsAt(pkg, t.TempDir()); err == nil {
		t.Fatal("incomplete native package must be rejected")
	}
}

func TestUnityValidateGameCopyAcceptsOneSelectedUnityCopy(t *testing.T) {
	root := t.TempDir()
	gameExe := filepath.Join(root, "Game.exe")
	if err := os.WriteFile(gameExe, []byte("Unity executable"), 0600); err != nil { t.Fatal(err) }
	if err := os.Mkdir(filepath.Join(root, "Game_Data"), 0700); err != nil { t.Fatal(err) }
	if err := unityValidateGameCopy(gameExe); err != nil {
		t.Fatalf("one selected game copy should validate: %v", err)
	}
	if err := unityValidateGameCopy(filepath.Join(root, "missing.exe")); err == nil {
		t.Fatal("missing executable must be rejected")
	}
	if err := unityValidateGameCopy(gameExe + ".missing"); err == nil {
		t.Fatal("missing executable must be rejected")
	}
}

func TestUnityValidateGameCopyDefersDataDirectoryDiscoveryToProbe(t *testing.T) {
	root := t.TempDir()
	gameExe := filepath.Join(root, "Launcher.exe")
	if err := os.WriteFile(gameExe, []byte("Unity executable"), 0600); err != nil {
		t.Fatal(err)
	}
	// Some Unity games keep <product>_Data or Resources/Data beside a
	// launcher whose basename differs. The probe owns that discovery.
	if err := unityValidateGameCopy(gameExe); err != nil {
		t.Fatalf("valid executable path must reach the Unity probe: %v", err)
	}
}

func TestUnityInspectionProcessErrorPreservesCauseAndRedactsPaths(t *testing.T) {
	err := unityInspectionProcessError(
		errors.New("exit status 1"),
		"fatal: runtime failed at C:\\Games\\Private\\Game.exe",
		"C:\\Build\\UnityR1Runtime.exe",
		"C:\\Games\\Private\\Game.exe",
	)
	message := err.Error()
	if !strings.Contains(message, "exit status 1") || !strings.Contains(message, "fatal: runtime failed") {
		t.Fatalf("inspection cause was lost: %s", message)
	}
	if strings.Contains(message, "C:\\Games\\Private") || strings.Contains(message, "C:\\Build") {
		t.Fatalf("private absolute paths were not redacted: %s", message)
	}
}

func TestUnityInspectionRejectsIncompleteDetection(t *testing.T) {
	result := unityInspection{
		Event: "inspection",
		State: "incomplete-detection",
		PluginFilename: "UnityR1.Mono.dll",
		Compatibility: map[string]any{"summary": "Unity version metadata was not found"},
	}
	err := unityValidateInspectionResult(result)
	if err == nil || !strings.Contains(err.Error(), "UNITY_R1_DETECTION_INCOMPLETE") {
		t.Fatalf("incomplete detection must block installation, got %v", err)
	}
}

func TestUnityInspectionAcceptsCompleteSupportedDetection(t *testing.T) {
	result := unityInspection{
		Event: "inspection",
		State: "pilot-eligible",
		PluginFilename: "UnityR1.Mono.dll",
		Compatibility: map[string]any{
			"detected": map[string]any{"backend": "mono"},
		},
	}
	if err := unityValidateInspectionResult(result); err != nil {
		t.Fatalf("complete pilot detection should pass inspection: %v", err)
	}
}

func TestUnityInspectionRejectsInstallationBlockedProfile(t *testing.T) {
	result := unityInspection{
		Event: "inspection",
		State: "installation-blocked",
		PluginFilename: "UnityR1.Mono.dll",
		Compatibility: map[string]any{"summary": "BepInEx components are missing"},
	}
	err := unityValidateInspectionResult(result)
	if err == nil || !strings.Contains(err.Error(), "UNITY_R1_INSTALLATION_BLOCKED") {
		t.Fatalf("installation-blocked profile must be rejected, got %v", err)
	}
}

func TestUnityInspectionRejectsUnsupportedProfile(t *testing.T) {
	result := unityInspection{
		Event: "inspection",
		State: "detected-not-supported",
		PluginFilename: "UnityR1.Mono.dll",
		Compatibility: map[string]any{"summary": "No native adapter for this platform"},
	}
	err := unityValidateInspectionResult(result)
	if err == nil || !strings.Contains(err.Error(), "UNITY_R1_PROFILE_NOT_SUPPORTED") {
		t.Fatalf("unsupported profile must be rejected, got %v", err)
	}
}

func TestUnityInspectionRejectsUnknownState(t *testing.T) {
	result := unityInspection{Event: "inspection", State: "unexpected", PluginFilename: "UnityR1.Mono.dll"}
	err := unityValidateInspectionResult(result)
	if err == nil || !strings.Contains(err.Error(), "UNITY_R1_INSPECTION_STATE_INVALID") {
		t.Fatalf("unknown inspection state must be rejected, got %v", err)
	}
}

func TestUnityInspectionRejectsBackendPluginMismatch(t *testing.T) {
	result := unityInspection{
		Event: "inspection",
		State: "pilot-eligible",
		PluginFilename: "UnityR1.Mono.dll",
		Compatibility: map[string]any{"detected": map[string]any{"backend": "il2cpp"}},
	}
	err := unityValidateInspectionResult(result)
	if err == nil || !strings.Contains(err.Error(), "UNITY_R1_ADAPTER_BACKEND_MISMATCH") {
		t.Fatalf("backend/plugin mismatch must be rejected, got %v", err)
	}
}

func TestUnityInspectionDiagnosticIncludesIncompleteRequirementDetails(t *testing.T) {
	result := unityInspection{
		Event: "inspection",
		State: "incomplete-detection",
		PluginFilename: "UnityR1.Mono.dll",
		Compatibility: map[string]any{
			"summary": "Missing reliable metadata",
			"profile": map[string]any{"reasons": []any{"The Unity version was not found."}},
			"requirements": []any{
				map[string]any{"id": "unity-version", "label": "Versión de Unity", "status": "incomplete"},
			},
		},
	}
	err := unityValidateInspectionResult(result)
	if err == nil || !strings.Contains(err.Error(), "Versión de Unity") || !strings.Contains(err.Error(), "version was not found") {
		t.Fatalf("diagnostic should expose the missing requirement and reason, got %v", err)
	}
}

func TestUnityDiagnosticErrorPreservesSafeMessage(t *testing.T) {
	err := unityDiagnosticError(map[string]any{
		"code": "UNITY_R1_DATA_DIRECTORY_NOT_FOUND",
		"title": "Falta la carpeta de datos de Unity",
		"message": "El detector no encontró una carpeta de datos reconocible.",
	})
	if err == nil || !strings.Contains(err.Error(), "UNITY_R1_DATA_DIRECTORY_NOT_FOUND") ||
		!strings.Contains(err.Error(), "Falta la carpeta") ||
		!strings.Contains(err.Error(), "carpeta de datos reconocible") {
		t.Fatalf("structured diagnostic details were lost: %v", err)
	}
}

func TestUnitySessionArgsSelectExactPluginAndSharedStore(t *testing.T) {
	root := t.TempDir()
	mono := filepath.Join(root, "unity", "mono", "UnityR1.Mono.dll")
	if err := os.MkdirAll(filepath.Dir(mono), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(mono, []byte("MZ-plugin"), 0600); err != nil {
		t.Fatal(err)
	}
	paths := unityAssetPaths{Root: root, MonoPlugin: mono}
	args, pluginSHA, err := unitySessionArgs(paths, filepath.Join(root, "copy", "Game.exe"), "UnityR1.Mono.dll", 1234)
	if err != nil {
		t.Fatal(err)
	}
	if pluginSHA != unityTestSHA("MZ-plugin") {
		t.Fatalf("unexpected plugin hash %s", pluginSHA)
	}
	joined := strings.Join(args, " ")
	for _, expected := range []string{"--session", "--selected-copy-confirmed", "--game-closed-confirmed", "--parent-pid 1234", "--plugin-sha256 "+pluginSHA} {
		if !strings.Contains(joined, expected) {
			t.Fatalf("missing session argument %q in %s", expected, joined)
		}
	}
	if _, _, err := unitySessionArgs(paths, "copy", "unknown.dll", 1234); err == nil {
		t.Fatal("unknown plugin filename must be rejected")
	}
}
