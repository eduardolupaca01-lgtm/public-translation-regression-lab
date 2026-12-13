package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/csv"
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
	"sync"
	"time"
	"unicode"
	"unicode/utf16"
	"unicode/utf8"
)

const (
	siglusPackageWorker    = "siglus/IATraductoraSiglus.exe"
	siglusPackageCLI       = "siglus/siglus-ssu.exe"
	siglusPackageLicense   = "siglus/LICENSE.txt"
	siglusPackageNotice    = "siglus/NOTICE.txt"
	siglusPackageLiveProbe   = "siglus-live/SIGLUS-LIVE-PROBE.exe"
	siglusPackageLiveHook    = "siglus-live/siglus-live-hook.dll"
	siglusPackageLiveLicense = "siglus-live/MINHOOK-LICENSE.txt"
	siglusRuntimeSchema    = "ia-traductora-siglus-runtime-v1"
	siglusBetaInfoFilename = "SIGLUS-BETA-INFO.txt"
	siglusWorkPrefix       = ".siglus-beta-work-"
	siglusRuntimeVersion   = "0.5.10"
)

var siglusUserCacheDir = os.UserCacheDir

type siglusRuntimeManifest struct {
	Schema      string
	Fingerprint string
	Files       map[string]string
}

type siglusDetection struct {
	Root      string
	EngineEXE string
	ScenePCKs []string
}

type siglusCopyEntry struct {
	Relative string
	Info     os.FileInfo
	IsDir    bool
}

type siglusCSVFile struct {
	Path    string
	Records [][]string
}

type siglusWorkerResult struct {
	ID         int
	Translated string
	Error      string
}

type siglusWorkerResponse struct {
	Results []siglusWorkerResult
}

type siglusTailBuffer struct {
	mu  sync.Mutex
	buf bytes.Buffer
	max int
}

func (b *siglusTailBuffer) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	n := len(p)
	if b.max <= 0 {
		b.max = 256 * 1024
	}
	if b.buf.Len() < b.max {
		remaining := b.max - b.buf.Len()
		if remaining > len(p) {
			remaining = len(p)
		}
		_, _ = b.buf.Write(p[:remaining])
	}
	return n, nil
}

func (b *siglusTailBuffer) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.String()
}

func siglusRuntimeFiles(pkg *packageReader) ([]string, map[string]string, string, error) {
	if pkg == nil || pkg.files[siglusPackageWorker] == nil ||
		pkg.files[siglusPackageCLI] == nil || pkg.files[siglusPackageLicense] == nil ||
		pkg.files[siglusPackageNotice] == nil {
		return nil, nil, "", errors.New("IA_SIGLUS_MOTOR_NO_INCLUIDO")
	}
	if pkg.files[siglusPackageLiveProbe] == nil || pkg.files[siglusPackageLiveHook] == nil ||
		pkg.files[siglusPackageLiveLicense] == nil {
		return nil, nil, "", errors.New("IA_SIGLUS_LIVE_RUNTIME_NO_INCLUIDO")
	}
	required := []string{
		siglusPackageWorker,
		siglusPackageCLI,
		siglusPackageLiveProbe,
		siglusPackageLiveHook,
		siglusPackageLiveLicense,
		"models/opus_ja_es/model.bin",
		"models/opus_ja_es/config.json",
		"models/opus_ja_es/source.spm",
		"models/opus_ja_es/target.spm",
		"models/opus_ja_es/OPUS_LICENSE.txt",
		"models/opus_en_es/model.bin",
		"models/opus_en_es/config.json",
		"models/opus_en_es/source.spm",
		"models/opus_en_es/target.spm",
		"models/opus_en_es/OPUS_LICENSE.txt",
	}
	for _, name := range required {
		if pkg.files[name] == nil || len(pkg.manifest.Files[name]) != 64 {
			return nil, nil, "", errors.New("IA_SIGLUS_RECURSOS_NEURONALES_INCOMPLETOS")
		}
	}
	names := make([]string, 0, len(pkg.manifest.Files))
	hashes := make(map[string]string)
	for name, digest := range pkg.manifest.Files {
		if name == siglusPackageWorker || name == siglusPackageCLI ||
			name == siglusPackageLiveProbe || name == siglusPackageLiveHook ||
			name == siglusPackageLiveLicense ||
			strings.HasPrefix(name, "models/") {
			if pkg.files[name] == nil || len(digest) != 64 {
				return nil, nil, "", errors.New("IA_SIGLUS_MANIFIESTO_INVALIDO")
			}
			names = append(names, name)
			hashes[name] = digest
		}
	}
	sort.Strings(names)
	var identity strings.Builder
	for _, name := range names {
		identity.WriteString(name)
		identity.WriteByte(0)
		identity.WriteString(hashes[name])
		identity.WriteByte('\n')
	}
	sum := sha256.Sum256([]byte(identity.String()))
	return names, hashes, hex.EncodeToString(sum[:]), nil
}

func siglusRuntimeRelative(name string) string {
	if name == siglusPackageCLI {
		return "siglus-ssu.exe"
	}
	if name == siglusPackageWorker {
		return "IATraductoraSiglus.exe"
	}
	if name == siglusPackageLiveProbe {
		return "SIGLUS-LIVE-PROBE.exe"
	}
	if name == siglusPackageLiveHook {
		return "siglus-live-hook.dll"
	}
	if name == siglusPackageLiveLicense {
		return "MINHOOK-LICENSE.txt"
	}
	return name
}

func siglusVerifyRuntime(root, fingerprint string, expected map[string]string) error {
	marker := filepath.Join(root, "runtime-v1.json")
	if !ordinary(marker) || vxaceCloneCheckAncestors(filepath.Dir(marker)) != nil {
		return errors.New("IA_SIGLUS_RUNTIME_MARCADOR_INVALIDO")
	}
	raw, err := os.ReadFile(marker)
	if err != nil || len(raw) > 128*1024 {
		return errors.New("IA_SIGLUS_RUNTIME_MARCADOR_INVALIDO")
	}
	var manifest siglusRuntimeManifest
	if json.Unmarshal(raw, &manifest) != nil || manifest.Schema != siglusRuntimeSchema ||
		manifest.Fingerprint != fingerprint || len(manifest.Files) != len(expected) {
		return errors.New("IA_SIGLUS_RUNTIME_IDENTIDAD_INVALIDA")
	}
	for name, want := range expected {
		if manifest.Files[name] != want {
			return errors.New("IA_SIGLUS_RUNTIME_IDENTIDAD_INVALIDA")
		}
		filename := filepath.Join(root, "engine", filepath.FromSlash(siglusRuntimeRelative(name)))
		if !ordinary(filename) || vxaceCloneCheckAncestors(filepath.Dir(filename)) != nil {
			return errors.New("IA_SIGLUS_RUNTIME_ARCHIVO_AUSENTE")
		}
		got, err := digestFile(filename)
		if err != nil || got != want {
			return errors.New("IA_SIGLUS_RUNTIME_SHA_INVALIDO")
		}
	}
	return nil
}

