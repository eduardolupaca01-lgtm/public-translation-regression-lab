package main

import (
	"archive/zip"
	"bytes"
	"encoding/json"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"path"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const (
	visualNovelBridgeRelative = "data/IATraductora/visual_novel_live.js"
	visualNovelReceiptName = ".ia-visual-novel-install-v1"
	visualNovelBackupRelative = "IA Traductora/.local/VisualNovel/backup/index.html.original"
	visualNovelLegacyBackupRelative = "IA Traductora Visual Novel/index.html.original"
	visualNovelScriptTag = "<script src=\"data/IATraductora/visual_novel_live.js\"></script>"
)

type visualNovelInstallReceipt struct {
	OriginalSHA256 string
	InstalledSHA256 string
	BackupPath string
	ContentRoot string
	GameEXE string
	LauncherSHA256 string
	EngineFiles map[string]string
}

func visualNovelContentRoot(gameRoot, relative string) (string, error) {
	root, err := filepath.Abs(gameRoot)
	if err != nil { return "", errors.New("IA_VISUAL_NOVEL_ROOT_INVALID") }
	if relative == "" || relative == "." { return root, nil }
	return visualNovelResolveUnderRoot(root, filepath.FromSlash(relative))
}

func visualNovelContentRelative(gameRoot, contentRoot string) (string, error) {
	root, err := filepath.Abs(gameRoot)
	if err != nil { return "", errors.New("IA_VISUAL_NOVEL_ROOT_INVALID") }
	content, err := filepath.Abs(contentRoot)
	if err != nil { return "", errors.New("IA_VISUAL_NOVEL_CONTENT_ROOT_INVALID") }
	rel, err := filepath.Rel(root, content)
	if err != nil || filepath.IsAbs(rel) || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		return "", errors.New("IA_VISUAL_NOVEL_CONTENT_ROOT_INVALID")
	}
	if rel == "." { return ".", nil }
	resolved, err := visualNovelResolveUnderRoot(root, rel)
	if err != nil || filepath.Clean(resolved) != filepath.Clean(content) {
		return "", errors.New("IA_VISUAL_NOVEL_CONTENT_ROOT_INVALID")
	}
	return filepath.ToSlash(rel), nil
}

// visualNovelInjectLoader is a pure transformation. It refuses ambiguous or
// already-modified loaders and only inserts our sidecar script before </body>.
func visualNovelInjectLoader(original []byte) ([]byte, error) {
	if len(original) == 0 || len(original) > 1<<20 {
		return nil, errors.New("IA_VISUAL_NOVEL_LOADER_SIZE_INVALID")
	}
	lower := strings.ToLower(string(original))
	if strings.Contains(lower, "data/iat raductora/") || strings.Contains(lower, "visual_novel_live.js") {
		return nil, errors.New("IA_VISUAL_NOVEL_LOADER_ALREADY_PATCHED")
	}
	if strings.Count(lower, "</body>") != 1 {
		return nil, errors.New("IA_VISUAL_NOVEL_LOADER_BODY_AMBIGUOUS")
	}
	if !strings.Contains(lower, "data/engine.js") || !strings.Contains(lower, "data/scripts.js") {
		return nil, errors.New("IA_VISUAL_NOVEL_LOADER_PROFILE_MISMATCH")
	}
	at := strings.Index(lower, "</body>")
	out := make([]byte, 0, len(original)+len(visualNovelScriptTag)+2)
	out = append(out, original[:at]...)
	out = append(out, []byte("\n"+visualNovelScriptTag+"\n")...)
	out = append(out, original[at:]...)
	return out, nil
}

