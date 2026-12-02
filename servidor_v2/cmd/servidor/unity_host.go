package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
)

type unityAssetPaths struct {
	Root        string
	Runtime     string
	MonoPlugin  string
	IL2CPPPlugin string
}

type unityInspection struct {
	Event          string         `json:"event"`
	State          string         `json:"state"`
	PluginFilename string         `json:"plugin_filename"`
	Compatibility  map[string]any `json:"compatibility"`
	Diagnostic     map[string]any `json:"diagnostic"`
}

type unityWorkerEvent struct {
	Event      string          `json:"event"`
	State      string          `json:"state"`
	Progress   json.RawMessage `json:"progress"`
	Diagnostic map[string]any  `json:"diagnostic"`
	ExitCode   int             `json:"exit_code"`
	PID        int             `json:"pid"`
}

var unityRequiredPackageFiles = []string{
	"unity/UnityR1Runtime.exe",
	"unity/mono/UnityR1.Mono.dll",
	"unity/il2cpp/UnityR1.IL2CPP.dll",
}

var unityRequiredModelFiles = []string{
	"model.bin",
	"config.json",
	"source.spm",
	"target.spm",
}

func unityExtractAssets(pkg *packageReader) (unityAssetPaths, error) {
	cacheRoot, err := os.UserCacheDir()
	if err != nil {
		return unityAssetPaths{}, errors.New("IA_UNITY_R1_CACHE_UNAVAILABLE")
	}
	return unityExtractAssetsAt(pkg, cacheRoot)
}

// unityExtractAssetsAt publishes only package-owned, hash-verified assets.
// Existing files are reused only when their SHA-256 matches the package.
func unityExtractAssetsAt(pkg *packageReader, cacheRoot string) (unityAssetPaths, error) {
	if pkg == nil || pkg.files == nil {
		return unityAssetPaths{}, errors.New("IA_UNITY_R1_PACKAGE_MISSING")
	}
	for _, name := range unityRequiredPackageFiles {
		if pkg.files[name] == nil || len(pkg.manifest.Files[name]) != 64 {
			return unityAssetPaths{}, errors.New("IA_UNITY_R1_PACKAGE_INCOMPLETE")
		}
	}
	for _, model := range []string{"opus_en_es", "opus_ja_es"} {
		for _, filename := range unityRequiredModelFiles {
			name := "models/" + model + "/" + filename
			if pkg.files[name] == nil || len(pkg.manifest.Files[name]) != 64 {
				return unityAssetPaths{}, errors.New("IA_UNITY_R1_MODELS_INCOMPLETE")
			}
		}
	}

	names := make([]string, 0, len(pkg.manifest.Files))
	for name := range pkg.manifest.Files {
		if strings.HasPrefix(name, "unity/") ||
			strings.HasPrefix(name, "models/opus_en_es/") ||
			strings.HasPrefix(name, "models/opus_ja_es/") {
			names = append(names, name)
		}
	}
	sort.Strings(names)

	h := sha256.New()
	for _, name := range names {
		_, _ = io.WriteString(h, name)
		_, _ = io.WriteString(h, pkg.manifest.Files[name])
	}
	key := hex.EncodeToString(h.Sum(nil))[:24]
	root := filepath.Join(cacheRoot, "Servidor", "UnityR1", key)
	if err := unityEnsureDirectory(root); err != nil {
		return unityAssetPaths{}, err
	}
	for _, name := range names {
		if !safeFile(name) {
			return unityAssetPaths{}, errors.New("IA_UNITY_R1_PACKAGE_PATH_INVALID")
		}
		dest := filepath.Join(root, filepath.FromSlash(name))
		if err := unityWriteZipAsset(pkg, name, dest); err != nil {
			return unityAssetPaths{}, err
		}
	}
	paths := unityAssetPaths{
		Root:         root,
		Runtime:      filepath.Join(root, "unity", "UnityR1Runtime.exe"),
		MonoPlugin:   filepath.Join(root, "unity", "mono", "UnityR1.Mono.dll"),
		IL2CPPPlugin: filepath.Join(root, "unity", "il2cpp", "UnityR1.IL2CPP.dll"),
	}
	for _, filename := range []string{paths.Runtime, paths.MonoPlugin, paths.IL2CPPPlugin} {
		if !ordinary(filename) {
			return unityAssetPaths{}, errors.New("IA_UNITY_R1_ASSET_NOT_PUBLISHED")
		}
	}
	return paths, nil
}