func siglusCopyPackageFile(pkg *packageReader, name, destination, want string) error {
	item := pkg.files[name]
	if item == nil {
		return errors.New("IA_SIGLUS_PAQUETE_INCOMPLETO")
	}
	if err := os.MkdirAll(filepath.Dir(destination), 0700); err != nil {
		return errors.New("IA_SIGLUS_RUNTIME_DIRECTORIO_FALLO")
	}
	if vxaceCloneCheckAncestors(filepath.Dir(destination)) != nil {
		return errors.New("IA_SIGLUS_RUNTIME_RUTA_INSEGURA")
	}
	input, err := item.Open()
	if err != nil {
		return errors.New("IA_SIGLUS_PAQUETE_ARCHIVO_NO_LEIBLE")
	}
	defer input.Close()
	output, err := os.OpenFile(destination, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return errors.New("IA_SIGLUS_RUNTIME_ARCHIVO_NO_CREADO")
	}
	hash := sha256.New()
	_, copyErr := io.CopyBuffer(io.MultiWriter(output, hash), io.LimitReader(input, maxArchive+1), make([]byte, 256*1024))
	syncErr := output.Sync()
	closeErr := output.Close()
	if copyErr != nil || syncErr != nil || closeErr != nil || hex.EncodeToString(hash.Sum(nil)) != want {
		_ = os.Remove(destination)
		return errors.New("IA_SIGLUS_RUNTIME_SHA_NO_COINCIDE")
	}
	return nil
}

func siglusEnsureRuntime(pkg *packageReader) (worker, cli string, err error) {
	names, hashes, fingerprint, err := siglusRuntimeFiles(pkg)
	if err != nil {
		return "", "", err
	}
	cache, err := siglusUserCacheDir()
	if err != nil || cache == "" {
		return "", "", errors.New("IA_SIGLUS_RUNTIME_CACHE_NO_DISPONIBLE")
	}
	parent := filepath.Join(cache, "IA Traductora", "Siglus")
	if err = os.MkdirAll(parent, 0700); err != nil || vxaceCloneCheckAncestors(parent) != nil {
		return "", "", errors.New("IA_SIGLUS_RUNTIME_CACHE_NO_SEGURO")
	}
	target := filepath.Join(parent, fingerprint)
	if _, statErr := os.Lstat(target); statErr == nil {
		if err = siglusVerifyRuntime(target, fingerprint, hashes); err != nil {
			return "", "", err
		}
		engine := filepath.Join(target, "engine")
		return filepath.Join(engine, "IATraductoraSiglus.exe"), filepath.Join(engine, "siglus-ssu.exe"), nil
	} else if !os.IsNotExist(statErr) {
		return "", "", errors.New("IA_SIGLUS_RUNTIME_CACHE_NO_INSPECCIONABLE")
	}
	stage, err := os.MkdirTemp(parent, ".siglus-runtime-stage-")
	if err != nil {
		return "", "", errors.New("IA_SIGLUS_RUNTIME_STAGING_NO_DISPONIBLE")
	}
	published := false
	defer func() {
		if !published {
			_ = os.RemoveAll(stage)
		}
	}()
	for _, name := range names {
		relative := filepath.Join("engine", filepath.FromSlash(siglusRuntimeRelative(name)))
		destination := filepath.Join(stage, relative)
		if err = siglusCopyPackageFile(pkg, name, destination, hashes[name]); err != nil {
			return "", "", err
		}
	}
	manifest := siglusRuntimeManifest{Schema: siglusRuntimeSchema, Fingerprint: fingerprint, Files: hashes}
	raw, err := json.MarshalIndent(manifest, "", "  ")
	if err != nil {
		return "", "", errors.New("IA_SIGLUS_RUNTIME_MANIFIESTO_FALLO")
	}
	if err = createNew(filepath.Join(stage, "runtime-v1.json"), append(raw, '\n')); err != nil {
		return "", "", errors.New("IA_SIGLUS_RUNTIME_MANIFIESTO_FALLO")
	}
	if err = siglusVerifyRuntime(stage, fingerprint, hashes); err != nil {
		return "", "", err
	}
	if err = os.Rename(stage, target); err != nil {
		if _, statErr := os.Lstat(target); statErr == nil {
			if verifyErr := siglusVerifyRuntime(target, fingerprint, hashes); verifyErr != nil {
				return "", "", verifyErr
			}
			return filepath.Join(target, "engine", "IATraductoraSiglus.exe"),
				filepath.Join(target, "engine", "siglus-ssu.exe"), nil
		}
		return "", "", errors.New("IA_SIGLUS_RUNTIME_PUBLICACION_FALLO")
	}
	published = true
	engine := filepath.Join(target, "engine")
	return filepath.Join(engine, "IATraductoraSiglus.exe"), filepath.Join(engine, "siglus-ssu.exe"), nil
}

func siglusEnsureLiveRuntime(pkg *packageReader) (
	worker, cli, launcher, hook string, err error,
) {
	worker, cli, err = siglusEnsureRuntime(pkg)
	if err != nil {
		return "", "", "", "", err
	}
	_, hashes, _, err := siglusRuntimeFiles(pkg)
	if err != nil {
		return "", "", "", "", err
	}
	engineDir := filepath.Dir(worker)
	launcher = filepath.Join(engineDir, "SIGLUS-LIVE-PROBE.exe")
	hook = filepath.Join(engineDir, "siglus-live-hook.dll")
	for name, filename := range map[string]string{
		siglusPackageLiveProbe: launcher,
		siglusPackageLiveHook: hook,
	} {
		if !ordinary(filename) || vxaceCloneCheckAncestors(engineDir) != nil {
			return "", "", "", "", errors.New("IA_SIGLUS_LIVE_RUNTIME_ARCHIVO_AUSENTE")
		}
		got, digestErr := digestFile(filename)
		if digestErr != nil || got != hashes[name] {
			return "", "", "", "", errors.New("IA_SIGLUS_LIVE_RUNTIME_SHA_INVALIDO")
		}
	}
	return worker, cli, launcher, hook, nil
}