func visualNovelSHA256(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func visualNovelRegularNoLink(path string, max int64) ([]byte, error) {
	info, err := os.Lstat(path)
	if err != nil { return nil, err }
	if !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || info.Size() <= 0 || info.Size() > max {
		return nil, errors.New("IA_VISUAL_NOVEL_FILE_INVALID")
	}
	return os.ReadFile(path)
}

// visualNovelWriteExclusive creates a new file without overwriting an existing
// file. The caller must place it in a verified game-owned sidecar directory.
func visualNovelWriteExclusive(path string, data []byte, mode os.FileMode) error {
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, mode)
	if err != nil { return errors.New("IA_VISUAL_NOVEL_FILE_EXISTS_OR_CREATE_FAILED") }
	ok := false
	defer func(){ f.Close(); if !ok { os.Remove(path) } }()
	if _, err = f.Write(data); err != nil { return errors.New("IA_VISUAL_NOVEL_WRITE_FAILED") }
	if err = f.Sync(); err != nil { return errors.New("IA_VISUAL_NOVEL_SYNC_FAILED") }
	if err = f.Close(); err != nil { return errors.New("IA_VISUAL_NOVEL_CLOSE_FAILED") }
	ok = true
	return nil
}

// visualNovelResolveUnderRoot rejects traversal and symlinked path components.
func visualNovelResolveUnderRoot(root, relative string) (string, error) {
	if filepath.IsAbs(relative) || relative == "" { return "", errors.New("IA_VISUAL_NOVEL_PATH_INVALID") }
	clean := filepath.Clean(relative)
	if clean == "." || clean == ".." || strings.HasPrefix(clean, ".."+string(filepath.Separator)) {
		return "", errors.New("IA_VISUAL_NOVEL_PATH_INVALID")
	}
	rootAbs, err := filepath.Abs(root); if err != nil { return "", err }
	candidate := filepath.Join(rootAbs, clean)
	rel, err := filepath.Rel(rootAbs, candidate)
	if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		return "", errors.New("IA_VISUAL_NOVEL_PATH_ESCAPE")
	}
	current := rootAbs
	for _, part := range strings.Split(clean, string(filepath.Separator)) {
		current = filepath.Join(current, part)
		if info, e := os.Lstat(current); e == nil && info.Mode()&os.ModeSymlink != 0 {
			return "", errors.New("IA_VISUAL_NOVEL_SYMLINK_PATH")
		}
	}
	return candidate, nil
}


// visualNovelInstallSidecar installs a standalone adapter into a closed game
// directory. It records the exact original loader and never overwrites an
// existing adapter directory or receipt.
func visualNovelInstallSidecar(gameRoot string, bridge []byte) error {
	return visualNovelInstallSidecarAt(gameRoot, gameRoot, bridge)
}

