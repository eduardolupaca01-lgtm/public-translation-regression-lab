package main

import (
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

const (
	bgiReceiptName = ".ia-bgi-install-v1"
	bgiLauncherName = "BGI IA.exe"
	bgiEngineRelative = "IA Traductora/.local/BGI/engine"
	bgiBridgeRelative = "IA Traductora/.local/BGI/bridge.json"
	bgiStatusRelative = "IA Traductora/.local/BGI/worker.status"
	bgiLogRelative = "IA Traductora/.local/BGI/worker.log"
)

type bgiInstallReceipt struct {
	Schema string "json:\"schema\""
	GameEXE string "json:\"game_exe\""
	GameSHA256 string "json:\"game_sha256\""
	LauncherSHA256 string "json:\"launcher_sha256\""
	EngineFiles map[string]string "json:\"engine_files\""
}

type bgiBridgeReceipt struct {
	Schema string "json:\"schema\""
	Token string "json:\"token\""
	Port int "json:\"port\""
	PID int "json:\"pid\""
	StartUnix int64 "json:\"start_unix\""
}

var bgiModelAssets = []string{
	"IATraductora.exe",
	"models/opus_ja_es/model.bin",
	"models/opus_ja_es/source.spm",
	"models/opus_ja_es/target.spm",
	"models/opus_ja_es/config.json",
	"models/opus_ja_es/shared_vocabulary.json",
	"models/opus_ja_es/source_vocabulary.json",
	"models/opus_ja_es/target_vocabulary.json",
	"models/opus_ja_es/OPUS_LICENSE.txt",
	"models/opus_en_es/model.bin",
	"models/opus_en_es/source.spm",
	"models/opus_en_es/target.spm",
	"models/opus_en_es/config.json",
	"models/opus_en_es/shared_vocabulary.json",
	"models/opus_en_es/source_vocabulary.json",
	"models/opus_en_es/target_vocabulary.json",
	"models/opus_en_es/OPUS_LICENSE.txt",
}

func bgiReadPackageAsset(pkg *packageReader, name string, limit int64) ([]byte, error) {
	if pkg == nil || pkg.files == nil || pkg.manifest.Files == nil {
		return nil, errors.New("IA_BGI_PAQUETE_INVALIDO")
	}
	item := pkg.files[name]
	expected := pkg.manifest.Files[name]
	if item == nil || len(expected) != 64 || item.UncompressedSize64 == 0 || item.UncompressedSize64 > uint64(limit) {
		return nil, fmt.Errorf("IA_BGI_ASSET_FALTANTE:%s", name)
	}
	raw, err := readZip(item, limit)
	if err != nil || hash(raw) != expected {
		return nil, fmt.Errorf("IA_BGI_ASSET_SHA_INVALIDO:%s", name)
	}
	return raw, nil
}

func bgiX86PE(raw []byte) bool {
	if len(raw) < 128 || string(raw[:2]) != "MZ" {
		return false
	}
	offset := int(binary.LittleEndian.Uint32(raw[60:64]))
	return offset >= 64 && offset+26 <= len(raw) &&
		string(raw[offset:offset+4]) == "PE\x00\x00" &&
		binary.LittleEndian.Uint16(raw[offset+4:offset+6]) == 0x014c &&
		binary.LittleEndian.Uint16(raw[offset+24:offset+26]) == 0x010b
}

func bgiPackageAssets(pkg *packageReader) (map[string][]byte, []byte, []byte, error) {
	assets := make(map[string][]byte, len(bgiModelAssets))
	for _, name := range bgiModelAssets {
		limit := int64(512 << 20)
		if name == "IATraductora.exe" {
			limit = 256 << 20
		}
		raw, err := bgiReadPackageAsset(pkg, name, limit)
		if err != nil {
			return nil, nil, nil, err
		}
		if name == "IATraductora.exe" && (len(raw) < 1024 || string(raw[:2]) != "MZ") {
			return nil, nil, nil, errors.New("IA_BGI_WORKER_PE_INVALIDO")
		}
		assets[name] = raw
	}
	launcher, err := bgiReadPackageAsset(pkg, "bgi/BGI IA.exe", 16<<20)
	if err != nil {
		return nil, nil, nil, err
	}
	hook, err := bgiReadPackageAsset(pkg, "bgi/bgi_live.dll", 32<<20)
	if err != nil {
		return nil, nil, nil, err
	}
	if !bgiX86PE(launcher) || !bgiX86PE(hook) {
		return nil, nil, nil, errors.New("IA_BGI_ASSET_X86_INVALIDO")
	}
	return assets, launcher, hook, nil
}

func bgiEnsureDirectory(root, relative string, created *[]string) (string, error) {
	path, err := visualNovelResolveUnderRoot(root, filepath.FromSlash(relative))
	if err != nil {
		return "", errors.New("IA_BGI_RUTA_NO_SEGURA")
	}
	if info, statErr := os.Lstat(path); statErr == nil {
		if !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			return "", errors.New("IA_BGI_DIRECTORIO_AJENO")
		}
		return path, nil
	} else if !os.IsNotExist(statErr) {
		return "", errors.New("IA_BGI_RUTA_NO_SEGURA")
	}
	if err := os.Mkdir(path, 0700); err != nil {
		return "", errors.New("IA_BGI_DIRECTORIO_NO_CREADO")
	}
	*created = append(*created, path)
	return path, nil
}