func unityEnsureDirectory(path string) error {
	absolute, err := filepath.Abs(path)
	if err != nil {
		return errors.New("IA_UNITY_R1_CACHE_PATH_INVALID")
	}
	volume := filepath.VolumeName(absolute)
	rest := strings.TrimPrefix(absolute, volume)
	current := volume + string(os.PathSeparator)
	for _, component := range strings.Split(rest, string(os.PathSeparator)) {
		if component == "" || component == "." {
			continue
		}
		if component == ".." || strings.Contains(component, ":") {
			return errors.New("IA_UNITY_R1_CACHE_PATH_INVALID")
		}
		current = filepath.Join(current, component)
		info, statErr := os.Lstat(current)
		if errors.Is(statErr, os.ErrNotExist) {
			if mkdirErr := os.Mkdir(current, 0700); mkdirErr != nil && !errors.Is(mkdirErr, os.ErrExist) {
				return errors.New("IA_UNITY_R1_CACHE_CREATE_FAILED")
			}
			info, statErr = os.Lstat(current)
		}
		if statErr != nil || info == nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			return errors.New("IA_UNITY_R1_CACHE_DIRECTORY_UNSAFE")
		}
	}
	return nil
}

func unityWriteZipAsset(pkg *packageReader, name, dest string) error {
	if err := unityEnsureDirectory(filepath.Dir(dest)); err != nil { return err }
	item := pkg.files[name]
	want := pkg.manifest.Files[name]
	if item == nil || len(want) != 64 || !safeFile(name) || item.Mode()&os.ModeSymlink != 0 {
		return errors.New("IA_UNITY_R1_PACKAGE_ASSET_INVALID")
	}
	if info, err := os.Lstat(dest); err == nil {
		if !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 {
			return errors.New("IA_UNITY_R1_EXISTING_ASSET_UNSAFE")
		}
		got, hashErr := unityFileSHA256(dest)
		if hashErr != nil || got != want {
			return errors.New("IA_UNITY_R1_EXISTING_ASSET_HASH_MISMATCH")
		}
		return nil
	} else if !errors.Is(err, os.ErrNotExist) {
		return errors.New("IA_UNITY_R1_EXISTING_ASSET_UNREADABLE")
	}
	if err := unityEnsureDirectory(filepath.Dir(dest)); err != nil {
		return err
	}
	output, err := os.OpenFile(dest, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		if errors.Is(err, os.ErrExist) {
			return unityWriteZipAsset(pkg, name, dest)
		}
		return errors.New("IA_UNITY_R1_ASSET_CREATE_FAILED")
	}
	complete := false
	defer func() {
		if !complete {
			_ = output.Close()
			_ = os.Remove(dest)
		}
	}()
	input, err := item.Open()
	if err != nil {
		return errors.New("IA_UNITY_R1_PACKAGE_ASSET_UNREADABLE")
	}
	defer input.Close()
	digest := sha256.New()
	if _, err = io.CopyBuffer(io.MultiWriter(output, digest), input, make([]byte, 256*1024)); err != nil {
		return errors.New("IA_UNITY_R1_ASSET_COPY_FAILED")
	}
	if err = output.Sync(); err != nil {
		return errors.New("IA_UNITY_R1_ASSET_SYNC_FAILED")
	}
	if err = output.Close(); err != nil {
		return errors.New("IA_UNITY_R1_ASSET_CLOSE_FAILED")
	}
	if hex.EncodeToString(digest.Sum(nil)) != want {
		return errors.New("IA_UNITY_R1_ASSET_HASH_MISMATCH")
	}
	complete = true
	return nil
}

func unityFileSHA256(filename string) (string, error) {
	file, err := os.Open(filename)
	if err != nil {
		return "", err
	}
	defer file.Close()
	hash := sha256.New()
	if _, err := io.CopyBuffer(hash, file, make([]byte, 256*1024)); err != nil {
		return "", err
	}
	return hex.EncodeToString(hash.Sum(nil)), nil
}

func unityPluginPath(paths unityAssetPaths, filename string) (string, error) {
	switch filename {
	case "UnityR1.Mono.dll":
		return paths.MonoPlugin, nil
	case "UnityR1.IL2CPP.dll":
		return paths.IL2CPPPlugin, nil
	default:
		return "", errors.New("UNITY_R1_NATIVE_ADAPTER_NOT_AVAILABLE")
	}
}

func unityOrdinaryDirectory(path string) bool {
	info, err := os.Lstat(path)
	return err == nil && info.IsDir() && info.Mode()&os.ModeSymlink == 0
}

