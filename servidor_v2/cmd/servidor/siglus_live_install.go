package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
)

const (
	siglusLiveReceiptSchema = "ia-siglus-live-install-v1"
	siglusLiveReceiptName   = "install-v1.json"
	siglusLiveLauncherName  = "SIGLUS IA.exe"
	siglusLiveHookName      = "siglus-live-hook.dll"
	siglusLiveLicenseName   = "MINHOOK-LICENSE.txt"
)

type siglusLiveReceipt struct {
	Schema             string            `json:"schema"`
	State              string            `json:"state"`
	EngineName         string            `json:"engine_name"`
	EngineSHA256       string            `json:"engine_sha256"`
	SceneSHA256        map[string]string `json:"scene_sha256"`
	RuntimeFingerprint string            `json:"runtime_fingerprint"`
	CacheKey           string            `json:"cache_key,omitempty"`
	Files              map[string]string `json:"files"`
}

type siglusLiveInstallPaths struct {
	Root     string
	Sidecar  string
	Receipt  string
	Launcher string
	Hook     string
	License  string
}

func siglusLivePaths(detection siglusDetection) siglusLiveInstallPaths {
	sidecar := filepath.Join(detection.Root, brandFolder, "SIGLUS")
	return siglusLiveInstallPaths{
		Root: detection.Root, Sidecar: sidecar,
		Receipt: filepath.Join(sidecar, siglusLiveReceiptName),
		Launcher: filepath.Join(detection.Root, siglusLiveLauncherName),
		Hook: filepath.Join(sidecar, siglusLiveHookName),
		License: filepath.Join(sidecar, siglusLiveLicenseName),
	}
}

func siglusLivePatchRoot(detection siglusDetection) string {
	return filepath.Join(detection.Root, brandFolder, ".local", "SiglusBeta", "scene-patches")
}

type siglusLivePatchManifestEntry struct {
	Scene          string `json:"scene"`
	Backup         string `json:"backup"`
	OriginalSHA256 string `json:"original_sha256"`
	PatchedSHA256  string `json:"patched_sha256"`
}

type siglusLivePatchManifest struct {
	Schema   string                         `json:"schema"`
	GameRoot string                         `json:"game_root"`
	Entries  []siglusLivePatchManifestEntry `json:"entries"`
}

func siglusLivePatchManifestMatches(detection siglusDetection, sceneName,
	originalSHA, currentSHA string) bool {
	if !siglusLiveValidSHA(originalSHA) || !siglusLiveValidSHA(currentSHA) {
		return false
	}
	patchRoot := siglusLivePatchRoot(detection)
	if vxaceCloneCheckAncestors(patchRoot) != nil {
		return false
	}
	manifestPath := filepath.Join(patchRoot, "scene-patches.json")
	info, err := os.Lstat(manifestPath)
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 ||
		info.Size() <= 0 || info.Size() > 1024*1024 {
		return false
	}
	raw, err := os.ReadFile(manifestPath)
	if err != nil {
		return false
	}
	var manifest siglusLivePatchManifest
	if json.Unmarshal(raw, &manifest) != nil ||
		manifest.Schema != "ia-siglus-live-scene-patches-v1" ||
		!strings.EqualFold(filepath.Clean(manifest.GameRoot), filepath.Clean(detection.Root)) {
		return false
	}
	for _, entry := range manifest.Entries {
		if !strings.EqualFold(filepath.Base(entry.Scene), filepath.Base(sceneName)) {
			continue
		}
		if entry.OriginalSHA256 != originalSHA || entry.PatchedSHA256 != currentSHA ||
			entry.Backup == "" || strings.Contains(entry.Backup, "\\") ||
			filepath.IsAbs(entry.Backup) {
			return false
		}
		relative := filepath.Clean(filepath.FromSlash(entry.Backup))
		if relative == "." || relative == ".." ||
			strings.HasPrefix(relative, ".."+string(os.PathSeparator)) {
			return false
		}
		backup := filepath.Join(patchRoot, relative)
		rel, relErr := filepath.Rel(patchRoot, backup)
		if relErr != nil || rel == ".." ||
			strings.HasPrefix(rel, ".."+string(os.PathSeparator)) ||
			!ordinary(backup) || vxaceCloneCheckAncestors(filepath.Dir(backup)) != nil {
			return false
		}
		backupSHA, digestErr := digestFile(backup)
		return digestErr == nil && backupSHA == originalSHA
	}
	return false
}


