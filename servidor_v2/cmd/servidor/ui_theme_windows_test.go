//go:build windows

package main

import "testing"

func TestRPGActionsRemainIsolatedFromSIGLUSPage(t *testing.T) {
    ui := &iaUI{gameFile: "C:\\Games\\Game.exe", siglusActive: true}
    if iaRPGActionAllowed(ui, iaCmdInstall) ||
        iaRPGActionAllowed(ui, iaCmdRecover) ||
        iaRPGActionAllowed(ui, iaCmdClone) {
        t.Fatal("RPG installation actions must not run while the SIGLUS page is active")
    }
}

func TestNavigationCaptionAndActiveState(t *testing.T) {
    for id, expected := range map[int]string{
        300: "REN'PY",
        301: "RPG",
        302: "WEB",
        303: "GODOT",
        304: "UNITY",
        305: "SIGLUS",
    } {
        got, ok := iaNavigationCaption(id)
        if !ok || got != expected {
            t.Fatalf("navigation button %d = %q, %v; want %q", id, got, ok, expected)
        }
    }
    if !iaNavigationActive(301, &iaUI{}) {
        t.Fatal("RPG must remain the default active navigation section")
    }
    if !iaNavigationActive(304, &iaUI{unityRAActive: true}) || iaNavigationActive(301, &iaUI{unityRAActive: true}) {
        t.Fatal("Unity RA must highlight only the fifth section")
    }
    if !iaNavigationActive(303, &iaUI{godotActive: true}) {
        t.Fatal("Godot navigation must highlight while Godot is active")
    }
    if !iaNavigationActive(305, &iaUI{siglusActive: true}) ||
        iaNavigationActive(301, &iaUI{siglusActive: true}) {
        t.Fatal("SIGLUS navigation must highlight only the SIGLUS page")
    }
}
