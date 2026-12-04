package flashra

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"time"
)

// Records only fixed categories, before Python can start. No paths or tokens.
func RecordLaunch(game, phase string) {
	root := filepath.Join(game, filepath.FromSlash(Folder))
	if Ordinary(root, true) != nil {
		return
	}
	for _, c := range phase {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '_' || c == '-') {
			return
		}
	}
	if len(phase) > 100 {
		return
	}
	target := filepath.Join(root, "launcher-status.json")
	if _, e := os.Lstat(target); e == nil && Ordinary(target, false) != nil {
		return
	}
	raw, _ := json.Marshal(map[string]interface{}{"schema": Schema, "phase": phase, "time": time.Now().Unix(), "pid": os.Getpid(), "revision": "RA02"})
	f, e := os.CreateTemp(root, ".flash-launch-")
	if e != nil {
		return
	}
	tmp := f.Name()
	defer os.Remove(tmp)
	_, we := f.Write(raw)
	se := f.Sync()
	ce := f.Close()
	if we == nil && se == nil && ce == nil {
		_ = os.Rename(tmp, target)
	}
}
func LaunchSummary(game string) string {
	raw, e := ReadFile(filepath.Join(game, filepath.FromSlash(Folder), "launcher-status.json"), 4096)
	if e != nil {
		return "\r\n[FLASH_LAUNCHER_NOT_OBSERVED] Abre Jugar Flash con IA.exe; el EXE original no activa el traductor."
	}
	var r struct {
		Schema string `json:"schema"`
		Phase  string `json:"phase"`
		Time   int64  `json:"time"`
	}
	if json.Unmarshal(raw, &r) != nil || r.Schema != Schema || len(r.Phase) > 100 {
		return "\r\n[FLASH_LAUNCH_REPORT_INVALID]"
	}
	for _, c := range r.Phase {
		if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '_' || c == '-') {
			return "\r\n[FLASH_LAUNCH_REPORT_INVALID]"
		}
	}
	return fmt.Sprintf("\r\n[FLASH_LAUNCH_LAST_REPORT] %s | instante: %d (ultimo intento)", r.Phase, r.Time)
}