func siglusLiveEnsureDirectory(path string) error {
	if err := os.MkdirAll(path, 0700); err != nil {
		return errors.New("IA_SIGLUS_LIVE_DIRECTORIO_NO_CREADO")
	}
	if vxaceCloneCheckAncestors(path) != nil {
		return errors.New("IA_SIGLUS_LIVE_RUTA_INSEGURA")
	}
	info, err := os.Lstat(path)
	if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
		return errors.New("IA_SIGLUS_LIVE_DIRECTORIO_INVALIDO")
	}
	return nil
}

func siglusLiveValidSHA(value string) bool {
	if len(value) != 64 {
		return false
	}
	decoded, err := hex.DecodeString(value)
	return err == nil && len(decoded) == sha256.Size
}

func siglusLiveGameIdentity(detection siglusDetection) (string, map[string]string, error) {
	engineSHA, err := digestFile(detection.EngineEXE)
	if err != nil || !siglusLiveValidSHA(engineSHA) {
		return "", nil, errors.New("IA_SIGLUS_LIVE_ENGINE_SHA_FALLO")
	}
	scenes := make(map[string]string, len(detection.ScenePCKs))
	seen := make(map[string]struct{}, len(detection.ScenePCKs))
	for _, filename := range detection.ScenePCKs {
		name := strings.ToLower(filepath.Base(filename))
		if name == "" || name == "." || name == ".." ||
			strings.Contains(name, "/") || strings.Contains(name, "\\") || strings.Contains(name, ":") {
			return "", nil, errors.New("IA_SIGLUS_LIVE_SCENE_NOMBRE_INVALIDO")
		}
		if _, exists := seen[name]; exists {
			return "", nil, errors.New("IA_SIGLUS_LIVE_SCENE_DUPLICADA")
		}
		seen[name] = struct{}{}
		digest, digestErr := digestFile(filename)
		if digestErr != nil || !siglusLiveValidSHA(digest) {
			return "", nil, errors.New("IA_SIGLUS_LIVE_SCENE_SHA_FALLO")
		}
		scenes[name] = digest
	}
	if len(scenes) == 0 {
		return "", nil, errors.New("IA_SIGLUS_LIVE_SCENES_AUSENTES")
	}
	return engineSHA, scenes, nil
}

func siglusLiveIdentityMatches(receipt siglusLiveReceipt, detection siglusDetection) error {
	if !strings.EqualFold(receipt.EngineName, filepath.Base(detection.EngineEXE)) {
		return errors.New("IA_SIGLUS_LIVE_JUEGO_CAMBIO")
	}
	engineSHA, scenes, err := siglusLiveGameIdentity(detection)
	if err != nil {
		return err
	}
	if receipt.EngineSHA256 != engineSHA || len(receipt.SceneSHA256) != len(scenes) {
		return errors.New("IA_SIGLUS_LIVE_JUEGO_CAMBIO")
	}
	for name, digest := range scenes {
		original := receipt.SceneSHA256[name]
		if original == digest {
			continue
		}
		// A running session may temporarily replace only the scene chunks
		// listed in its authenticated rollback manifest. The original backup
		// must still match the installation receipt before status is accepted.
		if !siglusLivePatchManifestMatches(detection, name, original, digest) {
			return errors.New("IA_SIGLUS_LIVE_JUEGO_CAMBIO")
		}
	}
	return nil
}

