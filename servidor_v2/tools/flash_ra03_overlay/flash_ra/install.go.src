package flashra

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

const Schema = "servidor-flash-ra01-v1"

type Asset struct {
	SHA  string
	Size int64
	Open func() (io.ReadCloser, error)
}
type Receipt struct {
	Schema      string            `json:"schema"`
	Backend     string            `json:"backend"`
	Original    string            `json:"original"`
	OriginalSHA string            `json:"original_sha256"`
	Profile     Profile           `json:"profile"`
	Files       map[string]string `json:"files"`
	Restored    bool              `json:"restored,omitempty"`
}

var RuntimeFiles = []string{"runtime/ruffle.exe", "runtime/LICENSE.md", "adapter.swf", "adapter-avm1.swf", Launcher}
var ModelFiles = []string{"model.bin", "source.spm", "target.spm", "config.json", "shared_vocabulary.json", "source_vocabulary.json", "target_vocabulary.json", "OPUS_LICENSE.txt"}

func Required() []string {
	a := append([]string{"engine/IATraductora.exe"}, RuntimeFiles...)
	for _, lang := range []string{"opus_en_es", "opus_ja_es"} {
		for _, n := range ModelFiles {
			a = append(a, "engine/models/"+lang+"/"+n)
		}
	}
	sort.Strings(a)
	return a
}
func SHAFile(p string) (string, error) {
	if e := Ordinary(p, false); e != nil {
		return "", e
	}
	f, e := os.Open(p)
	if e != nil {
		return "", Error("READ")
	}
	defer f.Close()
	h := sha256.New()
	_, e = io.Copy(h, f)
	if e != nil {
		return "", Error("READ")
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
func installedPath(game, rel string) string {
	if rel == Launcher {
		return filepath.Join(game, Launcher)
	}
	return filepath.Join(game, filepath.FromSlash(Folder), filepath.FromSlash(rel))
}
func ReadReceipt(game string) (Receipt, error) {
	var r Receipt
	raw, e := ReadFile(filepath.Join(game, filepath.FromSlash(Folder), "installation.json"), 256<<10)
	if e != nil {
		return r, e
	}
	if json.Unmarshal(raw, &r) != nil || r.Schema != Schema || (r.Backend != "AVM2" && r.Backend != "AVM1") || !safeBase(r.Original) || len(r.OriginalSHA) != 64 || (len(r.Files) != len(Required()) && !(r.Backend == "AVM2" && len(r.Files) == len(Required())-1)) {
		return r, Error("OWNER_INVALID")
	}
	for _, name := range Required() {
		if name == "adapter-avm1.swf" && len(r.Files) == len(Required())-1 {
			continue
		}
		v, ok := r.Files[name]
		if !ok || len(v) != 64 {
			return r, Error("OWNER_INVALID")
		}
		if _, e := hex.DecodeString(v); e != nil {
			return r, Error("OWNER_INVALID")
		}
	}
	return r, nil
}
func safeBase(s string) bool {
	return s != "" && s != "." && s != ".." && s == filepath.Base(s) && !strings.ContainsAny(s, "\\/:\x00") && !strings.HasSuffix(s, ".") && !strings.HasSuffix(s, " ")
}
func Exists(game string) bool {
	_, e := os.Lstat(filepath.Join(game, filepath.FromSlash(Folder)))
	return !os.IsNotExist(e)
}
func Verify(game string) (Receipt, error) {
	r, e := ReadReceipt(game)
	if e != nil {
		return r, e
	}
	if r.Restored {
		return r, Error("RESTORED")
	}
	sha, e := SHAFile(filepath.Join(game, r.Original))
	if e != nil || sha != r.OriginalSHA {
		return r, Error("ORIGINAL_CHANGED")
	}
	for rel, want := range r.Files {
		got, e := SHAFile(installedPath(game, rel))
		if e != nil || got != want {
			return r, Error("FILE_HASH")
		}
	}
	return r, nil
}
func writeNew(p string, a Asset) error {
	if a.Open == nil || a.Size <= 0 || a.Size > 512<<20 || len(a.SHA) != 64 {
		return Error("ASSET_INVALID")
	}
	in, e := a.Open()
	if e != nil {
		return Error("ASSET_READ")
	}
	defer in.Close()
	out, e := os.OpenFile(p, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if e != nil {
		return Error("ASSET_WRITE")
	}
	created, _ := out.Stat()
	h := sha256.New()
	n, e := io.Copy(io.MultiWriter(out, h), io.LimitReader(in, a.Size+1))
	syncErr := out.Sync()
	closeErr := out.Close()
	if e != nil || syncErr != nil || closeErr != nil || n != a.Size || hex.EncodeToString(h.Sum(nil)) != a.SHA {
		if current, statErr := os.Lstat(p); statErr == nil && created != nil && os.SameFile(current, created) {
			_ = os.Remove(p)
		}
		return Error("ASSET_HASH")
	}
	return nil
}
func Install(selected string, assets map[string]Asset) error {
	selected, e := filepath.Abs(selected)
	if e != nil {
		return Error("PATH")
	}
	p, e := Inspect(selected)
	if e != nil {
		return e
	}
	if p.Backend != "AVM1" && p.Backend != "AVM2" {
		return Error("BACKEND_UNSUPPORTED")
	}
	if p.Entry != "" && p.Entry != filepath.Base(selected) {
		selected = filepath.Join(filepath.Dir(selected), p.Entry)
	}
	if !safeBase(filepath.Base(selected)) {
		return Error("ORIGINAL_PATH")
	}
	game := filepath.Dir(selected)
	root := filepath.Join(game, filepath.FromSlash(Folder))
	parent := filepath.Dir(root)
	if e = Ordinary(game, true); e != nil {
		return e
	}
	restoring := false
	if Exists(game) {
		old, err := ReadReceipt(game)
		if err != nil || !old.Restored {
			return Error("INSTALLATION_EXISTS_RESTORE_FIRST")
		}
		if old.Original != filepath.Base(selected) || old.OriginalSHA != p.SHA256 {
			return Error("ORIGINAL_CHANGED")
		}
		restoring = true
	}
	if _, e = os.Lstat(filepath.Join(game, Launcher)); !os.IsNotExist(e) {
		return Error("LAUNCHER_EXISTS")
	}
	required := Required()
	if len(assets) != len(required) {
		return Error("ASSET_SET")
	}
	for _, name := range required {
		if _, ok := assets[name]; !ok {
			return Error("ASSET_SET")
		}
	}
	// New isolated staging directory; no original game file is edited.
	stage, e := os.MkdirTemp(game, ".ia-flash-stage-")
	if e != nil {
		return Error("STAGE")
	}
	defer os.RemoveAll(stage)
	r := Receipt{Schema: Schema, Backend: p.Backend, Original: filepath.Base(selected), OriginalSHA: p.SHA256, Profile: p, Files: map[string]string{}}
	for _, rel := range required {
		dest := filepath.Join(stage, filepath.FromSlash(rel))
		if e = os.MkdirAll(filepath.Dir(dest), 0700); e != nil {
			return Error("STAGE")
		}
		if e = writeNew(dest, assets[rel]); e != nil {
			return e
		}
		r.Files[rel] = assets[rel].SHA
	}
	raw, _ := json.MarshalIndent(r, "", "  ")
	if e = os.WriteFile(filepath.Join(stage, "installation.json"), raw, 0600); e != nil {
		return Error("RECEIPT_WRITE")
	}
	sha, e := SHAFile(selected)
	if e != nil || sha != p.SHA256 {
		return Error("ORIGINAL_CHANGED")
	}
	if _, e = os.Lstat(parent); os.IsNotExist(e) {
		if e = os.Mkdir(parent, 0700); e != nil {
			return Error("PARENT_CREATE")
		}
	} else if e = Ordinary(parent, true); e != nil {
		return e
	}
	if restoring {
		return reinstall(game, stage, r, assets)
	}
	// Root launcher is copied with exclusive creation, never an overwrite.
	launchSource := filepath.Join(stage, Launcher)
	launchAsset := assets[Launcher]
	launchAsset.Open = func() (io.ReadCloser, error) { return os.Open(launchSource) }
	if e = writeNew(filepath.Join(game, Launcher), launchAsset); e != nil {
		return e
	}
	// Do not remove a replaced/foreign launcher during rollback.
	cleanupLauncher := func() {
		if h, e := SHAFile(filepath.Join(game, Launcher)); e == nil && h == assets[Launcher].SHA {
			_ = os.Remove(filepath.Join(game, Launcher))
		}
	}
	if e = os.Remove(launchSource); e != nil {
		cleanupLauncher()
		return Error("STAGE")
	}
	if _, e = os.Lstat(root); !os.IsNotExist(e) {
		cleanupLauncher()
		return Error("INSTALLATION_EXISTS_RESTORE_FIRST")
	}
	if e = os.Rename(stage, root); e != nil {
		cleanupLauncher()
		return Error("INSTALL_COMMIT")
	}
	return nil
}
func Restore(game string) error {
	release, e := lockSession(game)
	if e != nil {
		return e
	}
	defer release()
	r, e := ReadReceipt(game)
	if e != nil {
		return e
	}
	// Validate all existing owned files first. A crash permits missing files, never changed ones.
	for rel, want := range r.Files {
		p := installedPath(game, rel)
		if _, e := os.Lstat(p); os.IsNotExist(e) {
			continue
		}
		got, e := SHAFile(p)
		if e != nil || got != want {
			return Error("RESTORE_FOREIGN_FILE")
		}
	}
	for rel := range r.Files {
		p := installedPath(game, rel)
		if e = os.Remove(p); e != nil && !os.IsNotExist(e) {
			return Error("RESTORE_BUSY")
		}
	}
	r.Restored = true
	raw, _ := json.MarshalIndent(r, "", "  ")
	file := filepath.Join(game, filepath.FromSlash(Folder), "installation.json")
	if e = Ordinary(file, false); e != nil {
		return e
	}
	if e = atomicReceipt(file, raw); e != nil {
		return e
	}
	// Memory, reports and player's separate Ruffle saves remain intact.
	return nil
}
func Status(selected string) string {
	p, e := Inspect(selected)
	if e != nil {
		return "[" + SafeCode(e) + "]"
	}
	s := p.Summary()
	game := filepath.Dir(selected)
	if !Exists(game) {
		return s + "\r\n[FLASH_NOT_INSTALLED]"
	}
	r, e := Verify(game)
	if e != nil {
		return s + "\r\n[" + SafeCode(e) + "]" + LaunchSummary(game)
	}
	s += fmt.Sprintf("\r\n[FLASH_FILES_VERIFIED] %d/%d | Abrir: %s\r\nArchivos instalados no equivalen a traduccion visible.", len(r.Files), len(r.Files), Launcher)
	raw, e := ReadFile(filepath.Join(game, filepath.FromSlash(Folder), "status.json"), 64<<10)
	if e != nil {
		return s + "\r\n[FLASH_SESSION_NOT_OBSERVED]" + LaunchSummary(game)
	}
	var report struct {
		Schema       string                 `json:"schema"`
		Time         int64                  `json:"time"`
		Status       map[string]interface{} `json:"status"`
		Presentation map[string]interface{} `json:"presentation"`
	}
	if json.Unmarshal(raw, &report) != nil || report.Schema != Schema {
		return s + "\r\n[FLASH_REPORT_INVALID]"
	}
	// Explicit numeric allowlist: no dialogue, paths, credentials or unbounded strings.
	phase, ok := report.Status["phase"].(string)
	if ok && len(phase) < 80 {
		for _, c := range phase {
			if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '_' || c == ' ') {
				ok = false
			}
		}
		if ok {
			s += "\r\n[FLASH_LAST_REPORT] " + phase
		}
	}
	for _, name := range []string{"ready", "pending", "memory", "rejected", "prepared", "inventory_deferred", "inventory_large_deferred", "static_candidates", "static_replacements", "static_copy_failed", "movie_bytes", "movie_uncompressed_bytes", "movie_requests", "asset_failures", "compatibility_only"} {
		if n, ok := report.Status[name].(float64); ok && n >= 0 && n < 1e10 {
			s += fmt.Sprintf(" | %s: %.0f", name, n)
		}
	}
	s += "\r\n[FLASH_PRESENTATION]"
	for _, name := range []string{"observed", "applied", "excluded", "clipped", "fonts", "failures", "fields", "walk", "max_capture_ms"} {
		if n, ok := report.Presentation[name].(float64); ok && n >= 0 && n < 1e10 {
			s += fmt.Sprintf(" %s: %.0f", name, n)
		}
	}
	if loaded, ok := report.Presentation["game_loaded"].(bool); ok {
		s += fmt.Sprintf(" game_loaded: %t", loaded)
	}
	s += LaunchSummary(game)
	s += "\r\nUltimo informe; no demuestra por si solo una sesion activa."
	return s
}

// Reinstall only an explicitly restored, verified installation; keep memory and saves.
func reinstall(game, stage string, r Receipt, assets map[string]Asset) error {
	release, e := lockSession(game)
	if e != nil {
		return e
	}
	defer release()
	old, e := ReadReceipt(game)
	if e != nil || !old.Restored || old.OriginalSHA != r.OriginalSHA {
		return Error("OWNER_INVALID")
	}
	for _, rel := range Required() {
		if _, e := os.Lstat(installedPath(game, rel)); !os.IsNotExist(e) {
			return Error("RESTORE_FOREIGN_FILE")
		}
	}
	made := []string{}
	success := false
	defer func() {
		if !success {
			for _, rel := range made {
				p := installedPath(game, rel)
				if h, e := SHAFile(p); e == nil && h == assets[rel].SHA {
					_ = os.Remove(p)
				}
			}
		}
	}()
	for _, rel := range Required() {
		dest := installedPath(game, rel)
		parent := filepath.Dir(dest)
		if e := os.MkdirAll(parent, 0700); e != nil {
			return Error("STAGE")
		}
		if e := Ordinary(parent, true); e != nil {
			return e
		}
		a := assets[rel]
		source := filepath.Join(stage, filepath.FromSlash(rel))
		a.Open = func() (io.ReadCloser, error) { return os.Open(source) }
		if e := writeNew(dest, a); e != nil {
			return e
		}
		made = append(made, rel)
	}
	raw, _ := json.MarshalIndent(r, "", "  ")
	if e := atomicReceipt(filepath.Join(game, filepath.FromSlash(Folder), "installation.json"), raw); e != nil {
		return e
	}
	success = true
	return nil
}
func atomicReceipt(path string, raw []byte) error {
	parent := filepath.Dir(path)
	if e := Ordinary(parent, true); e != nil {
		return e
	}
	if e := Ordinary(path, false); e != nil {
		return e
	}
	f, e := os.CreateTemp(parent, ".flash-receipt-")
	if e != nil {
		return Error("RECEIPT_WRITE")
	}
	tmp := f.Name()
	defer os.Remove(tmp)
	_, e = f.Write(raw)
	se := f.Sync()
	ce := f.Close()
	if e != nil || se != nil || ce != nil {
		return Error("RECEIPT_WRITE")
	}
	if e = os.Rename(tmp, path); e != nil {
		return Error("RECEIPT_WRITE")
	}
	return nil
}