// visualNovelInstallSidecarAt separates the game installation root (worker,
// models, launcher and receipt) from the engine content root (index.html and
// the bridge sidecar). Electron's unpacked resources/app uses this split.
func visualNovelInstallSidecarAt(gameRoot, contentRoot string, bridge []byte) error {
	if len(bridge) == 0 || len(bridge) > 256<<10 ||
		!bytes.HasPrefix(bridge, []byte("(function (root)")) ||
		!bytes.Contains(bridge, []byte("ia-visual-novel-live-v1")) {
		return errors.New("IA_VISUAL_NOVEL_BRIDGE_INVALID")
	}
	root, err := filepath.Abs(gameRoot)
	if err != nil { return errors.New("IA_VISUAL_NOVEL_ROOT_INVALID") }
	rootInfo, err := os.Lstat(root)
	if err != nil || !rootInfo.IsDir() || rootInfo.Mode()&os.ModeSymlink != 0 {
		return errors.New("IA_VISUAL_NOVEL_ROOT_INVALID")
	}
	contentRel, err := visualNovelContentRelative(root, contentRoot)
	if err != nil { return err }
	content, err := visualNovelContentRoot(root, contentRel)
	if err != nil { return err }
	loaderPath, err := visualNovelResolveUnderRoot(content, "index.html")
	if err != nil { return err }
	original, err := visualNovelRegularNoLink(loaderPath, 1<<20)
	if err != nil { return errors.New("IA_VISUAL_NOVEL_LOADER_INVALID") }
	installed, err := visualNovelInjectLoader(original)
	if err != nil { return err }

	sidecar, err := visualNovelResolveUnderRoot(content, "data/IATraductora")
	if err != nil { return err }
	if _, err := os.Lstat(sidecar); err == nil {
		return errors.New("IA_VISUAL_NOVEL_SIDECAR_EXISTS")
	} else if !os.IsNotExist(err) { return errors.New("IA_VISUAL_NOVEL_SIDECAR_INVALID") }
	receiptPath, err := visualNovelResolveUnderRoot(root, visualNovelReceiptName)
	if err != nil { return err }
	if _, err := os.Lstat(receiptPath); err == nil {
		return errors.New("IA_VISUAL_NOVEL_INSTALL_ALREADY_PRESENT")
	} else if !os.IsNotExist(err) { return errors.New("IA_VISUAL_NOVEL_RECEIPT_INVALID") }

	backupPath, err := visualNovelResolveUnderRoot(root, visualNovelBackupRelative)
	if err != nil { return err }
	backupDir := filepath.Dir(backupPath)
	if err := os.MkdirAll(backupDir, 0700); err != nil { return errors.New("IA_VISUAL_NOVEL_BACKUP_CREATE_FAILED") }
	if _, err := os.Lstat(backupPath); err == nil { return errors.New("IA_VISUAL_NOVEL_BACKUP_EXISTS") } else if !os.IsNotExist(err) { return errors.New("IA_VISUAL_NOVEL_BACKUP_INVALID") }
	rollback := func() {
		_ = os.Remove(backupPath)
		_ = os.Remove(filepath.Join(sidecar, "visual_novel_live.js"))
		_ = os.Remove(filepath.Join(sidecar, "bridge.json"))
		_ = os.Remove(sidecar)
		_ = os.Remove(backupDir)
	}
	if err := visualNovelWriteExclusive(backupPath, original, 0600); err != nil { rollback(); return err }
	if err := os.MkdirAll(sidecar, 0700); err != nil { rollback(); return errors.New("IA_VISUAL_NOVEL_SIDECAR_CREATE_FAILED") }
	bridgePath := filepath.Join(sidecar, "visual_novel_live.js")
	if err := visualNovelWriteExclusive(bridgePath, bridge, 0600); err != nil { rollback(); return err }
	if err := visualNovelWriteExclusive(filepath.Join(sidecar, "bridge.json"), []byte("{}"), 0600); err != nil { rollback(); return errors.New("IA_VISUAL_NOVEL_SESSION_PLACEHOLDER_FAILED") }
	tmp := loaderPath + ".ia-vnm.tmp"
	if err := visualNovelWriteExclusive(tmp, installed, 0600); err != nil { rollback(); return err }
	if err := os.Rename(tmp, loaderPath); err != nil { _ = os.Remove(tmp); rollback(); return errors.New("IA_VISUAL_NOVEL_LOADER_PUBLISH_FAILED") }
	receipt := visualNovelInstallReceipt{
		OriginalSHA256: visualNovelSHA256(original),
		InstalledSHA256: visualNovelSHA256(installed),
		BackupPath: filepath.ToSlash(visualNovelBackupRelative),
		ContentRoot: contentRel,
	}
	raw, err := json.Marshal(receipt)
	if err != nil { _ = os.WriteFile(loaderPath, original, 0600); rollback(); return errors.New("IA_VISUAL_NOVEL_RECEIPT_ENCODE_FAILED") }
	if err := visualNovelWriteExclusive(receiptPath, raw, 0600); err != nil {
		_ = os.WriteFile(loaderPath, original, 0600); rollback()
		return errors.New("IA_VISUAL_NOVEL_RECEIPT_WRITE_FAILED")
	}
	return nil
}