func siglusDetectEngine(engineEXE string) (siglusDetection, error) {
	var result siglusDetection
	absolute, err := filepath.Abs(engineEXE)
	if err != nil || !ordinary(absolute) || !vxaceCloneOrdinaryPath(absolute) || vxaceCloneCheckAncestors(filepath.Dir(absolute)) != nil {
		return result, errors.New("IA_SIGLUS_ENGINE_EXE_INVALIDO")
	}
	if !strings.HasSuffix(strings.ToLower(filepath.Base(absolute)), ".exe") ||
		!strings.Contains(strings.ToLower(filepath.Base(absolute)), "siglusengine") {
		return result, errors.New("IA_SIGLUS_ENGINE_EXE_NO_RECONOCIDO")
	}
	file, err := os.Open(absolute)
	if err != nil {
		return result, errors.New("IA_SIGLUS_ENGINE_EXE_NO_LEIBLE")
	}
	dos := make([]byte, 64)
	_, readErr := file.ReadAt(dos, 0)
	if readErr != nil || string(dos[:2]) != "MZ" {
		_ = file.Close()
		return result, errors.New("IA_SIGLUS_ENGINE_EXE_NO_PE")
	}
	offset := int64(uint32(dos[60]) | uint32(dos[61])<<8 | uint32(dos[62])<<16 | uint32(dos[63])<<24)
	if offset < 64 || offset > 1024*1024 {
		_ = file.Close()
		return result, errors.New("IA_SIGLUS_ENGINE_EXE_NO_PE")
	}
	pe := make([]byte, 26)
	_, readErr = file.ReadAt(pe, offset)
	_ = file.Close()
	if readErr != nil || string(pe[:4]) != "PE\x00\x00" {
		return result, errors.New("IA_SIGLUS_ENGINE_EXE_NO_PE")
	}
	machine := uint16(pe[4]) | uint16(pe[5])<<8
	optionalMagic := uint16(pe[24]) | uint16(pe[25])<<8
	if machine != 0x014c || optionalMagic != 0x010b {
		return result, errors.New("IA_SIGLUS_ENGINE_ARQUITECTURA_NO_COMPATIBLE")
	}
	root := filepath.Dir(absolute)
	entries, err := os.ReadDir(root)
	if err != nil {
		return result, errors.New("IA_SIGLUS_GAME_ROOT_NO_LEIBLE")
	}
	scenes := make([]string, 0, 2)
	for _, entry := range entries {
		name := strings.ToLower(entry.Name())
		if !strings.HasPrefix(name, "scene") || !strings.HasSuffix(name, ".pck") {
			continue
		}
		scene := filepath.Join(root, entry.Name())
		if !ordinary(scene) || !vxaceCloneOrdinaryPath(scene) ||
			vxaceCloneCheckAncestors(filepath.Dir(scene)) != nil {
			return result, errors.New("IA_SIGLUS_SCENE_PCK_INVALIDO")
		}
		info, statErr := os.Stat(scene)
		if statErr != nil || info.Size() < 64 || info.Size() > 4*1024*1024*1024 {
			return result, errors.New("IA_SIGLUS_SCENE_PCK_TAMANO_INVALIDO")
		}
		scenes = append(scenes, scene)
	}
	if len(scenes) == 0 {
		gameexe := filepath.Join(root, "GameexeEN.dat")
		if !ordinary(gameexe) {
			gameexe = filepath.Join(root, "Gameexe.dat")
		}
		hasGameexe := ordinary(gameexe) && vxaceCloneOrdinaryPath(gameexe)
		hasResourceOverlay := false
		for _, name := range []string{"g00", "mov"} {
			candidate := filepath.Join(root, name)
			info, statErr := os.Lstat(candidate)
			if statErr == nil && info.IsDir() && info.Mode()&os.ModeSymlink == 0 {
				hasResourceOverlay = true
				break
			}
		}
		if hasGameexe && hasResourceOverlay {
			return result, errors.New("IA_SIGLUS_OVERLAY_REQUIRES_BASE_GAME")
		}
		return result, errors.New("IA_SIGLUS_SCENE_PCK_NO_ENCONTRADO")
	}
	sort.Slice(scenes, func(i, j int) bool {
		return strings.ToLower(filepath.Base(scenes[i])) < strings.ToLower(filepath.Base(scenes[j]))
	})
	result = siglusDetection{Root: root, EngineEXE: absolute, ScenePCKs: scenes}
	return result, nil
}

func siglusPlanGameCopy(root string, pkg *packageReader) ([]siglusCopyEntry, uint64, error) {
	if vxaceCloneCheckAncestors(root) != nil {
		return nil, 0, errors.New("IA_SIGLUS_ORIGEN_RUTA_INSEGURA")
	}
	skipSidecar := iaCheckEngine(filepath.Join(root, brandFolder), pkg) == nil
	entries := make([]siglusCopyEntry, 0, 1024)
	seen := make(map[string]struct{})
	var total uint64
	err := filepath.WalkDir(root, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return errors.New("IA_SIGLUS_ORIGEN_NO_ENUMERABLE")
		}
		if path == root {
			return nil
		}
		relative, err := filepath.Rel(root, path)
		if err != nil || filepath.IsAbs(relative) || relative == "." ||
			relative == ".." || strings.HasPrefix(relative, ".."+string(filepath.Separator)) {
			return errors.New("IA_SIGLUS_ORIGEN_RUTA_INVALIDA")
		}
		if skipSidecar && strings.EqualFold(relative, brandFolder) {
			return filepath.SkipDir
		}
		info, err := os.Lstat(path)
		if err != nil || info.Mode()&os.ModeSymlink != 0 || !vxaceCloneOrdinaryPath(path) {
			return errors.New("IA_SIGLUS_ORIGEN_ENLACE_NO_ADMITIDO")
		}
		isDir := info.IsDir()
		if isDir {
			if vxaceCloneCheckAncestors(path) != nil {
				return errors.New("IA_SIGLUS_ORIGEN_RUTA_INSEGURA")
			}
		} else if !info.Mode().IsRegular() || vxaceCloneCheckAncestors(filepath.Dir(path)) != nil {
			return errors.New("IA_SIGLUS_ORIGEN_ARCHIVO_NO_REGULAR")
		}
		key := strings.ToLower(filepath.ToSlash(relative))
		if _, exists := seen[key]; exists {
			return errors.New("IA_SIGLUS_ORIGEN_RUTA_DUPLICADA")
		}
		seen[key] = struct{}{}
		entries = append(entries, siglusCopyEntry{Relative: relative, Info: info, IsDir: isDir})
		if !isDir {
			if info.Size() < 0 {
				return errors.New("IA_SIGLUS_ORIGEN_TAMANO_INVALIDO")
			}
			total += uint64(info.Size())
			if total > vxaceCloneMaxBytes {
				return errors.New("IA_SIGLUS_COPIA_TAMANO_EXCESIVO")
			}
		}
		if len(entries) > vxaceCloneMaxFiles {
			return errors.New("IA_SIGLUS_COPIA_DEMASIADOS_ARCHIVOS")
		}
		return nil
	})
	if err != nil {
		return nil, 0, err
	}
	sort.Slice(entries, func(i, j int) bool {
		di := strings.Count(entries[i].Relative, string(filepath.Separator))
		dj := strings.Count(entries[j].Relative, string(filepath.Separator))
		if di != dj {
			return di < dj
		}
		return strings.ToLower(entries[i].Relative) < strings.ToLower(entries[j].Relative)
	})
	return entries, total, nil
}