func siglusLiveReadReceipt(path string) (siglusLiveReceipt, error) {
	var receipt siglusLiveReceipt
	info, statErr := os.Lstat(path)
	if os.IsNotExist(statErr) {
		return receipt, os.ErrNotExist
	}
	if statErr != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 ||
		vxaceCloneCheckAncestors(filepath.Dir(path)) != nil {
		return receipt, errors.New("IA_SIGLUS_LIVE_RECIBO_AUSENTE_O_INVALIDO")
	}
	raw, err := os.ReadFile(path)
	if err != nil || len(raw) == 0 || len(raw) > 128*1024 {
		return receipt, errors.New("IA_SIGLUS_LIVE_RECIBO_INVALIDO")
	}
	if json.Unmarshal(raw, &receipt) != nil ||
		receipt.Schema != siglusLiveReceiptSchema ||
		(receipt.State != "installing" && receipt.State != "active" && receipt.State != "restored") ||
		receipt.EngineName == "" ||
		!siglusLiveValidSHA(receipt.EngineSHA256) ||
		!siglusLiveValidSHA(receipt.RuntimeFingerprint) ||
		(receipt.CacheKey != "" && !siglusLiveValidSHA(receipt.CacheKey)) ||
		len(receipt.SceneSHA256) == 0 ||
		len(receipt.Files) != 3 {
		return siglusLiveReceipt{}, errors.New("IA_SIGLUS_LIVE_RECIBO_INVALIDO")
	}
	for name, digest := range receipt.SceneSHA256 {
		if name == "" || filepath.Base(name) != name ||
			strings.Contains(name, "/") || strings.Contains(name, "\\") || strings.Contains(name, ":") ||
			!siglusLiveValidSHA(digest) {
			return siglusLiveReceipt{}, errors.New("IA_SIGLUS_LIVE_RECIBO_INVALIDO")
		}
	}
	for _, name := range []string{siglusLiveLauncherName, siglusLiveHookName, siglusLiveLicenseName} {
		if !siglusLiveValidSHA(receipt.Files[name]) {
			return siglusLiveReceipt{}, errors.New("IA_SIGLUS_LIVE_RECIBO_INVALIDO")
		}
	}
	return receipt, nil
}

func siglusLiveWriteReceipt(path string, receipt siglusLiveReceipt) error {
	raw, err := json.MarshalIndent(receipt, "", "  ")
	if err != nil {
		return errors.New("IA_SIGLUS_LIVE_RECIBO_ESCRITURA_FALLO")
	}
	if err = writeAtomic(path, append(raw, '\n')); err != nil {
		return errors.New("IA_SIGLUS_LIVE_RECIBO_ESCRITURA_FALLO")
	}
	return nil
}

func siglusLiveDestinationFiles(paths siglusLiveInstallPaths) map[string]string {
	return map[string]string{
		siglusLiveLauncherName: paths.Launcher,
		siglusLiveHookName:     paths.Hook,
		siglusLiveLicenseName:  paths.License,
	}
}

func siglusLiveCheckExistingFiles(paths siglusLiveInstallPaths, expected map[string]string) error {
	for name, filename := range siglusLiveDestinationFiles(paths) {
		info, err := os.Lstat(filename)
		if os.IsNotExist(err) {
			continue
		}
		if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 ||
			vxaceCloneCheckAncestors(filepath.Dir(filename)) != nil {
			return errors.New("IA_SIGLUS_LIVE_ARCHIVO_EXISTENTE_NO_SEGURO")
		}
		got, hashErr := digestFile(filename)
		if hashErr != nil || got != expected[name] {
			return errors.New("IA_SIGLUS_LIVE_ARCHIVO_AJENO_EXISTE")
		}
	}
	return nil
}

func siglusLiveCopyOwned(source, destination, expected string, mode os.FileMode) error {
	if !ordinary(source) || vxaceCloneCheckAncestors(filepath.Dir(source)) != nil {
		return errors.New("IA_SIGLUS_LIVE_ASSET_ORIGEN_INVALIDO")
	}
	sourceInfo, err := os.Stat(source)
	if err != nil || sourceInfo.Size() <= 0 || sourceInfo.Size() > 128*1024*1024 {
		return errors.New("IA_SIGLUS_LIVE_ASSET_TAMANO_INVALIDO")
	}
	sourceSHA, err := digestFile(source)
	if err != nil || sourceSHA != expected {
		return errors.New("IA_SIGLUS_LIVE_ASSET_SHA_INVALIDO")
	}
	if vxaceCloneCheckAncestors(filepath.Dir(destination)) != nil {
		return errors.New("IA_SIGLUS_LIVE_DESTINO_RUTA_INSEGURA")
	}
	if info, statErr := os.Lstat(destination); statErr == nil {
		if !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 {
			return errors.New("IA_SIGLUS_LIVE_DESTINO_NO_REGULAR")
		}
		got, hashErr := digestFile(destination)
		if hashErr == nil && got == expected {
			return nil
		}
		return errors.New("IA_SIGLUS_LIVE_ARCHIVO_AJENO_EXISTE")
	} else if !os.IsNotExist(statErr) {
		return errors.New("IA_SIGLUS_LIVE_DESTINO_NO_INSPECCIONABLE")
	}

	input, err := os.Open(source)
	if err != nil {
		return errors.New("IA_SIGLUS_LIVE_ASSET_ORIGEN_NO_LEIBLE")
	}
	defer input.Close()
	output, err := os.OpenFile(destination, os.O_CREATE|os.O_EXCL|os.O_WRONLY, mode)
	if err != nil {
		return errors.New("IA_SIGLUS_LIVE_ARCHIVO_NO_CREADO")
	}
	hash := sha256.New()
	_, copyErr := io.CopyBuffer(
		io.MultiWriter(output, hash),
		io.LimitReader(input, 128*1024*1024+1),
		make([]byte, 256*1024),
	)
	syncErr := output.Sync()
	closeErr := output.Close()
	if copyErr != nil || syncErr != nil || closeErr != nil ||
		hex.EncodeToString(hash.Sum(nil)) != expected {
		_ = os.Remove(destination)
		return errors.New("IA_SIGLUS_LIVE_COPIA_SHA_INVALIDO")
	}
	return nil
}