func bgiWriteExclusive(path string, raw []byte, mode os.FileMode) error {
	file, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
	if err != nil {
		return errors.New("IA_BGI_ARCHIVO_AJENO")
	}
	if _, err = file.Write(raw); err != nil {
		_ = file.Close()
		_ = os.Remove(path)
		return errors.New("IA_BGI_ARCHIVO_NO_ESCRITO")
	}
	if err = file.Sync(); err != nil {
		_ = file.Close()
		_ = os.Remove(path)
		return errors.New("IA_BGI_ARCHIVO_NO_SINCRONIZADO")
	}
	if err = file.Close(); err != nil {
		_ = os.Remove(path)
		return errors.New("IA_BGI_ARCHIVO_NO_CERRADO")
	}
	return nil
}

func bgiInstallPackage(gameEXE string, pkg *packageReader) error {
	detection, err := detectBGI(gameEXE)
	if err != nil {
		return err
	}
	root := detection.Root
	receiptPath := filepath.Join(root, bgiReceiptName)
	for _, path := range []string{receiptPath, filepath.Join(root, bgiLauncherName),
		filepath.Join(root, filepath.FromSlash(bgiBridgeRelative)),
		filepath.Join(root, filepath.FromSlash(bgiStatusRelative)),
		filepath.Join(root, filepath.FromSlash(bgiLogRelative))} {
		if _, err := os.Lstat(path); err == nil {
			return errors.New("IA_BGI_INSTALACION_PREVIA_O_ARCHIVO_AJENO")
		} else if !os.IsNotExist(err) {
			return errors.New("IA_BGI_RUTA_NO_SEGURA")
		}
	}
	assets, launcher, hook, err := bgiPackageAssets(pkg)
	if err != nil {
		return err
	}

	createdFiles := make([]string, 0, len(assets)+4)
	createdDirs := make([]string, 0, 8)
	engineDir := ""
	engineCreated := false
	rollback := func() {
		for i := len(createdFiles) - 1; i >= 0; i-- {
			_ = os.Remove(createdFiles[i])
		}
		if engineCreated && engineDir != "" {
			_ = os.RemoveAll(engineDir)
		}
		for i := len(createdDirs) - 1; i >= 0; i-- {
			_ = os.Remove(createdDirs[i])
		}
	}

	for _, relative := range []string{"IA Traductora", "IA Traductora/.local", "IA Traductora/.local/BGI"} {
		if _, err := bgiEnsureDirectory(root, relative, &createdDirs); err != nil {
			rollback()
			return err
		}
	}
	enginePath := filepath.Join(root, filepath.FromSlash(bgiEngineRelative))
	if _, statErr := os.Lstat(enginePath); statErr == nil {
		rollback()
		return errors.New("IA_BGI_ENGINE_DIR_AJENO")
	} else if !os.IsNotExist(statErr) {
		rollback()
		return errors.New("IA_BGI_ENGINE_DIR_INVALIDO")
	}
	engineDir = enginePath
	if err := os.Mkdir(engineDir, 0700); err != nil {
		rollback()
		return errors.New("IA_BGI_ENGINE_DIR_NO_CREADO")
	}
	engineCreated = true
	engineInfo, err := os.Lstat(engineDir)
	if err != nil || !engineInfo.IsDir() || engineInfo.Mode()&os.ModeSymlink != 0 {
		rollback()
		return errors.New("IA_BGI_ENGINE_DIR_INVALIDO")
	}

	names := make([]string, 0, len(assets))
	for name := range assets {
		names = append(names, name)
	}
	sort.Strings(names)
	engineHashes := make(map[string]string, len(assets)+1)
	for _, name := range names {
		raw := assets[name]
		target, resolveErr := visualNovelResolveUnderRoot(root, filepath.ToSlash(filepath.Join(bgiEngineRelative, name)))
		if resolveErr != nil {
			rollback()
			return errors.New("IA_BGI_ASSET_RUTA_INVALIDA")
		}
		if err := os.MkdirAll(filepath.Dir(target), 0700); err != nil {
			rollback()
			return errors.New("IA_BGI_ASSET_DIRECTORIO_NO_CREADO")
		}
		if err := bgiWriteExclusive(target, raw, 0600); err != nil {
			rollback()
			return err
		}
		createdFiles = append(createdFiles, target)
		engineHashes[name] = visualNovelSHA256(raw)
	}
	hookPath, err := visualNovelResolveUnderRoot(root, filepath.ToSlash(filepath.Join(bgiEngineRelative, "bgi_live.dll")))
	if err != nil {
		rollback()
		return errors.New("IA_BGI_HOOK_RUTA_INVALIDA")
	}
	if err := bgiWriteExclusive(hookPath, hook, 0600); err != nil {
		rollback()
		return err
	}
	createdFiles = append(createdFiles, hookPath)
	engineHashes["bgi_live.dll"] = visualNovelSHA256(hook)

	launcherPath := filepath.Join(root, bgiLauncherName)
	if err := bgiWriteExclusive(launcherPath, launcher, 0700); err != nil {
		rollback()
		return err
	}
	createdFiles = append(createdFiles, launcherPath)

	bridgePath := filepath.Join(root, filepath.FromSlash(bgiBridgeRelative))
	if err := bgiWriteExclusive(bridgePath, []byte("{}"), 0600); err != nil {
		rollback()
		return err
	}
	createdFiles = append(createdFiles, bridgePath)
	statusPath := filepath.Join(root, filepath.FromSlash(bgiStatusRelative))
	if err := bgiWriteExclusive(statusPath, []byte("IA_BGI_NO_INICIADO"), 0600); err != nil {
		rollback()
		return err
	}
	createdFiles = append(createdFiles, statusPath)

	gameRaw, err := os.ReadFile(detection.Executable)
	if err != nil {
		rollback()
		return errors.New("IA_BGI_EJECUTABLE_ILEGIBLE")
	}
	receipt := bgiInstallReceipt{
		Schema: "ia-bgi-install-v1",
		GameEXE: filepath.Base(detection.Executable),
		GameSHA256: visualNovelSHA256(gameRaw),
		LauncherSHA256: visualNovelSHA256(launcher),
		EngineFiles: engineHashes,
	}
	rawReceipt, err := json.Marshal(receipt)
	if err != nil {
		rollback()
		return errors.New("IA_BGI_RECIBO_NO_CODIFICADO")
	}
	if err := bgiWriteExclusive(receiptPath, rawReceipt, 0600); err != nil {
		rollback()
		return err
	}
	return nil
}

