package main

import (
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	flashra "servidor-v2/flash_ra"
	"strings"
)

var flashWorkerPin string

var flashAssets = map[string]string{"runtime/ruffle.exe": "flash-ra/ruffle.exe", "runtime/LICENSE.md": "flash-ra/LICENSE.md", "adapter.swf": "flash-ra/adapter.swf", "adapter-avm1.swf": "flash-ra/adapter-avm1.swf", flashra.Launcher: "flash-ra/launcher.exe", "engine/IATraductora.exe": "IATraductora.exe"}

func flashPackageAssets(p *packageReader) (map[string]flashra.Asset, error) {
	for n, h := range flashra.BuiltPins {
		if p.manifest.Files["flash-ra/"+n] != h {
			return nil, flashra.Error("PACKAGE_PIN")
		}
	}
	if len(flashra.BuiltPins) != 4 {
		return nil, flashra.Error("ADAPTER_NOT_BUILT")
	}
	if len(flashWorkerPin) != 64 || p.manifest.Files["IATraductora.exe"] != flashWorkerPin {
		return nil, flashra.Error("WORKER_PIN")
	}
	out := map[string]flashra.Asset{}
	names := map[string]string{}
	for a, b := range flashAssets {
		names[a] = b
	}
	for _, lang := range []string{"opus_en_es", "opus_ja_es"} {
		for _, n := range flashra.ModelFiles {
			names["engine/models/"+lang+"/"+n] = "models/" + lang + "/" + n
		}
	}
	for name, pkgName := range names {
		z := p.files[pkgName]
		if z == nil || len(p.manifest.Files[pkgName]) != 64 {
			return nil, flashra.Error("PACKAGE_MISSING")
		}
		out[name] = flashra.Asset{SHA: p.manifest.Files[pkgName], Size: int64(z.UncompressedSize64), Open: z.Open}
	}
	return out, nil
}
func flashCommand(action, selected, payload string) (string, error) {
	abs, e := filepath.Abs(selected)
	if e != nil {
		return "", flashra.Error("PATH")
	}
	game := filepath.Dir(abs)
	switch action {
	case "inspect":
		p, e := flashra.Inspect(abs)
		if e != nil {
			return "", e
		}
		return p.Summary(), nil
	case "status":
		return flashra.Status(abs), nil
	case "restore":
		if e = flashra.Restore(game); e != nil {
			return "", e
		}
		return "[FLASH_RESTORED] Archivos propios retirados. Memoria y partidas conservadas.", nil
	case "play":
		return "[FLASH_SESSION_ENDED]", flashPlay(game)
	case "install":
		if payload == "" {
			payload, e = os.Executable()
			if e != nil {
				return "", flashra.Error("PACKAGE_MISSING")
			}
		}
		p, e := readPackage(payload)
		if e != nil {
			return "", flashra.Error("PACKAGE_INVALID")
		}
		defer p.Close()
		assets, e := flashPackageAssets(p)
		if e != nil {
			return "", e
		}
		if e = flashra.Install(abs, assets); e != nil {
			return "", e
		}
		return flashra.Status(abs), nil
	default:
		return "", flashra.Error("ACTION_INVALID")
	}
}
func flashPlay(game string) (err error) {
	flashra.RecordLaunch(game, "launcher-started")
	defer func() {
		if err != nil {
			flashra.RecordLaunch(game, flashra.SafeCode(err))
		}
	}()
	r, e := flashra.Verify(game)
	if e != nil {
		return e
	}
	if len(flashWorkerPin) != 64 || r.Files["engine/IATraductora.exe"] != flashWorkerPin {
		return flashra.Error("WORKER_PIN")
	}
	for n, h := range flashra.BuiltPins {
		key := n
		if n != "adapter.swf" && n != "adapter-avm1.swf" {
			key = "runtime/" + n
		}
		if r.Files[key] != h {
			return flashra.Error("RUNTIME_PIN")
		}
	}
	if len(flashra.BuiltPins) != 4 {
		return flashra.Error("ADAPTER_NOT_BUILT")
	}
	worker := filepath.Join(game, filepath.FromSlash(flashra.Folder), "engine", "IATraductora.exe")
	c := exec.Command(worker, "--flash-ra-root", game)
	c.Dir = game
	flashHideProcess(c)
	flashra.RecordLaunch(game, "worker-starting")
	if e = c.Run(); e != nil {
		return flashra.Error("WORKER_EXITED_CHECK_STATUS")
	}
	flashra.RecordLaunch(game, "worker-finished")
	return nil
}
func flashEntrypoint() bool {
	self, _ := os.Executable()
	args := os.Args[1:]
	if (len(args) == 0 || (len(args) == 1 && args[0] == "--compatibilidad-flash")) && strings.EqualFold(filepath.Base(self), flashra.Launcher) {
		if len(args) == 1 {
			_ = os.Setenv("IA_FLASH_DIRECT_ROOT", "1")
		} else {
			_ = os.Unsetenv("IA_FLASH_DIRECT_ROOT")
		}
		e := flashPlay(filepath.Dir(self))
		if e != nil {
			flashShowError(flashra.SafeCode(e))
			os.Exit(1)
		}
		return true
	}
	has := false
	for _, a := range args {
		if strings.HasPrefix(a, "--flash-") {
			has = true
		}
	}
	if !has {
		return false
	}
	fs := flag.NewFlagSet("Flash RA03", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	game := fs.String("game", "", "")
	pkg := fs.String("package", "", "")
	flags := map[string]*bool{}
	for _, a := range []string{"inspect", "status", "install", "restore", "play"} {
		flags[a] = fs.Bool("flash-"+a, false, "")
	}
	e := fs.Parse(args)
	count := 0
	action := ""
	for a, b := range flags {
		if *b {
			count++
			action = a
		}
	}
	if e != nil || count != 1 || *game == "" || fs.NArg() != 0 || (*pkg != "" && action != "install") {
		fmt.Fprintln(os.Stderr, "FLASH_ARGUMENTS_INVALID")
		os.Exit(1)
	}
	result, e := flashCommand(action, *game, *pkg)
	if e != nil {
		fmt.Fprintln(os.Stderr, flashra.SafeCode(e))
		os.Exit(1)
	}
	fmt.Println(result)
	return true
}
