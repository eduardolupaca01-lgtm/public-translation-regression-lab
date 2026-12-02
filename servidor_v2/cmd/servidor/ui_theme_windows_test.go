//go:build windows

package main

import (
	"strings"
	"testing"
)

func TestUnityNavigationCaptionAndActiveState(t *testing.T) {
	caption, ok := iaNavigationCaption(304)
	if !ok || caption != "UNITY" {
		t.Fatalf("navigation button 304 caption = %q, %v; want UNITY", caption, ok)
	}
	ui := &iaUI{unityActive: true}
	if !iaNavigationActive(304, ui) {
		t.Fatal("Unity navigation button must be highlighted when Unity is active")
	}
	if iaNavigationActive(301, ui) {
		t.Fatal("RPG must not remain highlighted when Unity is active")
	}
	ui = &iaUI{}
	if !iaNavigationActive(301, ui) {
		t.Fatal("RPG must remain the default active navigation section")
	}
}

func TestUnityActionButtonsHaveOwnerDrawCaptions(t *testing.T) {
	want := map[int]string{
		iaCmdUnityCopyBrowse: "EXE",
		iaCmdUnityStart:      "2. INSTALAR TRADUCTOR",
		iaCmdUnityPlayNow:    "JUGAR AHORA",
		iaCmdUnityCancel:     "CANCELAR",
		iaCmdUnityStatus:     "Estado IA Traductora",
		iaCmdUnityRestore:    "Restaurar Unity",
	}
	for id, expected := range want {
		got, ok := iaUnityButtonCaption(id)
		if !ok || got != expected {
			t.Errorf("Unity button %d caption = %q, %v; want %q", id, got, ok, expected)
		}
		if !iaIsUnityButton(id) {
			t.Errorf("Unity button %d is not recognized as an owner-drawn button", id)
		}
	}
}

func TestUnityNavigationCaptionsDoNotContainPlaceholder(t *testing.T) {
	for id, expected := range map[int]string{300:"REN'PY",301:"RPG",302:"WEB",303:"GODOT",304:"UNITY",305:"+"} {
		got, ok := iaNavigationCaption(id)
		if !ok || got != expected {
			t.Errorf("navigation button %d = %q, %v; want %q", id, got, ok, expected)
		}
	}
}


func TestUnityRestoreGateRequiresConfirmedGameExit(t *testing.T) {
	cases := []struct {
		name string
		active, launched, exited, busy, restoring, copySelected bool
		want bool
	}{
		{name:"active game running", active:true, launched:true, exited:false, copySelected:true, want:false},
		{name:"worker lost while game still running", active:false, launched:true, exited:false, copySelected:true, want:false},
		{name:"active session game exited", active:true, launched:true, exited:true, copySelected:true, want:true},
		{name:"worker lost but process exit confirmed", active:false, launched:true, exited:true, copySelected:true, want:true},
		{name:"cancelled before launch", active:false, launched:false, exited:false, copySelected:true, want:true},
		{name:"busy operation", active:false, launched:false, exited:false, busy:true, copySelected:true, want:false},
		{name:"already restoring", active:false, launched:false, exited:false, restoring:true, copySelected:true, want:false},
		{name:"no copy selected", active:false, launched:false, exited:false, copySelected:false, want:false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got := iaUnityCanRestore(tc.active, tc.launched, tc.exited, tc.busy, tc.restoring, tc.copySelected)
			if got != tc.want { t.Fatalf("iaUnityCanRestore() = %v, want %v", got, tc.want) }
		})
	}
}

func TestUnityCopySelectionWaitsForRestoreAndGameExit(t *testing.T) {
	if !iaUnityCanSelectCopy(true, false, false, false, false, false) {
		t.Fatal("idle Unity tab should allow selecting a copy")
	}
	for _, state := range [][6]bool{
		{true, true, false, false, false, false},
		{true, false, true, false, false, false},
		{true, false, false, true, false, false},
		{true, false, false, true, true, true},
	} {
		if iaUnityCanSelectCopy(state[0], state[1], state[2], state[3], state[4], state[5]) {
			t.Fatalf("copy selection must be blocked for state %v", state)
		}
	}
}

func TestUnityDiagnosticStderrRedactsLocalPathsAndSessionTokens(t *testing.T) {
	raw := "Traceback (most recent call last):\n  File \"C:\\Users\\Private\\UnityR1\\worker_entry.py\", line 10\nIA_UNITY_E1_TOKEN=secret-token\nModuleNotFoundError: No module named 'ctranslate2'\n"
	got := iaUnitySafeStderr(raw)
	if strings.Contains(got, "Private") || strings.Contains(got, "secret-token") {
		t.Fatalf("stderr diagnostic leaked local path or token: %q", got)
	}
	if !strings.Contains(got, "ModuleNotFoundError") {
		t.Fatalf("stderr diagnostic lost useful failure reason: %q", got)
	}
}