// visualNovelRestoreSidecar restores only when the installed loader and backup
// both match the receipt hashes. It refuses to overwrite a user-modified loader.
func visualNovelEnsureLauncher(gameRoot, gameEXE string, launcher []byte) error {
	if filepath.Base(gameEXE)!=gameEXE || !strings.EqualFold(filepath.Ext(gameEXE),".exe") ||
		len(launcher)<1024 || len(launcher)>16<<20 || !bytes.HasPrefix(launcher,[]byte("MZ")) {
		return errors.New("IA_VISUAL_NOVEL_LAUNCHER_INVALID")
	}
	root,err:=filepath.Abs(gameRoot);if err!=nil{return errors.New("IA_VISUAL_NOVEL_ROOT_INVALID")}
	receiptPath:=filepath.Join(root,visualNovelReceiptName)
	raw,err:=visualNovelRegularNoLink(receiptPath,16<<10);if err!=nil{return errors.New("IA_VISUAL_NOVEL_RECEIPT_MISSING_OR_INVALID")}
	var receipt visualNovelInstallReceipt
	if json.Unmarshal(raw,&receipt)!=nil || len(receipt.OriginalSHA256)!=64 || len(receipt.InstalledSHA256)!=64 {
		return errors.New("IA_VISUAL_NOVEL_RECEIPT_INVALID")
	}
	launcherPath:=filepath.Join(root,"Visual Novel IA.exe")
	want:=visualNovelSHA256(launcher)
	if existing,e:=visualNovelRegularNoLink(launcherPath,16<<20);e==nil {
		got:=visualNovelSHA256(existing)
		if got!=want {
			if receipt.LauncherSHA256=="" || got!=receipt.LauncherSHA256{return errors.New("IA_VISUAL_NOVEL_LAUNCHER_FOREIGN_FILE")}
			tmp:=launcherPath+".vnm-update.tmp"
			oldPath:=launcherPath+".vnm-update.old"
			if _,e=os.Lstat(tmp);!os.IsNotExist(e){return errors.New("IA_VISUAL_NOVEL_LAUNCHER_UPDATE_TEMP_EXISTS")}
			if _,e=os.Lstat(oldPath);!os.IsNotExist(e){return errors.New("IA_VISUAL_NOVEL_LAUNCHER_UPDATE_BACKUP_EXISTS")}
			if e=visualNovelWriteExclusive(tmp,launcher,0700);e!=nil{return e}
			if e=os.Rename(launcherPath,oldPath);e!=nil{_ = os.Remove(tmp);return errors.New("IA_VISUAL_NOVEL_LAUNCHER_UPDATE_STAGE_FAILED")}
			if e=os.Rename(tmp,launcherPath);e!=nil{_ = os.Rename(oldPath,launcherPath);_ = os.Remove(tmp);return errors.New("IA_VISUAL_NOVEL_LAUNCHER_UPDATE_FAILED")}
			_ = os.Remove(oldPath)
		}
	} else if os.IsNotExist(e) {
		if e=visualNovelWriteExclusive(launcherPath,launcher,0700);e!=nil{return e}
	} else { return errors.New("IA_VISUAL_NOVEL_LAUNCHER_PATH_INVALID") }
	receipt.GameEXE=gameEXE
	receipt.LauncherSHA256=want
	updated,err:=json.Marshal(receipt);if err!=nil{return errors.New("IA_VISUAL_NOVEL_RECEIPT_ENCODE_FAILED")}
	info,err:=os.Lstat(receiptPath)
	if err!=nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink!=0{return errors.New("IA_VISUAL_NOVEL_RECEIPT_INVALID")}
	if err=os.WriteFile(receiptPath,updated,0600);err!=nil{return errors.New("IA_VISUAL_NOVEL_RECEIPT_WRITE_FAILED")}
	return nil
}