func bgiReadReceipt(root string) (bgiInstallReceipt, error) {
	var receipt bgiInstallReceipt
	path := filepath.Join(root, bgiReceiptName)
	raw, err := visualNovelRegularNoLink(path, 64<<10)
	if err != nil {
		return receipt, errors.New("IA_BGI_NO_INSTALADO")
	}
	if json.Unmarshal(raw, &receipt) != nil || receipt.Schema != "ia-bgi-install-v1" ||
		filepath.Base(receipt.GameEXE) != receipt.GameEXE ||
		!strings.EqualFold(filepath.Ext(receipt.GameEXE), ".exe") ||
		len(receipt.GameSHA256) != 64 || len(receipt.LauncherSHA256) != 64 ||
		len(receipt.EngineFiles) != len(bgiModelAssets)+1 {
		return receipt, errors.New("IA_BGI_RECIBO_INVALIDO")
	}
	return receipt, nil
}

func bgiVerifyEngine(root string, receipt bgiInstallReceipt) error {
	engineDir := filepath.Join(root, filepath.FromSlash(bgiEngineRelative))
	if err := visualNovelRegularDir(engineDir); err != nil {
		return errors.New("IA_BGI_ENGINE_NO_INSTALADO")
	}
	expected := make(map[string]string, len(receipt.EngineFiles))
	for name, digest := range receipt.EngineFiles {
		if filepath.IsAbs(name) || strings.Contains(name, "..") || len(digest) != 64 {
			return errors.New("IA_BGI_RECIBO_INVALIDO")
		}
		expected[filepath.ToSlash(name)] = digest
	}
	err := filepath.WalkDir(engineDir, func(path string, entry fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		info, err := entry.Info()
		if err != nil || info.Mode()&os.ModeSymlink != 0 {
			return errors.New("IA_BGI_ENGINE_RUTA_AJENA")
		}
		if entry.IsDir() {
			return nil
		}
		relative, err := filepath.Rel(engineDir, path)
		if err != nil {
			return err
		}
		name := filepath.ToSlash(relative)
		digest, ok := expected[name]
		if !ok {
			return fmt.Errorf("IA_BGI_ASSET_AJENO:%s", name)
		}
		raw, err := visualNovelRegularNoLink(path, 512<<20)
		if err != nil || visualNovelSHA256(raw) != digest {
			return fmt.Errorf("IA_BGI_ASSET_MODIFICADO:%s", name)
		}
		delete(expected, name)
		return nil
	})
	if err != nil {
		return err
	}
	if len(expected) != 0 {
		return errors.New("IA_BGI_ASSET_FALTANTE")
	}
	return nil
}