func siglusCopyGameTree(source, destination string, entries []siglusCopyEntry, progress func(string)) error {
	for index, entry := range entries {
		from := filepath.Join(source, entry.Relative)
		to := filepath.Join(destination, entry.Relative)
		current, err := os.Lstat(from)
		if err != nil || !os.SameFile(current, entry.Info) || !vxaceCloneOrdinaryPath(from) {
			return errors.New("IA_SIGLUS_ORIGEN_CAMBIO_DURANTE_COPIA")
		}
		if entry.IsDir {
			if err = os.Mkdir(to, 0700); err != nil {
				return errors.New("IA_SIGLUS_COPIA_DIRECTORIO_FALLO")
			}
		} else {
			if err = vxaceCloneFile(from, to); err != nil {
				return errors.New("IA_SIGLUS_COPIA_ARCHIVO_FALLO")
			}
			after, statErr := os.Lstat(from)
			if statErr != nil || !os.SameFile(after, entry.Info) ||
				after.Size() != entry.Info.Size() || !after.ModTime().Equal(entry.Info.ModTime()) {
				return errors.New("IA_SIGLUS_ORIGEN_CAMBIO_DURANTE_COPIA")
			}
		}
		if progress != nil && (index == len(entries)-1 || index%200 == 0) {
			progress(fmt.Sprintf("Copiando juego de prueba: %d/%d archivos y carpetas.", index+1, len(entries)))
		}
	}
	return nil
}

func siglusRunTool(ctx context.Context, cli, workDir string, args ...string) (string, error) {
	command := exec.CommandContext(ctx, cli, args...)
	siglusConfigureCommand(command)
	command.Dir = workDir
	command.Env = append(os.Environ(), "PYTHONUTF8=1", "PYTHONIOENCODING=utf-8")
	var output siglusTailBuffer
	command.Stdout = &output
	command.Stderr = &output
	if err := command.Run(); err != nil {
		line := strings.TrimSpace(output.String())
		if len(line) > 180 {
			line = line[len(line)-180:]
		}
		if line == "" {
			return output.String(), errors.New("IA_SIGLUS_TOOL_FALLO")
		}
		return output.String(), fmt.Errorf("IA_SIGLUS_TOOL_FALLO: %s", line)
	}
	return output.String(), nil
}

func siglusFindExtractDir(parent string) (string, error) {
	entries, err := os.ReadDir(parent)
	if err != nil {
		return "", errors.New("IA_SIGLUS_EXTRACCION_NO_CREADA")
	}
	var found string
	for _, entry := range entries {
		if !entry.IsDir() || !strings.HasPrefix(entry.Name(), "output_") {
			continue
		}
		if found != "" {
			return "", errors.New("IA_SIGLUS_EXTRACCION_AMBIGUA")
		}
		found = filepath.Join(parent, entry.Name())
	}
	if found == "" || vxaceCloneCheckAncestors(found) != nil {
		return "", errors.New("IA_SIGLUS_EXTRACCION_NO_CREADA")
	}
	return found, nil
}

func siglusFindMapPaths(root string) ([]string, error) {
	paths := make([]string, 0)
	err := filepath.WalkDir(root, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return errors.New("IA_SIGLUS_MAPAS_NO_ENUMERABLES")
		}
		if entry.IsDir() || !strings.HasSuffix(strings.ToLower(entry.Name()), ".dat.csv") {
			return nil
		}
		info, statErr := os.Lstat(path)
		if statErr != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 {
			return errors.New("IA_SIGLUS_MAPA_NO_REGULAR")
		}
		paths = append(paths, path)
		return nil
	})
	if err != nil {
		return nil, err
	}
	sort.Slice(paths, func(i, j int) bool { return strings.ToLower(paths[i]) < strings.ToLower(paths[j]) })
	return paths, nil
}

func siglusReadCSV(filename string) ([][]string, error) {
	raw, err := os.ReadFile(filename)
	if err != nil || len(raw) > 64*1024*1024 {
		return nil, errors.New("IA_SIGLUS_MAPA_NO_LEIBLE")
	}
	if len(raw) >= 3 && bytes.Equal(raw[:3], []byte{0xEF, 0xBB, 0xBF}) {
		raw = raw[3:]
	}
	reader := csv.NewReader(bytes.NewReader(raw))
	reader.FieldsPerRecord = 4
	records, err := reader.ReadAll()
	if err != nil || len(records) == 0 || len(records[0]) != 4 {
		return nil, errors.New("IA_SIGLUS_MAPA_CSV_INVALIDO")
	}
	for i, expected := range []string{"index", "kind", "original", "replacement"} {
		if records[0][i] != expected {
			return nil, errors.New("IA_SIGLUS_MAPA_CABECERA_INVALIDA")
		}
	}
	return records, nil
}

func siglusWriteCSV(filename string, records [][]string) error {
	var buffer bytes.Buffer
	buffer.Write([]byte{0xEF, 0xBB, 0xBF})
	writer := csv.NewWriter(&buffer)
	writer.UseCRLF = true
	if err := writer.WriteAll(records); err != nil {
		return errors.New("IA_SIGLUS_MAPA_CSV_ESCRITURA_FALLO")
	}
	if err := os.WriteFile(filename, buffer.Bytes(), 0600); err != nil {
		return errors.New("IA_SIGLUS_MAPA_CSV_ESCRITURA_FALLO")
	}
	return nil
}