// Windows may keep the one-file worker mapped briefly after SQLite and
// bridge.json close. Only retry a regular file whose digest is still ours.
func visualNovelRemoveOwned(file, expected string, limit int64) error {
    deadline := time.Now().Add(10 * time.Second)
    for {
        data, err := visualNovelRegularNoLink(file, limit)
        if os.IsNotExist(err) { return nil }
        if err == nil {
            if visualNovelSHA256(data) != expected { return errors.New("IA_VISUAL_NOVEL_FILE_CHANGED_NO_RESTORE") }
            if err = os.Remove(file); err == nil || os.IsNotExist(err) { return nil }
        }
        if time.Now().After(deadline) { return errors.New("IA_VISUAL_NOVEL_CLOSE_GAME_AND_RETRY_RESTORE") }
        time.Sleep(250 * time.Millisecond)
    }
}

func visualNovelRestoreSidecar(gameRoot string) error {
	root, err := filepath.Abs(gameRoot)
	if err != nil { return errors.New("IA_VISUAL_NOVEL_ROOT_INVALID") }
	receiptPath := filepath.Join(root, visualNovelReceiptName)
	raw, err := visualNovelRegularNoLink(receiptPath, 16<<10)
	if err != nil { return errors.New("IA_VISUAL_NOVEL_RECEIPT_MISSING_OR_INVALID") }
	var receipt visualNovelInstallReceipt
	if json.Unmarshal(raw, &receipt) != nil || len(receipt.OriginalSHA256) != 64 ||
		len(receipt.InstalledSHA256) != 64 || filepath.IsAbs(receipt.BackupPath) {
		return errors.New("IA_VISUAL_NOVEL_RECEIPT_INVALID")
	}
	contentRoot, contentErr := visualNovelContentRoot(root, receipt.ContentRoot)
	if contentErr != nil { return contentErr }
	loaderPath := filepath.Join(contentRoot, "index.html")
	current, err := visualNovelRegularNoLink(loaderPath, 1<<20)
	// Keep the receipt and original loader until every owned file is gone.
    // A retry may resume after publishing the original loader.
    restored := err == nil && visualNovelSHA256(current) == receipt.OriginalSHA256
    if err != nil || (!restored && visualNovelSHA256(current) != receipt.InstalledSHA256) {
		return errors.New("IA_VISUAL_NOVEL_LOADER_CHANGED_NO_RESTORE")
	}
	backupPath, err := visualNovelResolveUnderRoot(root, receipt.BackupPath)
	if err != nil { return err }
	backup, err := visualNovelRegularNoLink(backupPath, 1<<20)
	if err != nil || visualNovelSHA256(backup) != receipt.OriginalSHA256 {
		return errors.New("IA_VISUAL_NOVEL_BACKUP_SHA_INVALID")
	}
	launcherPath:=filepath.Join(root,"Visual Novel IA.exe")
	if receipt.LauncherSHA256!="" {
		launcher,readErr:=visualNovelRegularNoLink(launcherPath,16<<20)
		if readErr==nil && visualNovelSHA256(launcher)!=receipt.LauncherSHA256 { return errors.New("IA_VISUAL_NOVEL_LAUNCHER_CHANGED_NO_RESTORE") }
		if readErr!=nil && !os.IsNotExist(readErr) { return errors.New("IA_VISUAL_NOVEL_LAUNCHER_PATH_INVALID") }
	}
	bridgeDir:=filepath.Join(contentRoot,"data","IATraductora")
	bridgePath:=filepath.Join(bridgeDir,"visual_novel_live.js")
	if bridge,readErr:=visualNovelRegularNoLink(bridgePath,256<<10);readErr==nil {
		if !bytes.Contains(bridge,[]byte("ia-visual-novel-live-v1")) { return errors.New("IA_VISUAL_NOVEL_BRIDGE_FOREIGN_FILE") }
	} else if !os.IsNotExist(readErr) { return errors.New("IA_VISUAL_NOVEL_BRIDGE_PATH_INVALID") }
	sessionPath:=filepath.Join(bridgeDir,"bridge.json")
	if sessionRaw,readErr:=visualNovelRegularNoLink(sessionPath,4096);readErr==nil && string(sessionRaw)!="{}" {
		var session visualNovelBridgeSession
		if json.Unmarshal(sessionRaw,&session)!=nil || session.Schema!="ia-traductora-bridge-v1" ||
			!visualNovelTokenPattern.MatchString(session.Token) || session.Port<1 || session.Port>65535 || session.PID<=0 || session.StartUnix<=0 {
			return errors.New("IA_VISUAL_NOVEL_SESSION_FOREIGN_FILE")
		}
	} else if readErr!=nil && !os.IsNotExist(readErr) { return errors.New("IA_VISUAL_NOVEL_SESSION_PATH_INVALID") }
	engineRoot,err:=visualNovelResolveUnderRoot(root,"IA Traductora/.local/VisualNovel/engine")
    if err!=nil { return err }
	for rel,want:=range receipt.EngineFiles {
		if (rel!="IATraductora.exe" && !strings.HasPrefix(rel,"models/")) || filepath.IsAbs(rel) || path.Clean(rel)!=rel || strings.Contains(rel,"\\") || len(want)!=64 { return errors.New("IA_VISUAL_NOVEL_ENGINE_RECEIPT_INVALID") }
		file,resolveErr:=visualNovelResolveUnderRoot(engineRoot,rel)
		if resolveErr!=nil { return resolveErr }
		data,readErr:=visualNovelRegularNoLink(file,256<<20)
		if restored && os.IsNotExist(readErr) { continue }
		if readErr!=nil || visualNovelSHA256(data)!=want { return errors.New("IA_VISUAL_NOVEL_ENGINE_FILE_CHANGED_NO_RESTORE") }
	}
    if !restored {
        tmp := loaderPath + ".ia-vnm.restore.tmp"
        if err := visualNovelWriteExclusive(tmp, backup, 0600); err != nil { return err }
        if err := os.Rename(tmp, loaderPath); err != nil { _ = os.Remove(tmp); return errors.New("IA_VISUAL_NOVEL_RESTORE_PUBLISH_FAILED") }
    }
    if receipt.LauncherSHA256!="" {
        if err=visualNovelRemoveOwned(launcherPath, receipt.LauncherSHA256, 16<<20);err!=nil{return err}
    }
    if want, ok := receipt.EngineFiles["IATraductora.exe"]; ok {
        if err=visualNovelRemoveOwned(filepath.Join(engineRoot,"IATraductora.exe"), want, 256<<20); err!=nil { return err }
    }
    for rel,want:=range receipt.EngineFiles {
        if rel=="IATraductora.exe" { continue }
        file,resolveErr:=visualNovelResolveUnderRoot(engineRoot,rel)
        if resolveErr!=nil { return resolveErr }
        if err=visualNovelRemoveOwned(file,want,256<<20); err!=nil { return err }
    }
	for _,dir:=range []string{filepath.Join(engineRoot,"models","opus_ja_es"),filepath.Join(engineRoot,"models","opus_en_es"),filepath.Join(engineRoot,"models"),engineRoot,filepath.Dir(engineRoot)} { _ = os.Remove(dir) }
    for _, owned := range []string{bridgePath, sessionPath, receiptPath} {
        if err=os.Remove(owned); err!=nil && !os.IsNotExist(err) { return errors.New("IA_VISUAL_NOVEL_CLOSE_GAME_AND_RETRY_RESTORE") }
    }
	_ = os.Remove(bridgeDir) // succeeds only when no foreign files remain
	backupDir := filepath.Dir(backupPath)
	_ = os.Remove(backupPath)
	_ = os.Remove(backupDir)
	_ = os.Remove(filepath.Dir(backupDir))
	_ = os.Remove(filepath.Dir(filepath.Dir(backupDir)))

	return nil
}


