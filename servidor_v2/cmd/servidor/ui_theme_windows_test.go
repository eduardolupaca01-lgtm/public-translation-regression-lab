//go:build windows

package main

import "testing"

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
		iaCmdUnityOriginalBrowse: "EXE ORIGINAL",
		iaCmdUnityCopyBrowse:    "COPIA EXE",
		iaCmdUnityInspect:       "2. DIAGNOSTICAR",
		iaCmdUnityStart:         "3. PREPARAR Y JUGAR",
		iaCmdUnityPlayNow:       "JUGAR AHORA",
		iaCmdUnityCancel:        "CANCELAR",
		iaCmdUnityStatus:        "ESTADO UNITY",
		iaCmdUnityRestore:       "RESTAURAR UNITY",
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
