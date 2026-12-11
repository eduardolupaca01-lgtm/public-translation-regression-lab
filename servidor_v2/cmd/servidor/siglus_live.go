package main

import (
	"bufio"
	"errors"
	"io"
	"os/exec"
	"strings"
	"sync"
)

func siglusEnsureLiveRuntime(pkg *packageReader) (
	worker, cli, launcher, hook string, err error,
) {
	worker, cli, err = siglusEnsureRuntime(pkg)
	if err != nil {
		return "", "", "", "", err
	}
	_, hashes, fingerprint, err := siglusRuntimeFiles(pkg)
	if err != nil {
		return "", "", "", "", err
	}
	cache, cacheErr := os.UserCacheDir()
	if cacheErr != nil || cache == "" {
		return "", "", "", "", errors.New("IA_SIGLUS_LIVE_RUNTIME_CACHE_INVALIDO")
	}
	engine := filepath.Join(cache, "IA Traductora", "Siglus", fingerprint, "engine")
	launcher = filepath.Join(engine, "SIGLUS-LIVE-PROBE.exe")
	hook = filepath.Join(engine, "siglus-live-hook.dll")
	for name, filename := range map[string]string{
		siglusPackageLiveProbe: launcher,
		siglusPackageLiveHook:  hook,
	} {
		if !ordinary(filename) || vxaceCloneCheckAncestors(filepath.Dir(filename)) != nil {
			return "", "", "", "", errors.New("IA_SIGLUS_LIVE_RUNTIME_ARCHIVO_AUSENTE")
		}
		got, digestErr := digestFile(filename)
		if digestErr != nil || got != hashes[name] {
			return "", "", "", "", errors.New("IA_SIGLUS_LIVE_RUNTIME_SHA_INVALIDO")
		}
	}
	return worker, cli, launcher, hook, nil
}

func siglusRunLiveProbe(engineEXE, cacheRoot string, pkg *packageReader,
	progress func(string)) error {
	worker, _, launcher, _, err := siglusEnsureLiveRuntime(pkg)
	if err != nil {
		return err
	}
	command := exec.Command(
		launcher,
		engineEXE,
		"--worker", worker,
		"--cache-root", cacheRoot,
	)
	siglusConfigureCommand(command)
	stdout, err := command.StdoutPipe()
	if err != nil {
		return errors.New("IA_SIGLUS_LIVE_STDOUT_FAIL")
	}
	stderr, err := command.StderrPipe()
	if err != nil {
		return errors.New("IA_SIGLUS_LIVE_STDERR_FAIL")
	}
	if err = command.Start(); err != nil {
		return errors.New("IA_SIGLUS_LIVE_LAUNCHER_START_FAIL")
	}

	var mu sync.Mutex
	var wg sync.WaitGroup
	probeReady := false
	probeRejected := false
	readOutput := func(reader io.Reader) {
		defer wg.Done()
		scanner := bufio.NewScanner(reader)
		scanner.Buffer(make([]byte, 4096), 64*1024)
		for scanner.Scan() {
			line := strings.TrimSpace(scanner.Text())
			if line == "" {
				continue
			}
			mu.Lock()
			if strings.Contains(line, "SIGLUS_LIVE_PROBE_READY") {
				probeReady = true
			}
			if strings.Contains(line, "SIGLUS_LIVE_INJECTION_FAILED") ||
				strings.Contains(line, "SIGLUS_LIVE_PROBE_NOT_CONFIRMED") {
				probeRejected = true
			}
			mu.Unlock()
			if progress != nil {
				progress(line)
			}
		}
	}
	wg.Add(2)
	go readOutput(stdout)
	go readOutput(stderr)
	waitErr := command.Wait()
	wg.Wait()

	mu.Lock()
	ready, rejected := probeReady, probeRejected
	mu.Unlock()
	if rejected || !ready {
		return errors.New("IA_SIGLUS_LIVE_PROBE_NOT_CONFIRMED")
	}
	if waitErr != nil {
		return errors.New("IA_SIGLUS_LIVE_GAME_EXIT_ERROR")
	}
	return nil
}