func unityValidateGameCopy(gameExe string) error {
	absolute, err := filepath.Abs(gameExe)
	if err != nil {
		return errors.New("UNITY_R1_GAME_PATH_INVALID")
	}
	real, err := filepath.EvalSymlinks(absolute)
	if err != nil || !ordinary(real) {
		return errors.New("UNITY_R1_GAME_EXECUTABLE_INVALID")
	}
	// Unity data directories are resolved by the read-only probe. Do not
	// assume the data directory must share the executable's exact basename.
	return nil
}

func unityStorePath(root, gameExe string) (string, error) {
	absolute, err := filepath.Abs(gameExe)
	if err != nil {
		return "", errors.New("UNITY_R1_PILOT_PATH_INVALID")
	}
	key := sha256.Sum256([]byte(strings.ToLower(filepath.Clean(absolute))))
	return filepath.Join(root, "store", hex.EncodeToString(key[:])+".sqlite3"), nil
}

func unityInspectExecutable(runtimePath, gameExe string) (unityInspection, error) {
	var result unityInspection
	command := exec.Command(runtimePath, "--inspect", "--game-exe", gameExe)
	unityPrepareProcess(command)
	var stderr bytes.Buffer
	command.Stderr = &stderr
	output, runErr := command.Output()
	for _, line := range strings.Split(string(output), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || !strings.HasPrefix(line, "{") {
			continue
		}
		if json.Unmarshal([]byte(line), &result) == nil {
			break
		}
	}
	if result.Event == "error" {
		diagnosticErr := unityDiagnosticError(result.Diagnostic)
		if runErr != nil {
			processErr := unityInspectionProcessError(runErr, stderr.String(), runtimePath, gameExe)
			return result, fmt.Errorf("%w; %v", diagnosticErr, processErr)
		}
		return result, diagnosticErr
	}
	if runErr != nil {
		return result, unityInspectionProcessError(runErr, stderr.String(), runtimePath, gameExe)
	}
	if err := unityValidateInspectionResult(result); err != nil {
		return result, err
	}
	return result, nil
}

func unityInspectionSummary(result unityInspection) string {
	summary, _ := result.Compatibility["summary"].(string)
	summary = strings.TrimSpace(summary)
	if summary == "" {
		summary = "faltan datos verificables para autorizar este perfil"
	}
	profile, _ := result.Compatibility["profile"].(map[string]any)
	if reasons, ok := profile["reasons"].([]any); ok && len(reasons) > 0 {
		parts := make([]string, 0, 2)
		for _, raw := range reasons {
			if value := strings.TrimSpace(fmt.Sprint(raw)); value != "" && value != "<nil>" {
				parts = append(parts, value)
				if len(parts) == 2 {
					break
				}
			}
		}
		if len(parts) > 0 {
			summary += " Motivos: " + strings.Join(parts, "; ")
		}
	}
	requirements, ok := result.Compatibility["requirements"].([]any)
	if !ok {
		return summary
	}
	pending := make([]string, 0, len(requirements))
	for _, raw := range requirements {
		item, ok := raw.(map[string]any)
		if !ok {
			continue
		}
		status, _ := item["status"].(string)
		switch status {
		case "incomplete", "unknown", "unsupported", "missing", "version-mismatch", "components-missing":
		default:
			continue
		}
		label, _ := item["label"].(string)
		if label == "" {
			label, _ = item["id"].(string)
		}
		if label == "" {
			continue
		}
		detail := label + " (" + status + ")"
		observed := strings.TrimSpace(fmt.Sprint(item["observed"]))
		if observed != "" && observed != "<nil>" {
			detail += ": " + observed
		}
		pending = append(pending, detail)
	}
	if len(pending) > 0 {
		summary += " Requisitos pendientes: " + strings.Join(pending, ", ")
	}
	return summary
}