func bgiWorkerActive(root string) bool {
	path := filepath.Join(root, filepath.FromSlash(bgiBridgeRelative))
	raw, err := visualNovelRegularNoLink(path, 4096)
	if err != nil {
		return false
	}
	var session bgiBridgeReceipt
	if json.Unmarshal(raw, &session) != nil ||
		session.Schema != "ia-traductora-bridge-v1" ||
		len(session.Token) != 64 || session.PID <= 0 ||
		session.Port <= 0 || session.Port > 65535 {
		return false
	}
	return bgiPIDAlive(session.PID)
}

func bgiInspectInstall(root string) (string, error) {
	absolute, err := filepath.Abs(root)
	if err != nil {
		return "", errors.New("IA_BGI_ROOT_INVALIDO")
	}
	if err := visualNovelRegularDir(absolute); err != nil {
		return "", errors.New("IA_BGI_ROOT_INVALIDO")
	}
	receipt, err := bgiReadReceipt(absolute)
	if err != nil {
		return "", err
	}
	gameRaw, err := visualNovelRegularNoLink(filepath.Join(absolute, receipt.GameEXE), bgiMaxExecutableBytes)
	if err != nil || visualNovelSHA256(gameRaw) != receipt.GameSHA256 {
		return "", errors.New("IA_BGI_JUEGO_MODIFICADO")
	}
	launcher, err := visualNovelRegularNoLink(filepath.Join(absolute, bgiLauncherName), 16<<20)
	if err != nil || visualNovelSHA256(launcher) != receipt.LauncherSHA256 {
		return "", errors.New("IA_BGI_LANZADOR_MODIFICADO")
	}
	if err := bgiVerifyEngine(absolute, receipt); err != nil {
		return "", err
	}
	if bgiWorkerActive(absolute) {
		return "BGI instalado · OPUS activo · abre BGI IA.exe para jugar", nil
	}
	statusPath := filepath.Join(absolute, filepath.FromSlash(bgiStatusRelative))
	if status, readErr := visualNovelRegularNoLink(statusPath, 1024); readErr == nil {
		var startup struct {
			Schema string "json:\"schema\""
			Code string "json:\"code\""
		}
		if json.Unmarshal(status, &startup) == nil &&
			startup.Schema == "ia-traductora-startup-v1" &&
			strings.HasPrefix(startup.Code, "IA_") {
			if startup.Code == "IA_BGI_SESSION_READY" {
				// A previous READY marker is not evidence of a running worker.
				// bgiWorkerActive above checks the currently live bridge.
				return "BGI instalado · sesión anterior finalizada; abre BGI IA.exe para iniciar OPUS", nil
			}
			return "BGI instalado · " + startup.Code, nil
		}
		return "BGI instalado · " + strings.TrimSpace(string(status)), nil
	}
	return "BGI instalado · listo para usar BGI IA.exe", nil
}

