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
        iaCmdMenuVisualNovel: "VISUAL NOVEL",
        iaCmdMenuBGI: "BGI",
        iaCmdMenuSoftpal: "SOFTPAL",
        iaCmdMenuCat: "CATSYSTEM2",
        iaCmdMenuQLIE: "QLIE",
        iaCmdMenuMAGES: "MAGES",
        iaCmdMenuREALLIVE: "REALLIVE",
        iaCmdMenuTYRANO: "TYRANO",
        iaCmdMenuNEXAS: "NEXAS",
        iaCmdMenuMore: "+",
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
        {iaCmdMenuVisualNovel, iaUI{visualNovelActive:true}},
        {iaCmdMenuBGI, iaUI{bgiActive:true}},
        {iaCmdMenuSoftpal, iaUI{softpalActive:true}},
        {iaCmdMenuCat, iaUI{catActive:true}},
        {iaCmdMenuQLIE, iaUI{qlieActive:true}},
        {iaCmdMenuMAGES, iaUI{magesActive:true}},
        {iaCmdMenuREALLIVE, iaUI{realliveActive:true}},
        {iaCmdMenuTYRANO, iaUI{tyranoActive:true}},
        {iaCmdMenuNEXAS, iaUI{nexasActive:true}},
    }
    for i := range cases {
        test := &cases[i]
        if !iaNavigationActive(test.id, &test.ui) {
            t.Fatalf("engine button %d must be active for its own page", test.id)
        }
        if iaNavigationActive(iaCmdMenuRPG, &test.ui) {
            t.Fatalf("RPG must not appear active while engine button %d is selected", test.id)
        }
    }
}

func TestEngineMenuLayoutUsesTwoColumnsAndKeepsSiglusBesideRenpy(t *testing.T) {
    layout := iaEngineMenuLayout()
    if len(layout) != 18 {
        t.Fatalf("expected seventeen engines plus the disabled add placeholder, got %d: %#v", len(layout), layout)
    }
    byName := map[string]iaEngineMenuItem{}
    for _, item := range layout {
        if _, exists := byName[item.Label]; exists {
            t.Fatalf("duplicate menu label %q", item.Label)
        }
        byName[item.Label] = item
    }
    siglus, ok := byName["SIGLUS"]
    if !ok { t.Fatal("SIGLUS is missing") }
    renpy, ok := byName["REN'PY"]
    if !ok { t.Fatal("REN'PY is missing") }
    if siglus.X != 20 || renpy.X != 200 || siglus.Y != renpy.Y {
        t.Fatalf("SIGLUS must be in the first column beside REN'PY: Siglus=%#v RenPy=%#v", siglus, renpy)
    }
    rightOrder := []string{"REN'PY", "RPG", "WEB", "GODOT", "UNITY", "FLASH", "SRPG", "+"}
    for i, label := range rightOrder {
        item, exists := byName[label]
        if !exists { t.Fatalf("right column is missing %s", label) }
        if item.X != 200 || item.Y != 127+i*70 {
            t.Fatalf("%s has wrong right-column position: %#v", label, item)
        }
    }
    if visualNovel, exists := byName["VISUAL NOVEL"]; !exists || visualNovel.Command != iaCmdMenuVisualNovel || visualNovel.X != 20 || visualNovel.Y != 197 {
        t.Fatalf("VISUAL NOVEL must remain below SIGLUS in first column: %#v", visualNovel)
    }
    if bgi, exists := byName["BGI"]; !exists || bgi.Command != iaCmdMenuBGI || bgi.X != 20 || bgi.Y != 267 {
        t.Fatalf("BGI must occupy the empty first-column slot below Visual Novel: %#v", bgi)
    }
    if softpal, exists := byName["SOFTPAL"]; !exists || softpal.Command != iaCmdMenuSoftpal || softpal.X != 20 || softpal.Y != 337 || softpal.Disabled {
        t.Fatalf("SOFTPAL must occupy the fourth first-column slot beneath BGI: %#v", softpal)
    }
    if cat,exists:=byName["CATSYSTEM2"];!exists||cat.Command!=iaCmdMenuCat||cat.X!=20||cat.Y!=407||cat.Disabled{t.Fatalf("CatSystem2 wrong slot: %#v",cat)}
    if q,ok:=byName["QLIE"];!ok||q.X!=20||q.Y!=477||q.Disabled||q.Command!=iaCmdMenuQLIE{t.Fatalf("QLIE wrong slot: %#v",q)}
    if m,ok:=byName["MAGES"];!ok||m.X!=20||m.Y!=547||m.Disabled||m.Command!=iaCmdMenuMAGES{t.Fatalf("MAGES wrong slot: %#v",m)}
    if r,ok:=byName["REALLIVE"];!ok||r.X!=20||r.Y!=617||r.Disabled||r.Command!=iaCmdMenuREALLIVE{t.Fatalf("REALLIVE wrong slot: %#v",r)}
    if t16,ok:=byName["TYRANO"];!ok||t16.X!=20||t16.Y!=687||t16.Disabled||t16.Command!=iaCmdMenuTYRANO{t.Fatalf("TYRANO wrong slot: %#v",t16)}
    if n,ok:=byName["NEXAS"];!ok||n.X!=20||n.Y!=757||n.Disabled||n.Command!=iaCmdMenuNEXAS{t.Fatalf("NEXAS wrong slot: %#v",n)}
    if plus := byName["+"]; !plus.Disabled || plus.Command != iaCmdMenuMore {
        t.Fatalf("+ must remain a disabled placeholder, got %#v", plus)
    }
}

func TestSoftpalOwnerDrawCaptions(t *testing.T) {
    labels:=map[int]string{
        iaCmdSoftpalBrowse:"EXE",
        iaCmdSoftpalInstall:"INSTALAR IA TRADUCTORA",
        iaCmdSoftpalStatus:"Estado / Diagnóstico",
        iaCmdSoftpalRestore:"Restaurar SoftPAL",
    }
    for id,expected:=range labels{
        if !iaIsSoftpalButton(id){t.Fatalf("SoftPAL command %d missing ownerdraw registration",id)}
        if caption,ok:=iaSoftpalButtonCaption(id);!ok||caption!=expected{
            t.Fatalf("SoftPAL command %d caption=%q enabled=%v want %q",id,caption,ok,expected)
        }
    }
    if _,ok:=iaSoftpalButtonCaption(iaCmdBGIInstall);ok{
        t.Fatal("SoftPAL must not override the independent BGI command caption")
    }
}