func unityValidateInspectionResult(result unityInspection) error {
	if result.Event != "inspection" {
		return errors.New("UNITY_R1_INSPECTION_RESPONSE_INVALID")
	}
	switch result.State {
	case "pilot-eligible", "certified":
		// These are the only states that may proceed to an installer.
	case "incomplete-detection":
		return fmt.Errorf("UNITY_R1_DETECTION_INCOMPLETE: %s", unityInspectionSummary(result))
	case "installation-blocked":
		return fmt.Errorf("UNITY_R1_INSTALLATION_BLOCKED: %s", unityInspectionSummary(result))
	case "detected-not-supported":
		return fmt.Errorf("UNITY_R1_PROFILE_NOT_SUPPORTED: %s", unityInspectionSummary(result))
	default:
		return fmt.Errorf("UNITY_R1_INSPECTION_STATE_INVALID: %s", unityInspectionSummary(result))
	}
	if result.PluginFilename != "UnityR1.Mono.dll" && result.PluginFilename != "UnityR1.IL2CPP.dll" {
		return errors.New("UNITY_R1_NATIVE_ADAPTER_NOT_AVAILABLE")
	}
	detected, ok := result.Compatibility["detected"].(map[string]any)
	if !ok {
		return errors.New("UNITY_R1_INSPECTION_BACKEND_MISSING")
	}
	backend, _ := detected["backend"].(string)
	if backend == "mono" && result.PluginFilename != "UnityR1.Mono.dll" {
		return errors.New("UNITY_R1_ADAPTER_BACKEND_MISMATCH")
	}
	if backend == "il2cpp" && result.PluginFilename != "UnityR1.IL2CPP.dll" {
		return errors.New("UNITY_R1_ADAPTER_BACKEND_MISMATCH")
	}
	if backend != "mono" && backend != "il2cpp" {
		return errors.New("UNITY_R1_BACKEND_UNSUPPORTED")
	}
	return nil
}

func unityInspectionProcessError(runErr error, stderr, runtimePath, gameExe string) error {
	detail := strings.TrimSpace(stderr)
	detail = strings.ReplaceAll(detail, runtimePath, "[runtime]")
	detail = strings.ReplaceAll(detail, gameExe, "[game]")
	if len(detail) > 600 { detail = detail[:600] }
	if detail == "" { detail = "sin detalle adicional en stderr" }
	return fmt.Errorf("UNITY_R1_INSPECTION_PROCESS_FAILED: %v; %s", runErr, detail)
}

func unityDiagnosticError(diagnostic map[string]any) error {
	code, _ := diagnostic["code"].(string)
	if code == "" {
		code = "UNITY_R1_OPERATION_FAILED"
	}
	parts := make([]string, 0, 2)
	for _, key := range []string{"title", "message"} {
		if value, ok := diagnostic[key].(string); ok {
			value = strings.TrimSpace(value)
			if value != "" {
				parts = append(parts, value)
			}
		}
	}
	detail := strings.Join(parts, ": ")
	if len(detail) > 600 {
		detail = detail[:600]
	}
	if detail == "" {
		return errors.New(code)
	}
	return fmt.Errorf("%s: %s", code, detail)
}

func unitySessionArgs(paths unityAssetPaths, gameExe, pluginFilename string, parentPID int) ([]string, string, error) {
	pluginPath, err := unityPluginPath(paths, pluginFilename)
	if err != nil {
		return nil, "", err
	}
	pluginSHA, err := unityFileSHA256(pluginPath)
	if err != nil {
		return nil, "", errors.New("UNITY_R1_PLUGIN_HASH_UNAVAILABLE")
	}
	storePath, err := unityStorePath(paths.Root, gameExe)
	if err != nil {
		return nil, "", err
	}
	args := []string{
		"--session",
		"--game-exe", gameExe,
		"--engine-root", paths.Root,
		"--store-path", storePath,
		"--plugin-dll", pluginPath,
		"--plugin-sha256", pluginSHA,
		"--parent-pid", strconv.Itoa(parentPID),
		"--selected-copy-confirmed",
		"--game-closed-confirmed",
	}
	return args, pluginSHA, nil
}

func unityRestoreArgs(runtimePath, gameExe string) []string {
	return []string{"--restore", "--game-exe", gameExe, "--game-closed-confirmed"}
}

func unityAssetsFromExecutable() (unityAssetPaths, error) {
	executable, err := os.Executable()
	if err != nil {
		return unityAssetPaths{}, errors.New("IA_UNITY_R1_SERVER_EXECUTABLE_UNAVAILABLE")
	}
	pkg, err := readPackage(executable)
	if err != nil {
		return unityAssetPaths{}, errors.New("IA_UNITY_R1_SERVER_PACKAGE_UNAVAILABLE")
	}
	defer pkg.Close()
	return unityExtractAssets(pkg)
}

func unityFormatInspection(result unityInspection) string {
	return fmt.Sprintf("Unity detectado · estado: %s · adaptador: %s", result.State, result.PluginFilename)
}

func unityPackageFilePresent(pkg *packageReader, name string) bool {
	return pkg != nil && pkg.files[name] != nil && len(pkg.manifest.Files[name]) == 64
}