func siglusCSVUnescape(input string) (string, bool) {
	var output strings.Builder
	for i := 0; i < len(input); {
		if input[i] != '\\' {
			output.WriteByte(input[i])
			i++
			continue
		}
		if i+1 >= len(input) {
			output.WriteByte('\\')
			i++
			continue
		}
		switch input[i+1] {
		case 'n':
			output.WriteByte('\n')
			i += 2
		case 'r':
			output.WriteByte('\r')
			i += 2
		case 't':
			output.WriteByte('\t')
			i += 2
		case '\\':
			output.WriteByte('\\')
			i += 2
		case 'u':
			if i+6 > len(input) {
				output.WriteString(input[i:])
				i = len(input)
				continue
			}
			value, err := strconv.ParseUint(input[i+2:i+6], 16, 16)
			if err != nil {
				output.WriteString(input[i : i+2])
				i += 2
				continue
			}
			r := rune(value)
			if r >= 0xD800 && r <= 0xDBFF {
				if i+12 > len(input) || input[i+6] != '\\' || input[i+7] != 'u' {
					return "", false
				}
				low, lowErr := strconv.ParseUint(input[i+8:i+12], 16, 16)
				if lowErr != nil || low < 0xDC00 || low > 0xDFFF {
					return "", false
				}
				output.WriteRune(utf16.DecodeRune(r, rune(low)))
				i += 12
			} else if r >= 0xDC00 && r <= 0xDFFF {
				return "", false
			} else {
				output.WriteRune(r)
				i += 6
			}
		default:
			output.WriteByte('\\')
			output.WriteByte(input[i+1])
			i += 2
		}
	}
	return output.String(), true
}

func siglusCSVEscape(input string) string {
	input = strings.ReplaceAll(input, "\\", "\\\\")
	input = strings.ReplaceAll(input, "\r", "\\r")
	input = strings.ReplaceAll(input, "\n", "\\n")
	input = strings.ReplaceAll(input, "\t", "\\t")
	return input
}

func siglusContainsTranslatableText(input string) bool {
	for _, r := range input {
		if unicode.In(r, unicode.Han, unicode.Hiragana, unicode.Katakana) ||
			(r >= 0xFF66 && r <= 0xFF9F) ||
			(r >= 'A' && r <= 'Z') || (r >= 'a' && r <= 'z') {
			return true
		}
	}
	return false
}

// siglusMapRecordText admits all three documented string kinds:
// 1 = dialogue, 2 = speaker name, 3 = other text (choices and UI labels).
// It keeps already translated rows untouched and rejects malformed/oversized
// entries before they can enter the OPUS batch.
func siglusMapRecordText(row []string) (original string, eligible bool, tooLong bool) {
	if len(row) < 4 {
		return "", false, false
	}
	kind := strings.TrimSpace(row[1])
	if (kind != "1" && kind != "2" && kind != "3") || row[2] != row[3] {
		return "", false, false
	}
	original, ok := siglusCSVUnescape(row[2])
	if !ok || !utf8.ValidString(original) || !siglusContainsTranslatableText(original) {
		return "", false, false
	}
	if utf8.RuneCountInString(original) > 100000 {
		return "", false, true
	}
	return original, true, false
}

func siglusTranslateMaps(ctx context.Context, worker, cacheRoot, extracted string, progress func(string)) (int, int, error) {
	paths, err := siglusFindMapPaths(extracted)
	if err != nil {
		return 0, 0, err
	}
	if len(paths) == 0 {
		return 0, 0, nil
	}
	command := exec.CommandContext(ctx, worker, "--siglus-batch", "--siglus-cache-root", cacheRoot)
	siglusConfigureCommand(command)
	command.Dir = cacheRoot
	command.Env = append(os.Environ(), "OMP_WAIT_POLICY=PASSIVE", "PYTHONUTF8=1", "PYTHONIOENCODING=utf-8")
	stdin, err := command.StdinPipe()
	if err != nil {
		return 0, 0, errors.New("IA_SIGLUS_WORKER_STDIN_FALLO")
	}
	stdout, err := command.StdoutPipe()
	if err != nil {
		return 0, 0, errors.New("IA_SIGLUS_WORKER_STDOUT_FALLO")
	}
	stderr, err := command.StderrPipe()
	if err != nil {
		return 0, 0, errors.New("IA_SIGLUS_WORKER_STDERR_FALLO")
	}
	if err = command.Start(); err != nil {
		return 0, 0, errors.New("IA_SIGLUS_WORKER_NO_INICIA")
	}
	var stderrOutput siglusTailBuffer
	stderrDone := make(chan struct{})
	go func() {
		_, _ = io.Copy(&stderrOutput, stderr)
		close(stderrDone)
	}()
	encoder := json.NewEncoder(stdin)
	decoder := json.NewDecoder(stdout)

	type mapFileState struct {
		filename   string
		records    [][]string
		translated int
	}
	type textRef struct {
		fileIndex int
		row       int
		id        int
		kind      int
		text      string
	}
	files := make([]mapFileState, 0, len(paths))
	refs := make([]textRef, 0)
	translated, rejected, nextID, eligibleTotal := 0, 0, 0, 0
	stopped := false
	stopWorker := func(kill bool) {
		if stopped {
			return
		}
		stopped = true
		if kill && command.Process != nil {
			_ = command.Process.Kill()
		}
		_ = stdin.Close()
		_ = command.Wait()
		<-stderrDone
	}

	// Read every extracted scene before sending anything to OPUS. Sort all
	// type-3 UI labels and choices ahead of names and dialogue across the
	// complete Scene*.pck set, not just within the first file encountered.
	for _, filename := range paths {
		records, readErr := siglusReadCSV(filename)
		if readErr != nil {
			stopWorker(true)
			return translated, rejected, readErr
		}
		fileIndex := len(files)
		files = append(files, mapFileState{filename: filename, records: records})
		for rowIndex := 1; rowIndex < len(records); rowIndex++ {
			row := records[rowIndex]
			original, eligible, tooLong := siglusMapRecordText(row)
			if tooLong {
				rejected++
				continue
			}
			if !eligible {
				continue
			}
			kind, _ := strconv.Atoi(strings.TrimSpace(row[1]))
			eligibleTotal++
			refs = append(refs, textRef{
				fileIndex: fileIndex,
				row: rowIndex,
				id: nextID,
				kind: kind,
				text: original,
			})
			nextID++
		}
	}
	sort.SliceStable(refs, func(i, j int) bool {
		priority := func(kind int) int {
			switch kind {
			case 3:
				return 0
			case 2:
				return 1
			default:
				return 2
			}
		}
		pi, pj := priority(refs[i].kind), priority(refs[j].kind)
		if pi != pj {
			return pi < pj
		}
		if refs[i].fileIndex != refs[j].fileIndex {
			return refs[i].fileIndex < refs[j].fileIndex
		}
		return refs[i].row < refs[j].row
	})

	for start := 0; start < len(refs); start += 6 {
		if ctx.Err() != nil {
			stopWorker(true)
			return translated, rejected, ctx.Err()
		}
		end := start + 6
		if end > len(refs) {
			end = len(refs)
		}
		batch := make([]map[string]interface{}, 0, end-start)
		for _, item := range refs[start:end] {
			batch = append(batch, map[string]interface{}{"id": item.id, "text": item.text})
		}
		if err = encoder.Encode(map[string]interface{}{"items": batch}); err != nil {
			stopWorker(true)
			return translated, rejected, errors.New("IA_SIGLUS_WORKER_SOLICITUD_FALLO")
		}
		var response siglusWorkerResponse
		if err = decoder.Decode(&response); err != nil || len(response.Results) != len(batch) {
			stopWorker(true)
			return translated, rejected, errors.New("IA_SIGLUS_WORKER_RESPUESTA_INVALIDA")
		}
		for index, result := range response.Results {
			item := refs[start+index]
			if result.ID != item.id || result.Error != "" || result.Translated == "" ||
				!utf8.ValidString(result.Translated) {
				rejected++
				continue
			}
			files[item.fileIndex].records[item.row][3] = siglusCSVEscape(result.Translated)
			files[item.fileIndex].translated++
			translated++
		}
		if progress != nil {
			kindLabel := "diálogos"
			if refs[start].kind == 3 {
				kindLabel = "opciones y etiquetas de interfaz"
			} else if refs[start].kind == 2 {
				kindLabel = "nombres"
			}
			progress(fmt.Sprintf("IA japonesa/inglesa: %s; lote %d/%d; %d textos traducidos y %d rechazados.",
				kindLabel, start/6+1, (len(refs)+5)/6, translated, rejected))
		}
	}
	stopWorker(false)
	if command.ProcessState == nil || command.ProcessState.ExitCode() != 0 {
		detail := strings.TrimSpace(stderrOutput.String())
		if detail != "" {
			return translated, rejected, fmt.Errorf("IA_SIGLUS_WORKER_FALLO: %s", detail)
		}
		return translated, rejected, errors.New("IA_SIGLUS_WORKER_FALLO")
	}
	if translated == 0 && eligibleTotal > 0 {
		return 0, rejected, errors.New("IA_SIGLUS_NINGUNA_TRADUCCION_VALIDADA")
	}
	for _, file := range files {
		if file.translated > 0 {
			if writeErr := siglusWriteCSV(file.filename, file.records); writeErr != nil {
				return translated, rejected, writeErr
			}
		}
	}
	return translated, rejected, nil
}

