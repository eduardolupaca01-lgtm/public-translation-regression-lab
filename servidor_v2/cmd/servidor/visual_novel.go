package main

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
)

const (
	visualNovelEngineFile = "data/ENGINE.js"
	visualNovelScriptsFile = "data/SCRIPTS.js"
)

// visualNovelDetection describes a verified Visual Novel Maker deployment.
// Detection is read-only: it never edits the selected game.
type visualNovelDetection struct {
	Root string
	Engine string
	Scripts string
	Renderer string
}

func visualNovelRegularFile(root, relative string, max int64) (string, error) {
	path := filepath.Join(root, filepath.FromSlash(relative))
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || info.Size() <= 0 || info.Size() > max {
		return "", errors.New("IA_VISUAL_NOVEL_RESOURCE_INVALID")
	}
	return path, nil
}

func visualNovelReadMarker(root, relative string, max int64) (string, error) {
	path, err := visualNovelRegularFile(root, relative, max)
	if err != nil { return "", err }
	raw, err := os.ReadFile(path)
	if err != nil { return "", errors.New("IA_VISUAL_NOVEL_RESOURCE_UNREADABLE") }
	return string(raw), nil
}

// Stage 1 is deliberately read-only; later installer work gets its own receipt and rollback contract.
// detectVisualNovelMaker accepts the observed Degica Visual Novel Maker
// Windows/NW.js layout, not arbitrary games that happen to contain JavaScript.
// The detector requires the HTML loader, VNM runtime, command scripts,
// message/choice APIs, and NW.js native runtime files.
func detectVisualNovelMaker(selectedEXE string) (visualNovelDetection, error) {
	var result visualNovelDetection
	absolute, err := filepath.Abs(selectedEXE)
	if err != nil { return result, errors.New("IA_VISUAL_NOVEL_EXE_INVALID") }
	info, err := os.Lstat(absolute)
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || !strings.EqualFold(filepath.Ext(absolute), ".exe") || strings.EqualFold(filepath.Base(absolute), "Visual Novel IA.exe") {
		return result, errors.New("IA_VISUAL_NOVEL_EXE_INVALID")
	}
	root := filepath.Dir(absolute)
	// The browser library is only statted. Recent x64 runtimes exceed 256 MiB.
    if _, err := visualNovelRegularFile(root, "nw.dll", 1<<30); err != nil {
        return result, err
    }
    resources := []string{"index.html", "data/lib/boot.js", "data/lib/live2d.min.js"}
    if _, err := os.Lstat(filepath.Join(root, "node.dll")); os.IsNotExist(err) {
        // NW.js distributions with Node built in ship Chromium resources.
        resources = append(resources, "package.json", "icudtl.dat", "resources.pak")
    } else {
        resources = append(resources, "node.dll")
    }
    for _, relative := range resources {
		if _, err := visualNovelRegularFile(root, relative, 256<<20); err != nil {
			return result, err
		}
	}
	html, err := visualNovelReadMarker(root, "index.html", 1<<20)
	if err != nil { return result, err }
	htmlLower := strings.ToLower(html)
	if !strings.Contains(htmlLower, "data/engine.js") || !strings.Contains(htmlLower, "data/scripts.js") {
		return result, errors.New("IA_VISUAL_NOVEL_LOADER_MISMATCH")
	}
	engine, err := visualNovelReadMarker(root, visualNovelEngineFile, 16<<20)
	if err != nil { return result, err }
	engineLower := strings.ToLower(engine)
	if !strings.Contains(engineLower, "window.renderer") || !strings.Contains(engineLower, "renderer_canvas") {
		return result, errors.New("IA_VISUAL_NOVEL_ENGINE_SIGNATURE_MISMATCH")
	}
	scripts, err := visualNovelReadMarker(root, visualNovelScriptsFile, 64<<20)
	if err != nil { return result, err }
	scriptsLower := strings.ToLower(scripts)
	for _, marker := range []string{
		"com.degica.vnm.default",
		"component_messagetextrenderer",
		"component_messagebehavior.prototype.showmessage",
		"commandshowchoice",
		"commandshowchoices",
	} {
		if !strings.Contains(scriptsLower, marker) {
			return result, errors.New("IA_VISUAL_NOVEL_SCRIPT_SIGNATURE_MISMATCH")
		}
	}
	return visualNovelDetection{
		Root: root,
		Engine: filepath.Join(root, filepath.FromSlash(visualNovelEngineFile)),
		Scripts: filepath.Join(root, filepath.FromSlash(visualNovelScriptsFile)),
		Renderer: "Degica Visual Novel Maker / NW.js",
	}, nil
}
