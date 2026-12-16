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


// Exercise the real package installer, launcher, worker and OPUS endpoint with
// the same unpacked Electron resources/app layout used by supported VNM games.
func TestVisualNovelPackagedElectronRoundTrip(t *testing.T) {
    path := os.Getenv("IA_VISUAL_NOVEL_PACKAGE")
    if path == "" { t.Skip("requires the assembled Windows package") }
    pkg, err := readPackage(path)
    if err != nil { t.Fatal(err) }
    defer pkg.Close()
    root := t.TempDir()
    app := filepath.Join(root,"resources","app")
    write := func(name, text string) {
        file := filepath.Join(app, name)
        if err := os.MkdirAll(filepath.Dir(file),0700); err != nil { t.Fatal(err) }
        if err := os.WriteFile(file,[]byte(text),0600); err != nil { t.Fatal(err) }
    }
    original := `<!doctype html><html><head><script src="data/ENGINE.js"></script><script src="data/SCRIPTS.js"></script></head><body>electron fixture</body></html>`
    write("index.html",original)
    write("package.json",`{"name":"vnm-electron-fixture","main":"main.js"}`)
    write("main.js",`const {app,BrowserWindow}=require('electron');new BrowserWindow({webPreferences:{nodeIntegration:true,contextIsolation:false}}).loadFile('index.html');`)
    write("data/ENGINE.js","window.Renderer=function(){};window.Renderer_Canvas=function(){};")
    write("data/SCRIPTS.js","com.degica.vnm.default Component_MessageTextRenderer Component_MessageBehavior.prototype.showMessage commandShowChoice commandShowChoices")
    write("data/lib/boot.js","// Electron VNM fixture")
    for name, data := range map[string]string{
        "icudtl.dat":"icu fixture",
        "v8_context_snapshot.bin":"v8 fixture",
    } {
        if err := os.WriteFile(filepath.Join(root,name),[]byte(data),0600); err != nil { t.Fatal(err) }
    }
    gameSource := filepath.Join(root,"fixture.go")
    if err := os.WriteFile(gameSource,[]byte("package main\nimport \"time\"\nfunc main(){time.Sleep(20*time.Second)}\n"),0600); err != nil { t.Fatal(err) }
    game := filepath.Join(root,"Game.exe")
    if out,err:=exec.Command("go","build","-ldflags","-H=windowsgui","-o",game,gameSource).CombinedOutput();err!=nil {
        t.Fatalf("Electron host fixture: %v %s",err,out)
    }
    before := visualNovelSHA256(mustReadVisualNovelTest(t,game))
    detection,err:=detectVisualNovelMaker(game)
    if err!=nil { t.Fatal(err) }
    if detection.ContentRoot!=app || detection.Renderer!="Degica Visual Novel Maker / Electron" {
        t.Fatalf("unexpected Electron profile: %#v",detection)
    }
    for i:=0;i<2;i++ {
        if err:=visualNovelInstallPackageAt(root,detection.ContentRoot,"Game.exe",pkg);err!=nil {
            t.Fatalf("Electron install %d: %v",i,err)
        }
    }
    if _,err:=os.Lstat(filepath.Join(root,"index.html"));!os.IsNotExist(err) {
        t.Fatal("Electron install modified the wrong root index.html")
    }
    installed,err:=os.ReadFile(filepath.Join(app,"index.html"));if err!=nil{t.Fatal(err)}
    if bytes.Count(installed,[]byte(visualNovelScriptTag))!=1 { t.Fatal("Electron bridge was not injected exactly once") }

    cmd:=exec.Command("python","../../tests/probe_visual_novel_real_worker.py","--installed",root,"--electron")
    out,err:=cmd.CombinedOutput()
    t.Log(string(out))
    if err!=nil { t.Fatal(err) }

    memory:=filepath.Join(root,"IA Traductora",".local","VisualNovel","cache","translation-memory-v2.sqlite3")
    saved:=visualNovelSHA256(mustReadVisualNovelTest(t,memory))
    if err:=visualNovelRestoreSidecar(root);err!=nil{t.Fatal(err)}
    restored,err:=os.ReadFile(filepath.Join(app,"index.html"));if err!=nil{t.Fatal(err)}
    if !bytes.Equal(restored,[]byte(original)) || visualNovelSHA256(mustReadVisualNovelTest(t,game))!=before {
        t.Fatal("Electron restore changed the original game or loader")
    }
    if visualNovelSHA256(mustReadVisualNovelTest(t,memory))!=saved { t.Fatal("Electron restore lost Visual Novel memory") }
    for _,name:=range []string{"Visual Novel IA.exe",visualNovelReceiptName,"resources/app/data/IATraductora","IA Traductora/.local/VisualNovel/engine/IATraductora.exe"} {
        if _,err:=os.Lstat(filepath.Join(root,name));!os.IsNotExist(err){t.Fatalf("unexpected leftover %s",name)}
    }
    if err:=visualNovelInstallPackageAt(root,detection.ContentRoot,"Game.exe",pkg);err!=nil{t.Fatalf("Electron reinstall: %v",err)}
    if visualNovelSHA256(mustReadVisualNovelTest(t,memory))!=saved{t.Fatal("Electron reinstall changed memory")}
    if err:=visualNovelRestoreSidecar(root);err!=nil{t.Fatal(err)}
    t.Log("IA_VISUAL_NOVEL_ELECTRON_REAL_INSTALL_OPUS_RESTORE_PASS")
}

func mustReadVisualNovelTest(t *testing.T,path string) []byte {
    t.Helper()
    raw,err:=os.ReadFile(path)
    if err!=nil{t.Fatal(err)}
    return raw
}