func siglusCountDatFiles(root string) (int, error) {
	count := 0
	err := filepath.WalkDir(root, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return errors.New("IA_SIGLUS_DAT_ENUMERACION_FALLO")
		}
		if entry.IsDir() {
			return nil
		}
		if strings.EqualFold(filepath.Ext(entry.Name()), ".dat") {
			info, statErr := os.Lstat(path)
			if statErr != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 {
				return errors.New("IA_SIGLUS_DAT_ARCHIVO_INVALIDO")
			}
			count++
		}
		return nil
	})
	return count, err
}
func siglusFindOutputPCK(directory, filename string) (string, error) {
	candidate := filepath.Join(directory, filename)
	if !ordinary(candidate) || !vxaceCloneOrdinaryPath(candidate) {
		return "", errors.New("IA_SIGLUS_SCENE_RECOMPILADA_NO_ENCONTRADA")
	}
	info, err := os.Stat(candidate)
	if err != nil || info.Size() < 64 || info.Size() > 4*1024*1024*1024 {
		return "", errors.New("IA_SIGLUS_SCENE_RECOMPILADA_INVALIDA")
	}
	return candidate, nil
}

func siglusPublishScene(source, destination string) error {
	backup := destination + ".siglus-original"
	if _, err := os.Lstat(backup); err == nil {
		return errors.New("IA_SIGLUS_RESPALDO_YA_EXISTE")
	} else if !os.IsNotExist(err) {
		return errors.New("IA_SIGLUS_RESPALDO_NO_INSPECCIONABLE")
	}
	if err := os.Rename(destination, backup); err != nil {
		return errors.New("IA_SIGLUS_RESPALDO_NO_CREADO")
	}
	if err := os.Rename(source, destination); err != nil {
		_ = os.Rename(backup, destination)
		return errors.New("IA_SIGLUS_SCENE_PUBLICACION_FALLO")
	}
	return nil
}

func siglusUniqueDestination(root string) (string, error) {
	parent := filepath.Dir(root)
	base := filepath.Base(root) + "-Siglus-ES-Beta"
	for index := 1; index <= 100; index++ {
		name := base
		if index > 1 {
			name += "-" + strconv.Itoa(index)
		}
		candidate := filepath.Join(parent, name)
		if _, err := os.Lstat(candidate); os.IsNotExist(err) {
			return candidate, nil
		} else if err != nil {
			return "", errors.New("IA_SIGLUS_DESTINO_NO_INSPECCIONABLE")
		}
	}
	return "", errors.New("IA_SIGLUS_DESTINO_SIN_NOMBRE_DISPONIBLE")
}

func siglusCacheRoot(detection siglusDetection) (string, error) {
	cache, err := siglusUserCacheDir()
	if err != nil || cache == "" {
		return "", errors.New("IA_SIGLUS_CACHE_NO_DISPONIBLE")
	}
	identity := sha256.New()
	engineSHA, err := digestFile(detection.EngineEXE)
	if err != nil {
		return "", errors.New("IA_SIGLUS_CACHE_ENGINE_SHA_FALLO")
	}
	identity.Write([]byte(strings.ToLower(filepath.Base(detection.EngineEXE))))
	identity.Write([]byte{0})
	identity.Write([]byte(engineSHA))
	for _, scene := range detection.ScenePCKs {
		sceneSHA, hashErr := digestFile(scene)
		if hashErr != nil {
			return "", errors.New("IA_SIGLUS_CACHE_SCENE_SHA_FALLO")
		}
		identity.Write([]byte{0})
		identity.Write([]byte(strings.ToLower(filepath.Base(scene))))
		identity.Write([]byte{0})
		identity.Write([]byte(sceneSHA))
	}
	key := hex.EncodeToString(identity.Sum(nil))
	root := filepath.Join(cache, "IA Traductora", "SiglusBeta", key)
	if err = os.MkdirAll(root, 0700); err != nil || vxaceCloneCheckAncestors(root) != nil {
		return "", errors.New("IA_SIGLUS_CACHE_NO_SEGURO")
	}
	return root, nil
}