func siglusLiveVerifyFiles(paths siglusLiveInstallPaths, receipt siglusLiveReceipt) error {
	for name, filename := range siglusLiveDestinationFiles(paths) {
		if !ordinary(filename) || vxaceCloneCheckAncestors(filepath.Dir(filename)) != nil {
			return errors.New("IA_SIGLUS_LIVE_ARCHIVO_INSTALADO_AUSENTE")
		}
		got, err := digestFile(filename)
		if err != nil || got != receipt.Files[name] {
			return errors.New("IA_SIGLUS_LIVE_ARCHIVO_INSTALADO_MODIFICADO")
		}
	}
	return nil
}

func siglusLiveRemoveOwned(filename, expected string) error {
	info, err := os.Lstat(filename)
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 ||
		vxaceCloneCheckAncestors(filepath.Dir(filename)) != nil {
		return errors.New("IA_SIGLUS_LIVE_ARCHIVO_NO_SEGURO")
	}
	got, err := digestFile(filename)
	if err != nil || got != expected {
		return errors.New("IA_SIGLUS_LIVE_ARCHIVO_AJENO_MODIFICADO")
	}
	if err = os.Remove(filename); err != nil {
		return errors.New("IA_SIGLUS_LIVE_ARCHIVO_NO_RETIRADO")
	}
	return nil
}

func siglusLiveInstallExists(engineEXE string) bool {
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return false
	}
	paths := siglusLivePaths(detection)
	receipt, err := siglusLiveReadReceipt(paths.Receipt)
	if err != nil || receipt.State == "restored" {
		return false
	}
	if receipt.State != "active" || siglusLiveIdentityMatches(receipt, detection) != nil {
		return false
	}
	cacheRoot, err := siglusCacheRoot(detection)
	if err != nil || receipt.CacheKey == "" || receipt.CacheKey != filepath.Base(cacheRoot) {
		return false
	}
	return siglusLiveVerifyFiles(paths, receipt) == nil
}

func siglusInstallLive(engineEXE string, pkg *packageReader) error {
	return siglusInstallLiveWithProgress(engineEXE, pkg, nil)
}

