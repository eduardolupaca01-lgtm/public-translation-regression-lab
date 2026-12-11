package main

import (
	"bufio"
	"errors"
	"io"
	"os/exec"
	"strings"
	"sync"
)

// siglusRunLiveProbe launches the original game through the native x86 hook.
// It waits until the game closes; the selected game folder is never copied.
func siglusRunLiveProbe(engineEXE string, pkg *packageReader,
	progress func(string)) error {
	worker, _, launcher, _, cacheRoot, err := siglusVerifyLiveInstallation(engineEXE, pkg)
	if err != nil {
		return err
	}
	if err = siglusEnsureGameClosed(engineEXE); err != nil {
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
	hookInstalled := false
	hookRejected := false
	workerStarted := false
	workerFailed := false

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
			if strings.Contains(line, "SIGLUS_LIVE_HOOK_INSTALLED") {
				hookInstalled = true
			}
			if strings.Contains(line, "SIGLUS_LIVE_WORKER_STARTED") {
				workerStarted = true
			}
			if strings.Contains(line, "SIGLUS_LIVE_WORKER_START_FAILED") {
				workerFailed = true
			}
			if strings.Contains(line, "SIGLUS_LIVE_INJECTION_FAILED") ||
				strings.Contains(line, "SIGLUS_LIVE_HOOK_NOT_INSTALLED") {
				hookRejected = true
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
	wg.Wait()
	waitErr := command.Wait()

	mu.Lock()
	installed, rejected := hookInstalled, hookRejected
	started, startFailed := workerStarted, workerFailed
	mu.Unlock()
	if rejected || !installed {
		return errors.New("IA_SIGLUS_LIVE_HOOK_NOT_CONFIRMED")
	}
	if startFailed || !started {
		return errors.New("IA_SIGLUS_LIVE_WORKER_NOT_STARTED")
	}
	if waitErr != nil {
		return errors.New("IA_SIGLUS_LIVE_GAME_EXIT_ERROR")
	}
	if progress != nil {
		progress("SIGLUS_LIVE_GAME_CLOSED")
	}
	return nil
}