// visualNovelExtractWorkerAssets publishes only package-manifest-listed files
// into a fresh engine directory. Existing directories/files are never replaced.
func visualNovelExtractWorkerAssets(gameRoot string, assets map[string][]byte, manifest map[string]string) (string, error) {
	if assets == nil || manifest == nil { return "", errors.New("IA_VISUAL_NOVEL_PACKAGE_MISSING") }
	root, err := filepath.Abs(gameRoot); if err != nil { return "", errors.New("IA_VISUAL_NOVEL_ROOT_INVALID") }
    engine, err := visualNovelResolveUnderRoot(root,"IA Traductora/.local/VisualNovel/engine")
    if err != nil { return "", err }
    reuse := false
    if info, statErr := os.Lstat(engine); statErr == nil {
        // A completed session can leave its own logs in engine. Preserve them.
        entries, e := os.ReadDir(engine)
        if !info.IsDir() || e != nil { return "", errors.New("IA_VISUAL_NOVEL_ENGINE_EXISTS") }
        for _, entry := range entries {
            if !entry.Type().IsRegular() || (entry.Name()!="worker.log" && entry.Name()!="worker.status") {
                return "", errors.New("IA_VISUAL_NOVEL_ENGINE_EXISTS")
            }
        }
        reuse = true
    } else if !os.IsNotExist(statErr) {
		return "", errors.New("IA_VISUAL_NOVEL_ENGINE_PATH_INVALID")
	}
	workerBytes := assets["IATraductora.exe"]
	if len(workerBytes) < 1024 || !bytes.HasPrefix(workerBytes, []byte("MZ")) {
		return "", errors.New("IA_VISUAL_NOVEL_WORKER_INVALID")
	}
	payloads := map[string][]byte{"IATraductora.exe":workerBytes}
	models := []string{
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
		"models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json",
		"models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
		"models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json",
		"models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json",
		"models/opus_ja_es/OPUS_LICENSE.txt","models/opus_en_es/OPUS_LICENSE.txt",
	}
	for _, name := range models {
		raw := assets[name]
		if len(raw) == 0 { return "", errors.New("IA_VISUAL_NOVEL_MODELS_INCOMPLETE") }
		if visualNovelSHA256(raw) != manifest[name] { return "", errors.New("IA_VISUAL_NOVEL_MODEL_SHA_INVALID") }
		payloads[name] = raw
	}
	parent := filepath.Dir(engine)
	if err := os.MkdirAll(parent, 0700); err != nil { return "", errors.New("IA_VISUAL_NOVEL_ENGINE_PARENT_CREATE_FAILED") }
    if !reuse {
        if err := os.Mkdir(engine, 0700); err != nil { return "", errors.New("IA_VISUAL_NOVEL_ENGINE_CREATE_FAILED") }
    }
    var created []string
    rollback := func(){
        for _, file := range created { _ = os.Remove(file) }
        for _, rel := range []string{"models/opus_ja_es","models/opus_en_es","models"} { _ = os.Remove(filepath.Join(engine,rel)) }
        if !reuse { _ = os.Remove(engine) }
    }
	for name, raw := range payloads {
		dest := filepath.Join(engine, filepath.FromSlash(name))
		if err := os.MkdirAll(filepath.Dir(dest), 0700); err != nil { rollback(); return "", errors.New("IA_VISUAL_NOVEL_ASSET_DIR_FAILED") }
		if err := visualNovelWriteExclusive(dest, raw, 0600); err != nil { rollback(); return "", err }
		created = append(created, dest)
	}
	return engine, nil
}


