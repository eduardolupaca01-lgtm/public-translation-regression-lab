package main

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
)

const (
	visualNovelEngineFile = "data/ENGINE.js"
	visualNovelScriptsFile = "data/SCRIPTS.js"
)

type visualNovelDetection struct {
	Root        string
	ContentRoot string
	Engine      string
	Scripts     string
	Renderer    string
}

type visualNovelElectronPackage struct {
	Main string `json:"main"`
}

func visualNovelRegularFile(root, relative string, max int64) (string, error) {
	path := filepath.Join(root, filepath.FromSlash(relative))
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || info.Size() <= 0 || info.Size() > max {
		return "", errors.New("IA_VISUAL_NOVEL_RESOURCE_INVALID")
	}
	return path, nil
}

func visualNovelRegularDir(path string) error {
	info, err := os.Lstat(path)
	if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
		return errors.New("IA_VISUAL_NOVEL_RESOURCE_INVALID")
	}
	return nil
}

func visualNovelReadMarker(root, relative string, max int64) (string, error) {
	path, err := visualNovelRegularFile(root, relative, max)
	if err != nil {
		return "", err
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return "", errors.New("IA_VISUAL_NOVEL_RESOURCE_UNREADABLE")
	}
	return string(raw), nil
}

func visualNovelValidateContentRoot(contentRoot string) (visualNovelDetection, error) {
	var result visualNovelDetection
	if err := visualNovelRegularDir(contentRoot); err != nil {
		return result, err
	}
	for _, relative := range []string{"index.html", "data/lib/boot.js"} {
		if _, err := visualNovelRegularFile(contentRoot, relative, 256<<20); err != nil {
			return result, err
		}
	}
	html, err := visualNovelReadMarker(contentRoot, "index.html", 1<<20)
	if err != nil {
		return result, err
	}
	htmlLower := strings.ToLower(html)
	if !strings.Contains(htmlLower, "data/engine.js") || !strings.Contains(htmlLower, "data/scripts.js") {
		return result, errors.New("IA_VISUAL_NOVEL_LOADER_MISMATCH")
	}
	engine, err := visualNovelReadMarker(contentRoot, visualNovelEngineFile, 16<<20)
	if err != nil {
		return result, err
	}
	engineLower := strings.ToLower(engine)
	if !strings.Contains(engineLower, "window.renderer") || !strings.Contains(engineLower, "renderer_canvas") {
		return result, errors.New("IA_VISUAL_NOVEL_ENGINE_SIGNATURE_MISMATCH")
	}
	scripts, err := visualNovelReadMarker(contentRoot, visualNovelScriptsFile, 64<<20)
	if err != nil {
		return result, err
	}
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
	abs, err := filepath.Abs(contentRoot)
	if err != nil {
		return result, errors.New("IA_VISUAL_NOVEL_ROOT_INVALID")
	}
	return visualNovelDetection{
		ContentRoot: abs,
		Engine: filepath.Join(abs, filepath.FromSlash(visualNovelEngineFile)),
		Scripts: filepath.Join(abs, filepath.FromSlash(visualNovelScriptsFile)),
	}, nil
}

func visualNovelDetectElectronContent(root string) (visualNovelDetection, error) {
	var result visualNovelDetection
	resources := filepath.Join(root, "resources")
	appRoot := filepath.Join(resources, "app")
	if err := visualNovelRegularDir(resources); err != nil {
		return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_LAYOUT_INVALID")
	}
	if err := visualNovelRegularDir(appRoot); err != nil {
		return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_LAYOUT_INVALID")
	}
	pkgRaw, err := visualNovelReadMarker(appRoot, "package.json", 64<<10)
	if err != nil {
		return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_PACKAGE_INVALID")
	}
	var pkg visualNovelElectronPackage
	if json.Unmarshal([]byte(pkgRaw), &pkg) != nil || pkg.Main == "" ||
		filepath.IsAbs(pkg.Main) || filepath.Clean(pkg.Main) != pkg.Main ||
		pkg.Main == "." || pkg.Main == ".." ||
		strings.HasPrefix(pkg.Main, ".."+string(filepath.Separator)) ||
		strings.Contains(pkg.Main, ":") || strings.Contains(pkg.Main, "\\") {
		return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_PACKAGE_INVALID")
	}
	mainJS, err := visualNovelReadMarker(appRoot, filepath.ToSlash(pkg.Main), 4<<20)
	if err != nil {
		return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_MAIN_INVALID")
	}
	mainLower := strings.ToLower(strings.Join(strings.Fields(mainJS), ""))
	if !(strings.Contains(mainLower, "require('electron')") || strings.Contains(mainLower, "require(\"electron\")")) ||
		!strings.Contains(mainLower, "browserwindow") ||
		!strings.Contains(mainLower, "nodeintegration:true") ||
		!strings.Contains(mainLower, "contextisolation:false") ||
		!strings.Contains(mainLower, "loadfile('index.html')") {
		return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_RENDERER_UNAVAILABLE")
	}
	// Electron distributions carry Chromium/V8 runtime data beside Game.exe.
	if _, err := visualNovelRegularFile(root, "icudtl.dat", 128<<20); err != nil {
		return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_RUNTIME_INVALID")
	}
	if _, err := visualNovelRegularFile(root, "v8_context_snapshot.bin", 64<<20); err != nil {
		if _, fallbackErr := visualNovelRegularFile(root, "snapshot_blob.bin", 64<<20); fallbackErr != nil {
			return result, errors.New("IA_VISUAL_NOVEL_ELECTRON_RUNTIME_INVALID")
		}
	}
	result, err = visualNovelValidateContentRoot(appRoot)
	if err != nil {
		return visualNovelDetection{}, err
	}
	result.Renderer = "Degica Visual Novel Maker / Electron"
	return result, nil
}

// Detection is read-only. It recognizes the same VNM content in either an
// unpacked NW.js distribution or an unpacked Electron resources/app layout.
// Optional Live2D libraries are deliberately not used as engine identity.
func detectVisualNovelMaker(selectedEXE string) (visualNovelDetection, error) {
	var result visualNovelDetection
	absolute, err := filepath.Abs(selectedEXE)
	if err != nil {
		return result, errors.New("IA_VISUAL_NOVEL_EXE_INVALID")
	}
	info, err := os.Lstat(absolute)
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 ||
		!strings.EqualFold(filepath.Ext(absolute), ".exe") ||
		strings.EqualFold(filepath.Base(absolute), "Visual Novel IA.exe") {
		return result, errors.New("IA_VISUAL_NOVEL_EXE_INVALID")
	}
	exeFile, openErr := os.Open(absolute)
	if openErr != nil { return result, errors.New("IA_VISUAL_NOVEL_EXE_INVALID") }
	var mz [2]byte
	n, readErr := exeFile.Read(mz[:])
	_ = exeFile.Close()
	if readErr != nil || n != 2 || string(mz[:]) != "MZ" {
		return result, errors.New("IA_VISUAL_NOVEL_EXE_INVALID")
	}
	root := filepath.Dir(absolute)
	if _, err := visualNovelRegularFile(root, "nw.dll", 1<<30); err == nil {
		if _, err := visualNovelRegularFile(root, "node.dll", 256<<20); err == nil {
			result, contentErr := visualNovelValidateContentRoot(root)
			if contentErr == nil {
				result.Root = root
				result.Renderer = "Degica Visual Novel Maker / NW.js"
				return result, nil
			}
			return visualNovelDetection{}, contentErr
		}
	}
	result, err = visualNovelDetectElectronContent(root)
	if err != nil {
		return visualNovelDetection{}, err
	}
	result.Root = root
	return result, nil
}
