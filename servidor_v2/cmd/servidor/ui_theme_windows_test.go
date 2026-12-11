//go:build windows

package main

import "testing"

func TestNavigationCaptionAndActiveState(t *testing.T) {
    want := map[int]string{
        iaCmdMenuRenpy: "REN'PY",
        iaCmdMenuRPG: "RPG",
        iaCmdMenuWEB: "WEB",
        iaCmdMenuGodot: "GODOT",
        iaCmdMenuUnity: "UNITY",
        iaCmdMenuFlash: "FLASH",
        iaCmdMenuSRPG: "SRPG",
        iaCmdMenuSiglus: "SIGLUS",
        iaCmdMenuMore: "+",
        iaCmdMenuLess: "−",
    }
    for id, expected := range want {
        got, ok := iaNavigationCaption(id)
        if !ok || got != expected {
            t.Fatalf("navigation button %d = %q, %v; want %q", id, got, ok, expected)
        }
    }
    if !iaNavigationActive(iaCmdMenuRPG, &iaUI{}) {
        t.Fatal("RPG must remain the default active navigation section")
    }
    cases := []struct { id int; ui iaUI }{
        {iaCmdMenuRenpy, iaUI{renpyActive:true}},
        {iaCmdMenuWEB, iaUI{webActive:true}},
        {iaCmdMenuGodot, iaUI{godotActive:true}},
        {iaCmdMenuUnity, iaUI{unityRAActive:true}},
        {iaCmdMenuFlash, iaUI{flashActive:true}},
        {iaCmdMenuSRPG, iaUI{srpgActive:true}},
        {iaCmdMenuSiglus, iaUI{siglusActive:true}},
    }
    for _, test := range cases {
        if !iaNavigationActive(test.id, &test.ui) {
            t.Fatalf("engine button %d must be active for its own page", test.id)
        }
        if iaNavigationActive(iaCmdMenuRPG, &test.ui) {
            t.Fatalf("RPG must not appear active while engine button %d is selected", test.id)
        }
    }
}