func bgiRestore(root string) error {
	absolute, err := filepath.Abs(root)
	if err != nil {
		return errors.New("IA_BGI_ROOT_INVALIDO")
	}
	receipt, err := bgiReadReceipt(absolute)
	if err != nil {
		return err
	}
	if bgiWorkerActive(absolute) {
		return errors.New("IA_BGI_CIERRA_EL_JUEGO_ANTES_DE_RESTAURAR")
	}
	gamePath := filepath.Join(absolute, receipt.GameEXE)
	gameRaw, err := visualNovelRegularNoLink(gamePath, bgiMaxExecutableBytes)
	if err != nil || visualNovelSHA256(gameRaw) != receipt.GameSHA256 {
		return errors.New("IA_BGI_JUEGO_MODIFICADO")
	}
	launcherPath := filepath.Join(absolute, bgiLauncherName)
	launcher, err := visualNovelRegularNoLink(launcherPath, 16<<20)
	if err != nil || visualNovelSHA256(launcher) != receipt.LauncherSHA256 {
		return errors.New("IA_BGI_LANZADOR_AJENO")
	}
	if err := bgiVerifyEngine(absolute, receipt); err != nil {
		return err
	}
	for _, relative := range []string{bgiBridgeRelative, bgiStatusRelative, bgiLogRelative} {
		path := filepath.Join(absolute, filepath.FromSlash(relative))
		if _, err := os.Lstat(path); err == nil {
			limit := int64(4096)
			if relative == bgiLogRelative {
				limit = 64 << 20
			}
			raw, readErr := visualNovelRegularNoLink(path, limit)
			if readErr != nil ||
				(relative == bgiBridgeRelative && string(raw) != "{}" && !bgiWorkerSessionOwned(raw)) ||
				(relative == bgiStatusRelative && !bgiWorkerStatusOwned(raw)) ||
				(relative == bgiLogRelative && !strings.HasPrefix(string(raw), "IA_BGI_WORKER_LOG_V1\n")) {
				return errors.New("IA_BGI_ARCHIVO_AJENO")
			}
		} else if !os.IsNotExist(err) {
			return errors.New("IA_BGI_ARCHIVO_AJENO")
		}
	}
	engineDir := filepath.Join(absolute, filepath.FromSlash(bgiEngineRelative))
	if err := os.RemoveAll(engineDir); err != nil {
		return errors.New("IA_BGI_ENGINE_NO_RESTAURADO")
	}
	for _, relative := range []string{bgiBridgeRelative, bgiStatusRelative, bgiLogRelative, bgiLauncherName, bgiReceiptName} {
		path := filepath.Join(absolute, filepath.FromSlash(relative))
		if _, err := os.Lstat(path); err == nil {
			if err := os.Remove(path); err != nil {
				return errors.New("IA_BGI_ARCHIVO_NO_RESTAURADO")
			}
		} else if !os.IsNotExist(err) {
			return errors.New("IA_BGI_ARCHIVO_NO_RESTAURADO")
		}
	}
	// IA Traductora/.local/BGI/cache is deliberately preserved.
	return nil
}

func bgiWorkerStatusOwned(raw []byte) bool {
	if string(raw) == "IA_BGI_NO_INICIADO" {
		return true
	}
	var status struct {
		Schema string "json:\"schema\""
		Code string "json:\"code\""
	}
	return json.Unmarshal(raw, &status) == nil &&
		status.Schema == "ia-traductora-startup-v1" &&
		len(status.Code) > 3 && len(status.Code) <= 90 &&
		strings.HasPrefix(status.Code, "IA_")
}

func bgiWorkerSessionOwned(raw []byte) bool {
	var session bgiBridgeReceipt
	return json.Unmarshal(raw, &session) == nil &&
		session.Schema == "ia-traductora-bridge-v1" &&
		len(session.Token) == 64 && session.Port > 0 &&
		session.Port <= 65535 && session.PID > 0
}
