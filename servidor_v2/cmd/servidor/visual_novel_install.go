package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
	"strings"
)

const (
	visualNovelBridgeRelative = "data/IATraductora/visual_novel_live.js"
	visualNovelReceiptName = ".ia-visual-novel-install-v1"
	visualNovelScriptTag = "<script src=\"data/IATraductora/visual_novel_live.js\"></script>"
)

type visualNovelInstallReceipt struct {
	OriginalSHA256 string
	InstalledSHA256 string
	BackupPath string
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
	at := bytes.Index(lower, []byte("</body>"))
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
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || info.Size() <= 0 || info.Size() > max {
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
