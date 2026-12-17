//go:build windows

package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestBGILiveHookTranslatesTextOutA(t *testing.T) {
	probe := os.Getenv("IA_BGI_LIVE_PROBE")
	hook := os.Getenv("IA_BGI_LIVE_HOOK")
	if probe == "" || hook == "" {
		t.Skip("requires the x86 BGI hook and probe built by the Windows workflow")
	}
	var mu sync.Mutex
	requests := 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost || r.URL.Path != "/translate" || r.Header.Get("X-IA-Token") != strings.Repeat("a", 64) {
			http.Error(w, "invalid BGI bridge request", http.StatusForbidden)
			return
		}
		var body struct {
			Source string
			Target string
			Text   string
		}
		if json.NewDecoder(r.Body).Decode(&body) != nil || body.Target != "es" {
			http.Error(w, "unexpected BGI text payload", http.StatusBadRequest)
			return
		}
		var translated string
		switch {
		case body.Source == "ja" && body.Text == "こんにちは":
			translated = "Hola"
		case body.Source == "en" && body.Text == "Hello there":
			translated = "Hola mundo"
		case body.Source == "en" && body.Text == "What do you think about that Lady?":
			translated = "¿Qué piensas de esa chica?"
		default:
			http.Error(w, "unexpected BGI source language or text", http.StatusBadRequest)
			return
		}
		mu.Lock()
		requests++
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]string{"translated": translated})
	}))
	defer server.Close()
	parsed, err := url.Parse(server.URL)
	if err != nil { t.Fatal(err) }
	port, err := strconv.Atoi(parsed.Port())
	if err != nil { t.Fatal(err) }
	bridge := map[string]any{
		"schema": "ia-traductora-bridge-v1",
		"token": strings.Repeat("a", 64),
		"port": port,
		"pid": os.Getpid(),
		"start_unix": time.Now().Unix(),
	}
	raw, err := json.Marshal(bridge)
	if err != nil { t.Fatal(err) }
	bridgePath := filepath.Join(t.TempDir(), "bridge.json")
	if err := os.WriteFile(bridgePath, raw, 0600); err != nil { t.Fatal(err) }
	cmd := exec.Command(probe, hook, bridgePath)
	output, err := cmd.CombinedOutput()
	if err != nil { t.Fatalf("BGI native hook probe failed: %v\n%s", err, output) }
	if !strings.Contains(string(output), "IA_BGI_JA_TEST_PASS: Hola") ||
		!strings.Contains(string(output), "IA_BGI_EN_TEST_PASS: Hola mundo") ||
		!strings.Contains(string(output), "IA_BGI_SCENARIO_TEST_PASS: Que piensas de esa chica?") {
		t.Fatalf("BGI hook did not return both Japanese and English translations: %s", output)
	}
	mu.Lock()
	defer mu.Unlock()
	if requests != 3 { t.Fatalf("expected three OPUS requests (Japanese, English, BGI scenario), got %d", requests) }
}