func siglusInstallLiveWithProgress(engineEXE string, pkg *packageReader, progress func(string)) error {
	if progress != nil {
		progress("Verificando SiglusEngine.exe, Scene*.pck y que el juego esté cerrado.")
	}
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return err
	}
	if err = siglusEnsureGameClosed(detection.EngineEXE); err != nil {
		return err
	}
	if progress != nil {
		progress("Preparando runtime OPUS verificado y memoria local.")
	}
	worker, _, cacheLauncher, cacheHook, err := siglusEnsureLiveRuntime(pkg)
	if err != nil {
		return err
	}
	if err = siglusLiveRestoreScenePatches(worker, detection); err != nil {
		return err
	}
	_, hashes, fingerprint, err := siglusRuntimeFiles(pkg)
	if err != nil {
		return err
	}
	engineDir := filepath.Dir(worker)
	cacheLicense := filepath.Join(engineDir, "MINHOOK-LICENSE.txt")
	if !ordinary(cacheLauncher) || !ordinary(cacheHook) || !ordinary(cacheLicense) {
		return errors.New("IA_SIGLUS_LIVE_RUNTIME_ARCHIVO_AUSENTE")
	}

	engineSHA, sceneHashes, err := siglusLiveGameIdentity(detection)
	if err != nil {
		return err
	}
	cacheRoot, err := siglusCacheRoot(detection)
	if err != nil {
		return err
	}
	cacheKey := filepath.Base(cacheRoot)
	if !siglusLiveValidSHA(cacheKey) {
		return errors.New("IA_SIGLUS_LIVE_CACHE_KEY_INVALIDA")
	}
	paths := siglusLivePaths(detection)
	if err = siglusLiveEnsureDirectory(paths.Sidecar); err != nil {
		return err
	}
	expected := map[string]string{
		siglusLiveLauncherName: hashes[siglusPackageLiveProbe],
		siglusLiveHookName:     hashes[siglusPackageLiveHook],
		siglusLiveLicenseName:  hashes[siglusPackageLiveLicense],
	}
	for _, digest := range expected {
		if !siglusLiveValidSHA(digest) {
			return errors.New("IA_SIGLUS_LIVE_MANIFIESTO_INVALIDO")
		}
	}

	receipt, readErr := siglusLiveReadReceipt(paths.Receipt)
	newReceipt := siglusLiveReceipt{
		Schema: siglusLiveReceiptSchema, State: "installing",
		EngineName: filepath.Base(detection.EngineEXE), EngineSHA256: engineSHA,
		SceneSHA256: sceneHashes, RuntimeFingerprint: fingerprint, CacheKey: cacheKey, Files: expected,
	}
	if os.IsNotExist(readErr) {
		for _, filename := range siglusLiveDestinationFiles(paths) {
			if _, statErr := os.Lstat(filename); statErr == nil {
				return errors.New("IA_SIGLUS_LIVE_ARCHIVO_AJENO_EXISTE")
			} else if !os.IsNotExist(statErr) {
				return errors.New("IA_SIGLUS_LIVE_ARCHIVO_NO_INSPECCIONABLE")
			}
		}
		receipt = newReceipt
		if err = siglusLiveWriteReceipt(paths.Receipt, receipt); err != nil {
			return err
		}
	} else if readErr != nil {
		return readErr
	} else if receipt.State == "restored" {
		for name, filename := range siglusLiveDestinationFiles(paths) {
			if _, statErr := os.Lstat(filename); statErr == nil {
				if removeErr := siglusLiveRemoveOwned(filename, receipt.Files[name]); removeErr != nil {
					return removeErr
				}
			} else if !os.IsNotExist(statErr) {
				return errors.New("IA_SIGLUS_LIVE_ARCHIVO_NO_INSPECCIONABLE")
			}
		}
		receipt = newReceipt
		if err = siglusLiveWriteReceipt(paths.Receipt, receipt); err != nil {
			return err
		}
	} else {
		if err = siglusLiveIdentityMatches(receipt, detection); err != nil {
			return err
		}
		if receipt.RuntimeFingerprint != fingerprint {
			return errors.New("IA_SIGLUS_LIVE_VERSION_DISTINTA_RESTAURAR_PRIMERO")
		}
		if receipt.CacheKey != "" && receipt.CacheKey != cacheKey {
			return errors.New("IA_SIGLUS_LIVE_CACHE_KEY_DISTINTA")
		}
		receipt.CacheKey = cacheKey
		if err = siglusLiveCheckExistingFiles(paths, receipt.Files); err != nil {
			return err
		}
		receipt.State = "installing"
		if err = siglusLiveWriteReceipt(paths.Receipt, receipt); err != nil {
			return err
		}
	}

	sources := map[string]string{
		siglusLiveLauncherName: cacheLauncher,
		siglusLiveHookName:     cacheHook,
		siglusLiveLicenseName:  cacheLicense,
	}
	modes := map[string]os.FileMode{
		siglusLiveLauncherName: 0700,
		siglusLiveHookName:     0600,
		siglusLiveLicenseName:  0600,
	}
	if progress != nil {
		progress("Copiando launcher, hook y licencia del adaptador.")
	}
	for name, filename := range siglusLiveDestinationFiles(paths) {
		if err = siglusLiveCopyOwned(sources[name], filename, receipt.Files[name], modes[name]); err != nil {
			return err
		}
	}
	if progress != nil {
		progress("Verificando archivos instalados y huellas SHA-256.")
	}
	if err = siglusLiveVerifyFiles(paths, receipt); err != nil {
		return err
	}
	receipt.State = "active"
	return siglusLiveWriteReceipt(paths.Receipt, receipt)
}

