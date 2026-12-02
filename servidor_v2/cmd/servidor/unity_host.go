package main

import (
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
	"unity/mono/UnityE1.Mono.dll",
	"unity/il2cpp/UnityE1.IL2CPP.dll",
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
		MonoPlugin:   filepath.Join(root, "unity", "mono", "UnityE1.Mono.dll"),
		IL2CPPPlugin: filepath.Join(root, "unity", "il2cpp", "UnityE1.IL2CPP.dll"),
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
	case "UnityE1.Mono.dll":
		return paths.MonoPlugin, nil
	case "UnityE1.IL2CPP.dll":
		return paths.IL2CPPPlugin, nil
	default:
		return "", errors.New("UNITY_E1_NATIVE_ADAPTER_NOT_AVAILABLE")
	}
}

func unityValidatePilotCopies(original, copyExe string) error {
	originalAbs, err := filepath.Abs(original)
	if err != nil {
		return errors.New("UNITY_E1_ORIGINAL_PATH_INVALID")
	}
	copyAbs, err := filepath.Abs(copyExe)
	if err != nil {
		return errors.New("UNITY_E1_PILOT_PATH_INVALID")
	}
	originalReal, err := filepath.EvalSymlinks(originalAbs)
	if err != nil || !ordinary(originalReal) {
		return errors.New("UNITY_E1_ORIGINAL_EXECUTABLE_INVALID")
	}
	copyReal, err := filepath.EvalSymlinks(copyAbs)
	if err != nil || !ordinary(copyReal) {
		return errors.New("UNITY_E1_PILOT_EXECUTABLE_INVALID")
	}
	originalDir := filepath.Dir(originalReal)
	copyDir := filepath.Dir(copyReal)
	if sameOrNestedPath(originalDir, copyDir) || sameOrNestedPath(copyDir, originalDir) {
		return errors.New("UNITY_E1_PILOT_COPY_MUST_BE_SEPARATE")
	}
	originalSHA, err := unityFileSHA256(originalReal)
	if err != nil {
		return errors.New("UNITY_E1_ORIGINAL_HASH_UNAVAILABLE")
	}
	copySHA, err := unityFileSHA256(copyReal)
	if err != nil {
		return errors.New("UNITY_E1_PILOT_HASH_UNAVAILABLE")
	}
	if originalSHA != copySHA {
		return errors.New("UNITY_E1_PILOT_COPY_EXECUTABLE_MISMATCH")
	}
	return nil
}

func sameOrNestedPath(parent, child string) bool {
	rel, err := filepath.Rel(parent, child)
	if err != nil {
		return false
	}
	if rel == "." {
		return true
	}
	return rel != ".." && !strings.HasPrefix(rel, ".."+string(os.PathSeparator))
}

func unityStorePath(root, gameExe string) (string, error) {
	absolute, err := filepath.Abs(gameExe)
	if err != nil {
		return "", errors.New("UNITY_E1_PILOT_PATH_INVALID")
	}
	key := sha256.Sum256([]byte(strings.ToLower(filepath.Clean(absolute))))
	return filepath.Join(root, "store", hex.EncodeToString(key[:])+".sqlite3"), nil
}

func unityInspectExecutable(runtimePath, gameExe string) (unityInspection, error) {
	var result unityInspection
	command := exec.Command(runtimePath, "--inspect", "--game-exe", gameExe)
	unityPrepareProcess(command)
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
		return result, unityDiagnosticError(result.Diagnostic)
	}
	if runErr != nil {
		return result, errors.New("UNITY_E1_INSPECTION_PROCESS_FAILED")
	}
	if result.Event != "inspection" {
		return result, errors.New("UNITY_E1_INSPECTION_RESPONSE_INVALID")
	}
	if result.PluginFilename == "" {
		return result, errors.New("UNITY_E1_NATIVE_ADAPTER_NOT_AVAILABLE")
	}
	return result, nil
}

func unityDiagnosticError(diagnostic map[string]any) error {
	code, _ := diagnostic["code"].(string)
	if code == "" {
		code = "UNITY_E1_OPERATION_FAILED"
	}
	return errors.New(code)
}

func unitySessionArgs(paths unityAssetPaths, gameExe, originalExe, pluginFilename string, parentPID int) ([]string, string, error) {
	pluginPath, err := unityPluginPath(paths, pluginFilename)
	if err != nil {
		return nil, "", err
	}
	pluginSHA, err := unityFileSHA256(pluginPath)
	if err != nil {
		return nil, "", errors.New("UNITY_E1_PLUGIN_HASH_UNAVAILABLE")
	}
	storePath, err := unityStorePath(paths.Root, gameExe)
	if err != nil {
		return nil, "", err
	}
	args := []string{
		"--session",
		"--game-exe", gameExe,
		"--original-exe", originalExe,
		"--engine-root", paths.Root,
		"--store-path", storePath,
		"--plugin-dll", pluginPath,
		"--plugin-sha256", pluginSHA,
		"--parent-pid", strconv.Itoa(parentPID),
		"--pilot-confirmed",
		"--pilot-copy-confirmed",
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