func siglusReadDetectedProfile(report string) (int, error) {
	raw, err := os.ReadFile(report)
	if err != nil || len(raw) > 2*1024*1024 {
		return 0, errors.New("IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE")
	}
	var result struct {
		Results []struct {
			Status  string `json:"status"`
			Profile *int   `json:"profile"`
		} `json:"results"`
	}
	if json.Unmarshal(raw, &result) != nil || len(result.Results) != 1 {
		return 0, errors.New("IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE")
	}
	row := result.Results[0]
	if row.Profile == nil || (row.Status != "EXACT" && row.Status != "PAYLOAD_SAME") ||
		*row.Profile < 0 || *row.Profile > 11 {
		return 0, errors.New("IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE")
	}
	return *row.Profile, nil
}

func siglusDetectProfile(ctx context.Context, cli, workDir, scenePCK string) (int, error) {
	base := "profile-" + filepath.Base(scenePCK)
	probes := []struct {
		name string
		args []string
	}{
		{
			name: base + "-p0.json",
			args: []string{"--const-profile", "0", "test"},
		},
		{
			name: base + "-auto.json",
			args: []string{"test"},
		},
	}
	for _, probe := range probes {
		if ctx.Err() != nil {
			return 0, ctx.Err()
		}
		report := filepath.Join(workDir, probe.name)
		args := append([]string{}, probe.args...)
		args = append(args, "--report-json", report, scenePCK)
		if _, runErr := siglusRunTool(ctx, cli, workDir, args...); runErr != nil {
			if ctx.Err() != nil {
				return 0, ctx.Err()
			}
			continue
		}
		if profile, reportErr := siglusReadDetectedProfile(report); reportErr == nil {
			return profile, nil
		}
	}
	if ctx.Err() != nil {
		return 0, ctx.Err()
	}
	return 0, errors.New("IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE")
}

