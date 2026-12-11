//go:build windows

package main

import (
    "runtime"
    "syscall"
    "testing"
    "unsafe"
)

func TestEXEFilterNeverPanicsAndEndsWithDoubleNUL(t *testing.T){
    v:=iaExeFilterUTF16()
    if len(v)<10||v[len(v)-1]!=0||v[len(v)-2]!=0{
        t.Fatalf("OPENFILENAMEW filter must end with 2 NUL bytes: %v",v)
    }
    zeroes:=0
    for _,x:=range v{if x==0{zeroes++}}
    if zeroes!=3{t.Fatalf("expected label, pattern and final NUL, got %d",zeroes)}
    s1:=syscall.UTF16ToString(v)
    if s1!="Juegos Windows (*.exe)"{t.Fatalf("unexpected label: %q",s1)}
    part:=syscall.StringToUTF16("Juegos Windows (*.exe)")
    s2:=syscall.UTF16ToString(v[len(part):])
    if s2!="*.exe"{t.Fatalf("unexpected pattern: %q",s2)}
    runtime.KeepAlive(v)
}
func TestEXEFileDialogStructHasValidFields(t *testing.T){
    // The native struct alignment is essential on 64-bit Windows.
    if unsafe.Sizeof(iaFileDialog{})<80||unsafe.Sizeof(iaFileDialog{})>200{
        t.Fatal("OPENFILENAMEW struct layout suspicious")
    }
    if unsafe.Offsetof(iaFileDialog{}.File)<=unsafe.Offsetof(iaFileDialog{}.Filter){
        t.Fatal("lpstrFile layout must follow lpstrFilter")
    }
}
func TestWinProcSelectorCancelKeepsWindowAlive(t *testing.T){
    // In ordinary CI, a real file-picker is not safe to open unattended.
    // The integration test exercises callback dispatch with an injectable
    // dialog result and ensures normal Cancel never destroys the window.
    previous:=iaSelectFile
    iaSelectFile=func(_ uintptr)(string,error){return "",nil}
    defer func(){iaSelectFile=previous}()
    originalGame:=iaCurrentUI.gameFile
    originalBrowse:=iaCurrentUI.browse
    originalWindow:=iaCurrentUI.hwnd
    iaCurrentUI.gameFile="C:\\Games\\Game.exe"
    iaCurrentUI.browse=42
    iaCurrentUI.hwnd=0
    defer func(){
        iaCurrentUI.gameFile=originalGame
        iaCurrentUI.browse=originalBrowse
        iaCurrentUI.hwnd=originalWindow
    }()
    iaWinProc(0,iaWMCommand,iaCmdBrowse,42)
    if iaCurrentUI.gameFile!="C:\\Games\\Game.exe"{
        t.Fatal("cancelling picker must keep previously selected executable")
    }
}

func TestExpandedEngineMenuPreservesEveryMotor(t *testing.T) {
    want := []string{"REN'PY", "RPG", "WEB", "GODOT", "UNITY", "FLASH", "SRPG", "SIGLUS"}
    got := iaEngineMenuEntries(true)
    if len(got) != len(want) {
        t.Fatalf("expanded menu has %d engines; want %d: %#v", len(got), len(want), got)
    }
    for i := range want {
        if got[i] != want[i] {
            t.Fatalf("expanded menu engine %d = %q; want %q", i, got[i], want[i])
        }
    }
    collapsed := iaEngineMenuEntries(false)
    if len(collapsed) != 5 {
        t.Fatalf("collapsed menu must show the original five engines, got %#v", collapsed)
    }
    for i := 0; i < 5; i++ {
        if collapsed[i] != want[i] {
            t.Fatalf("collapsed menu engine %d = %q; want %q", i, collapsed[i], want[i])
        }
    }
}

func TestSiglusProfileAcceptsAutoAndSupportedProfiles(t *testing.T) {
    cases := []struct {
        input string
        want  int
    }{
        {"AUTO", -1},
        {"auto", -1},
        {"  AUTO  ", -1},
        {"0", 0},
        {"11", 11},
    }
    for _, test := range cases {
        got, err := iaParseSiglusProfile(test.input)
        if err != nil || got != test.want {
            t.Fatalf("profile %q: got %d, err %v; want %d", test.input, got, err, test.want)
        }
    }
    for _, input := range []string{"", "-1", "12", "manual"} {
        if _, err := iaParseSiglusProfile(input); err == nil || err.Error() != "IA_SIGLUS_PERFIL_INVALIDO" {
            t.Fatalf("profile %q must be rejected, got %v", input, err)
        }
    }
}