// visualNovelAssetsFromPackage reads only explicitly pinned VNM payloads from
// the already-verified package reader. It never extracts arbitrary ZIP paths.
func visualNovelAssetsFromPackage(archiveBytes []byte, manifest map[string]string) (map[string][]byte, []byte, error) {
	if len(archiveBytes)==0 || int64(len(archiveBytes))>900<<20 || manifest==nil {
		return nil,nil,errors.New("IA_VISUAL_NOVEL_PACKAGE_MISSING")
	}
	zr,err:=zip.NewReader(bytes.NewReader(archiveBytes),int64(len(archiveBytes)))
	if err!=nil{return nil,nil,errors.New("IA_VISUAL_NOVEL_PACKAGE_INVALID")}
	files:=make(map[string]*zip.File,len(zr.File))
	var expanded uint64
	for _,f:=range zr.File{
		name:=f.Name
		if name=="" || name!=path.Clean(name) || strings.HasPrefix(name,"/") ||
			strings.Contains(name,"\\") || strings.Contains(name,":") ||
			name==".." || strings.HasPrefix(name,"../") || f.FileInfo().IsDir() ||
			f.Mode()&os.ModeSymlink!=0 || f.UncompressedSize64>uint64(256<<20) {
			return nil,nil,errors.New("IA_VISUAL_NOVEL_PACKAGE_PATH_INVALID")
		}
		expanded+=f.UncompressedSize64
		if expanded>uint64(900<<20){return nil,nil,errors.New("IA_VISUAL_NOVEL_PACKAGE_EXPANSION_LIMIT")}
		if _,exists:=files[f.Name];exists{return nil,nil,errors.New("IA_VISUAL_NOVEL_PACKAGE_DUPLICATE")}
		files[f.Name]=f
	}
	readPinned:=func(name string,limit int64)([]byte,error){
		f:=files[name];pin,ok:=manifest[name]
		if f==nil||!ok||len(pin)!=64||f.UncompressedSize64==0||f.UncompressedSize64>uint64(limit){
			return nil,errors.New("IA_VISUAL_NOVEL_PACKAGE_ASSET_MISSING")
		}
		rc,e:=f.Open();if e!=nil{return nil,e};defer rc.Close()
		raw,e:=io.ReadAll(io.LimitReader(rc,limit+1))
		if e!=nil||int64(len(raw))>limit||visualNovelSHA256(raw)!=pin{
			return nil,errors.New("IA_VISUAL_NOVEL_PACKAGE_ASSET_SHA_INVALID")
		}
		return raw,nil
	}
	names:=[]string{
		"IATraductora.exe",
		"models/opus_ja_es/model.bin","models/opus_ja_es/source.spm","models/opus_ja_es/target.spm",
		"models/opus_ja_es/config.json","models/opus_ja_es/shared_vocabulary.json","models/opus_ja_es/source_vocabulary.json","models/opus_ja_es/target_vocabulary.json","models/opus_ja_es/OPUS_LICENSE.txt",
		"models/opus_en_es/model.bin","models/opus_en_es/source.spm","models/opus_en_es/target.spm",
		"models/opus_en_es/config.json","models/opus_en_es/shared_vocabulary.json","models/opus_en_es/source_vocabulary.json","models/opus_en_es/target_vocabulary.json","models/opus_en_es/OPUS_LICENSE.txt",
	}
	assets:=make(map[string][]byte,len(names))
	for _,name:=range names{
		limit:=int64(256<<20);raw,e:=readPinned(name,limit)
		if e!=nil{return nil,nil,e}
		assets[name]=raw
	}
	if len(assets["IATraductora.exe"])<1024||!bytes.HasPrefix(assets["IATraductora.exe"],[]byte("MZ")){
		return nil,nil,errors.New("IA_VISUAL_NOVEL_WORKER_INVALID")
	}
	bridge,e:=readPinned("visual-novel/visual_novel_live.js",256<<10)
	if e!=nil{return nil,nil,errors.New("IA_VISUAL_NOVEL_BRIDGE_ASSET_SHA_INVALID")}
	if !bytes.HasPrefix(bridge,[]byte("(function (root)"))||!bytes.Contains(bridge,[]byte("ia-visual-novel-live-v1")){
		return nil,nil,errors.New("IA_VISUAL_NOVEL_BRIDGE_ASSET_INVALID")
	}
	return assets,bridge,nil
}