func siglusTranslateGame(engineEXE string, profile int, pkg *packageReader, progress func(string)) (string, int, int, error) {
	if profile < -1 || profile > 11 {
		return "", 0, 0, errors.New("IA_SIGLUS_PERFIL_INVALIDO")
	}
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return "", 0, 0, err
	}
	worker, cli, err := siglusEnsureRuntime(pkg)
	if err != nil {
		return "", 0, 0, err
	}
	cacheRoot, err := siglusCacheRoot(detection)
	if err != nil {
		return "", 0, 0, err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 6*time.Hour)
	defer cancel()
	version, err := siglusRunTool(ctx, cli, detection.Root, "--version")
	if err != nil || !strings.Contains(version, siglusRuntimeVersion) {
		return "", 0, 0, errors.New("IA_SIGLUS_VERSION_TOOL_INVALIDA")
	}
	entries, total, err := siglusPlanGameCopy(detection.Root, pkg)
	if err != nil {
		return "", 0, 0, err
	}
	var sceneBytes uint64
	for _, scene := range detection.ScenePCKs {
		info, statErr := os.Stat(scene)
		if statErr != nil || info.Size() < 64 {
			return "", 0, 0, errors.New("IA_SIGLUS_SCENE_PCK_TAMANO_INVALIDO")
		}
		sceneBytes += uint64(info.Size())
	}
	parent := filepath.Dir(detection.Root)
	if err = vxaceCheckDiskSpace(parent, total+8*sceneBytes+512*1024*1024); err != nil {
		return "", 0, 0, errors.New("IA_SIGLUS_ESPACIO_DISCO_INSUFICIENTE")
	}
	final, err := siglusUniqueDestination(detection.Root)
	if err != nil {
		return "", 0, 0, err
	}
	stage, err := os.MkdirTemp(parent, ".siglus-beta-stage-")
	if err != nil {
		return "", 0, 0, errors.New("IA_SIGLUS_STAGING_NO_DISPONIBLE")
	}
	published := false
	defer func() {
		if !published {
			_ = os.RemoveAll(stage)
		}
	}()
	if progress != nil {
		progress("Creando una copia aislada del juego. El original no se modifica.")
	}
	originalHashes := make(map[string]string, len(detection.ScenePCKs))
	for _, scene := range detection.ScenePCKs {
		hash, hashErr := digestFile(scene)
		if hashErr != nil {
			return "", 0, 0, errors.New("IA_SIGLUS_SCENE_ORIGINAL_SHA_NO_LEIBLE")
		}
		originalHashes[scene] = hash
	}
	if err = siglusCopyGameTree(detection.Root, stage, entries, progress); err != nil {
		return "", 0, 0, err
	}
	engineCopy := filepath.Join(stage, filepath.Base(detection.EngineEXE))
	for _, scene := range detection.ScenePCKs {
		copyPath := filepath.Join(stage, filepath.Base(scene))
		copiedSHA, hashErr := digestFile(copyPath)
		if hashErr != nil || copiedSHA != originalHashes[scene] {
			return "", 0, 0, errors.New("IA_SIGLUS_COPIA_SCENE_SHA_NO_COINCIDE")
		}
	}
	work, err := os.MkdirTemp(stage, siglusWorkPrefix)
	if err != nil {
		return "", 0, 0, errors.New("IA_SIGLUS_WORK_NO_DISPONIBLE")
	}
	defer os.RemoveAll(work)

	selectedProfile := profile
	if selectedProfile == -1 {
		for _, scene := range detection.ScenePCKs {
			if progress != nil {
				progress("Detectando el perfil del motor en " + filepath.Base(scene) + ".")
			}
			detected, detectErr := siglusDetectProfile(ctx, cli, work, filepath.Join(stage, filepath.Base(scene)))
			if detectErr != nil {
				continue
			}
			if selectedProfile == -1 {
				selectedProfile = detected
			} else if selectedProfile != detected {
				return "", 0, 0, errors.New("IA_SIGLUS_PERFILES_DE_ESCENA_INCOMPATIBLES")
			}
		}
		if selectedProfile == -1 {
			return "", 0, 0, errors.New("IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE")
		}
	}
	profileArg := strconv.Itoa(selectedProfile)
	translatedTotal, rejectedTotal := 0, 0
	report := strings.Builder{}
	report.WriteString("Siglus experimental beta\n")
	report.WriteString("Tool: siglus-ssu " + siglusRuntimeVersion + "\n")
	report.WriteString("Profile: " + profileArg + "\n")
	report.WriteString("Translation: Japanese -> Spanish; English -> Spanish\n")
	report.WriteString("Per-entry limit: 100000 characters; 160-character model chunks; no whole-game text cap.\n")

	for sceneIndex, sourceScene := range detection.ScenePCKs {
		sceneName := filepath.Base(sourceScene)
		sceneCopy := filepath.Join(stage, sceneName)
		if progress != nil {
			progress(fmt.Sprintf("Procesando paquete %d/%d: %s.", sceneIndex+1, len(detection.ScenePCKs), sceneName))
		}
		extractParent := filepath.Join(work, fmt.Sprintf("extract-%02d", sceneIndex+1))
		if err = os.Mkdir(extractParent, 0700); err != nil {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_EXTRACCION_NO_DISPONIBLE")
		}
		if _, err = siglusRunTool(ctx, cli, work, "-x", sceneCopy, extractParent, "--angou", engineCopy); err != nil {
			return "", translatedTotal, rejectedTotal, err
		}
		extracted, extractErr := siglusFindExtractDir(extractParent)
		if extractErr != nil {
			return "", translatedTotal, rejectedTotal, extractErr
		}
		originalDatCount, countErr := siglusCountDatFiles(extracted)
		if countErr != nil || originalDatCount == 0 {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_ESCENAS_DAT_NO_ENCONTRADAS")
		}
		if progress != nil {
			progress("Exportando mapas de diálogos y nombres en " + sceneName + ".")
		}
		if _, err = siglusRunTool(ctx, cli, work, "--const-profile", profileArg, "-m", extracted, "--angou", engineCopy); err != nil {
			return "", translatedTotal, rejectedTotal, err
		}
		translated, rejected, translateErr := siglusTranslateMaps(ctx, worker, cacheRoot, extracted, progress)
		translatedTotal += translated
		rejectedTotal += rejected
		if translateErr != nil {
			return "", translatedTotal, rejectedTotal, translateErr
		}
		if progress != nil {
			progress("Aplicando traducciones validadas a " + sceneName + ".")
		}
		if _, err = siglusRunTool(ctx, cli, work, "--const-profile", profileArg, "-m", "--apply", extracted, "--angou", engineCopy); err != nil {
			return "", translatedTotal, rejectedTotal, err
		}
		// --dat-repack discovers exe_el from an immediate SiglusEngine*.exe.
		// The executable is copied into this disposable extraction directory;
		// it is never written to the source game.
		engineForRepack := filepath.Join(extracted, filepath.Base(engineCopy))
		if err = vxaceCloneFile(engineCopy, engineForRepack); err != nil {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_ENGINE_KEY_COPY_FAIL")
		}
		repacked := filepath.Join(work, fmt.Sprintf("repacked-%02d", sceneIndex+1))
		if err = os.Mkdir(repacked, 0700); err != nil {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_RECOMPILACION_NO_DISPONIBLE")
		}
		newPCK := filepath.Join(repacked, sceneName)
		if progress != nil {
			progress("Recompilando " + sceneName + " con sus DAT originales y traducciones.")
		}
		if _, err = siglusRunTool(ctx, cli, work, "--const-profile", profileArg, "-c", "--dat-repack", extracted, newPCK); err != nil {
			return "", translatedTotal, rejectedTotal, err
		}
		newPCK, err = siglusFindOutputPCK(repacked, sceneName)
		if err != nil {
			return "", translatedTotal, rejectedTotal, err
		}
		if _, err = siglusRunTool(ctx, cli, work, "-a", newPCK, "--angou", engineCopy); err != nil {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_RECOMPILACION_NO_VERIFICADA")
		}
		verifyParent := filepath.Join(work, fmt.Sprintf("verify-%02d", sceneIndex+1))
		if err = os.Mkdir(verifyParent, 0700); err != nil {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_VERIFICACION_NO_DISPONIBLE")
		}
		if _, err = siglusRunTool(ctx, cli, work, "-x", newPCK, verifyParent, "--angou", engineCopy); err != nil {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_REEXTRACCION_FALLO")
		}
		verifyExtract, verifyErr := siglusFindExtractDir(verifyParent)
		if verifyErr != nil {
			return "", translatedTotal, rejectedTotal, verifyErr
		}
		verifyDatCount, verifyCountErr := siglusCountDatFiles(verifyExtract)
		if verifyCountErr != nil || verifyDatCount != originalDatCount {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_REEXTRACCION_DAT_NO_COINCIDE")
		}
		if err = siglusPublishScene(newPCK, sceneCopy); err != nil {
			return "", translatedTotal, rejectedTotal, err
		}
		translatedSHA, hashErr := digestFile(sceneCopy)
		if hashErr != nil {
			return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_SCENE_FINAL_SHA_FALLO")
		}
		fmt.Fprintf(&report, "%s: DAT=%d translated=%d rejected=%d original_sha256=%s translated_sha256=%s\n",
			sceneName, originalDatCount, translated, rejected, originalHashes[sourceScene], translatedSHA)
	}
	if translatedTotal == 0 {
		return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_NINGUNA_TRADUCCION_VALIDADA")
	}
	report.WriteString(fmt.Sprintf("Translated strings: %d\nRejected strings: %d\n", translatedTotal, rejectedTotal))
	report.WriteString("Original game files were not modified.\n")
	report.WriteString("Translation memory is stored outside the game in the user cache.\n")

	// Keep extraction maps and temporary engine workspaces out of the published copy.
	if err = os.RemoveAll(work); err != nil {
		return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_WORK_NO_ELIMINADO")
	}
	if err = createNew(filepath.Join(stage, siglusBetaInfoFilename), []byte(report.String())); err != nil {
		return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_INFORME_NO_CREADO")
	}
	if _, err = os.Lstat(final); err == nil {
		return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_DESTINO_APARECIO")
	}
	if err = os.Rename(stage, final); err != nil {
		return "", translatedTotal, rejectedTotal, errors.New("IA_SIGLUS_COPIA_FINAL_NO_PUBLICADA")
	}
	published = true
	return final, translatedTotal, rejectedTotal, nil
}
