//go:build windows

package main

import (
    "bytes"
    "os"
    "os/exec"
    "path/filepath"
    "testing"
)

// Exercise the actual GUI installer and its receipt with a disposable game.
// The fixture contains only a sleep loop, never a user's executable.
func TestVisualNovelPackagedRoundTrip(t *testing.T) {
    path := os.Getenv("IA_VISUAL_NOVEL_PACKAGE")
    if path == "" {
        t.Skip("requires the assembled Windows package")
    }
    pkg, err := readPackage(path)
    if err != nil { t.Fatal(err) }
    defer pkg.Close()
    root := t.TempDir()
    write := func(name, text string) {
        file := filepath.Join(root, name)
        if err := os.MkdirAll(filepath.Dir(file), 0700); err != nil { t.Fatal(err) }
        if err := os.WriteFile(file, []byte(text), 0600); err != nil { t.Fatal(err) }
    }
    read := func(name string) []byte {
        raw, err := os.ReadFile(filepath.Join(root, name))
        if err != nil { t.Fatal(err) }
        return raw
    }
    original := `<html><script src="data/ENGINE.js"></script><script src="data/lib/boot.js"></script><script src="data/SCRIPTS.js"></script><body>fixture</body></html>`
    write("index.html", original)
    write("nw.dll", "fixture")
    write("node.dll", "fixture")
    write("data/lib/boot.js", "// fixture")
    write("data/lib/live2d.min.js", "// fixture")
    write("data/ENGINE.js", "window.Renderer=function(){};window.Renderer_Canvas=function(){};")
    write("data/SCRIPTS.js", "// com.degica.vnm.default Component_MessageTextRenderer Component_MessageBehavior.prototype.showMessage commandShowChoice commandShowChoices")
    write("fixture.go", "package main\nimport \"time\"\nfunc main(){time.Sleep(20*time.Second)}\n")
    game := filepath.Join(root, "Game.exe")
    if out, err := exec.Command("go","build","-ldflags","-H=windowsgui","-o",game,filepath.Join(root,"fixture.go")).CombinedOutput(); err != nil {
        t.Fatalf("fixture: %v %s", err, out)
    }
    before := visualNovelSHA256(read("Game.exe"))
    if _, err := detectVisualNovelMaker(game); err != nil { t.Fatal(err) }
    for i:=0; i<2; i++ {
        if err := visualNovelInstallPackage(root, "Game.exe", pkg); err != nil { t.Fatalf("install %d: %v", i, err) }
        if bytes.Count(read("index.html"), []byte(visualNovelScriptTag)) != 1 { t.Fatal("duplicate or absent bridge") }
    }
    if _, err := detectVisualNovelMaker(filepath.Join(root, "Visual Novel IA.exe")); err == nil { t.Fatal("launcher accepted as its own game") }
    cmd := exec.Command("python","../../tests/probe_visual_novel_real_worker.py","--installed",root)
    out, err := cmd.CombinedOutput()
    t.Log(string(out))
    if err != nil { t.Fatal(err) }
    memory := "IA Traductora/.local/VisualNovel/cache/translation-memory-v2.sqlite3"
    saved := visualNovelSHA256(read(memory))
    if err := visualNovelRestoreSidecar(root); err != nil { t.Fatal(err) }
    if string(read("index.html"))!=original || visualNovelSHA256(read("Game.exe"))!=before || visualNovelSHA256(read(memory))!=saved {
        t.Fatal("changed original files or lost Visual Novel memory")
    }
    for _, name := range []string{"IA Traductora/.local/Rpg", "IA Traductora/.local/SiglusBeta", "Visual Novel IA.exe", visualNovelReceiptName, visualNovelBridgeRelative, "IA Traductora/.local/VisualNovel/engine/IATraductora.exe"} {
        if _, err := os.Lstat(filepath.Join(root,name)); !os.IsNotExist(err) { t.Fatalf("unexpected %s", name) }
    }
    if err := visualNovelInstallPackage(root, "Game.exe", pkg); err != nil { t.Fatalf("reinstall: %v", err) }
    if visualNovelSHA256(read(memory)) != saved { t.Fatal("reinstall changed memory") }
    if err := visualNovelRestoreSidecar(root); err != nil { t.Fatal(err) }
    t.Log("IA_VISUAL_NOVEL_REAL_INSTALL_TRANSLATE_RESTORE_PASS")
}

func TestVisualNovelPackagedRenderer(t *testing.T) {
    path, runtime := os.Getenv("IA_VISUAL_NOVEL_PACKAGE"), os.Getenv("IA_VISUAL_NOVEL_NW")
    if path == "" || runtime == "" {
        t.Skip("needs a verified Windows package and NW.js")
    }
    pkg, err := readPackage(path)
    if err != nil { t.Fatal(err) }
    defer pkg.Close()
    root := t.TempDir()
    run := func(args ...string) {
        t.Helper()
        command := append([]string{"../../tests/probe_visual_novel_nw.py", root}, args...)
        out, err := exec.Command("python", command...).CombinedOutput()
        t.Log(string(out))
        if err != nil { t.Fatal(err) }
    }
    run("--prepare",runtime)
    game := filepath.Join(root, "Game.exe")
    if _, err := detectVisualNovelMaker(game); err != nil { t.Fatal(err) }
    read := func(name string) []byte {
        raw, err := os.ReadFile(filepath.Join(root, name))
        if err != nil { t.Fatal(err) }
        return raw
    }
    original := read("index.html")
    if err := visualNovelInstallPackage(root, "Game.exe", pkg); err != nil { t.Fatal(err) }
    run()
    if err := visualNovelRestoreSidecar(root); err != nil { t.Fatal(err) }
    if !bytes.Equal(original,read("index.html")) { t.Fatal("NW.js loader changed") }
    if _, err := os.Lstat(filepath.Join(root,"IA Traductora",".local","Rpg")); !os.IsNotExist(err) {
        t.Fatal("unexpected RPG files in Visual Novel fixture")
    }
}