func siglusVerifyLiveInstallation(engineEXE string, pkg *packageReader) (
	worker, cli, launcher, hook, cacheRoot string, err error,
) {
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return "", "", "", "", "", err
	}
	worker, cli, _, _, err = siglusEnsureLiveRuntime(pkg)
	if err != nil {
		return "", "", "", "", "", err
	}
	_, _, fingerprint, err := siglusRuntimeFiles(pkg)
	if err != nil {
		return "", "", "", "", "", err
	}
	paths := siglusLivePaths(detection)
	receipt, err := siglusLiveReadReceipt(paths.Receipt)
	if err != nil || receipt.State != "active" {
		return "", "", "", "", "", errors.New("IA_SIGLUS_LIVE_NO_INSTALADO")
	}
	if err = siglusLiveIdentityMatches(receipt, detection); err != nil {
		return "", "", "", "", "", err
	}
	if receipt.RuntimeFingerprint != fingerprint {
		return "", "", "", "", "", errors.New("IA_SIGLUS_LIVE_VERSION_DISTINTA")
	}
	cacheRoot, err = siglusCacheRoot(detection)
	if err != nil {
		return "", "", "", "", "", err
	}
	if receipt.CacheKey == "" || receipt.CacheKey != filepath.Base(cacheRoot) {
		return "", "", "", "", "", errors.New("IA_SIGLUS_LIVE_CACHE_KEY_DISTINTA")
	}
	if err = siglusLiveVerifyFiles(paths, receipt); err != nil {
		return "", "", "", "", "", err
	}
	return worker, cli, paths.Launcher, paths.Hook, cacheRoot, nil
}

func siglusLiveRuntimeWorkerFromReceipt(receipt siglusLiveReceipt) (string, error) {
	if !siglusLiveValidSHA(receipt.RuntimeFingerprint) {
		return "", errors.New("IA_SIGLUS_LIVE_RUNTIME_IDENTIDAD_INVALIDA")
	}
	cache, err := os.UserCacheDir()
	if err != nil || cache == "" {
		return "", errors.New("IA_SIGLUS_LIVE_RUNTIME_CACHE_NO_DISPONIBLE")
	}
	worker := filepath.Join(cache, "IA Traductora", "Siglus",
		receipt.RuntimeFingerprint, "engine", "IATraductoraSiglus.exe")
	if !ordinary(worker) || vxaceCloneCheckAncestors(filepath.Dir(worker)) != nil {
		return "", errors.New("IA_SIGLUS_LIVE_RUNTIME_ARCHIVO_AUSENTE")
	}
	return worker, nil
}

func siglusRestoreLive(engineEXE string) error {
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return err
	}
	if err = siglusEnsureGameClosed(detection.EngineEXE); err != nil {
		return err
	}
	paths := siglusLivePaths(detection)
	receipt, err := siglusLiveReadReceipt(paths.Receipt)
	if err != nil {
		return err
	}
	patchManifest := filepath.Join(siglusLivePatchRoot(detection), "scene-patches.json")
	if _, statErr := os.Lstat(patchManifest); statErr == nil {
		worker, workerErr := siglusLiveRuntimeWorkerFromReceipt(receipt)
		if workerErr != nil {
			return workerErr
		}
		if err = siglusLiveRestoreScenePatches(worker, detection); err != nil {
			return err
		}
	} else if !os.IsNotExist(statErr) {
		return errors.New("IA_SIGLUS_LIVE_PCK_RESTORE_FAILED")
	}
	if receipt.State == "restored" {
		return nil
	}
	if err = siglusLiveIdentityMatches(receipt, detection); err != nil {
		return err
	}
	for name, filename := range siglusLiveDestinationFiles(paths) {
		if err = siglusLiveRemoveOwned(filename, receipt.Files[name]); err != nil {
			return err
		}
	}
	receipt.State = "restored"
	return siglusLiveWriteReceipt(paths.Receipt, receipt)
}
