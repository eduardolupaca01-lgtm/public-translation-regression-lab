package main

import (
	"bufio"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

type siglusLiveStartupState struct {
	hookInstalled bool
	workerStarted bool
	workerReady   bool
}

func (s *siglusLiveStartupState) Observe(line string) error {
	switch {
	case strings.Contains(line, "SIGLUS_LIVE_PRELAUNCH_FAILED") ||
		strings.Contains(line, "SIGLUS_LIVE_INJECTION_FAILED") ||
		strings.Contains(line, "SIGLUS_LIVE_HOOK_NOT_INSTALLED") ||
		strings.Contains(line, "SIGLUS_LIVE_ORIGINAL_THREAD_RESUME_FAILED") ||
		strings.Contains(line, "SIGLUS_LIVE_KERNEL32_NOT_FOUND_AFTER_WAIT") ||
		strings.Contains(line, "SIGLUS_LIVE_LOADLIBRARY_OWNER_NOT_FOUND") ||
		strings.Contains(line, "SIGLUS_LIVE_LOADLIBRARY_OWNER_NOT_IN_TARGET") ||
		strings.Contains(line, "SIGLUS_LIVE_PCK_RESTORE_FAILED"):
		return errors.New("IA_SIGLUS_LIVE_HOOK_NOT_CONFIRMED")
	case strings.Contains(line, "SIGLUS_LIVE_WORKER_START_FAILED"):
		// The original game must still launch when the optional translator worker fails.
		s.workerStarted = false
	case strings.Contains(line, "SIGLUS_LIVE_WORKER_WARMING"):
		s.workerStarted = true
	case strings.Contains(line, "SIGLUS_LIVE_HOOK_INSTALLED"):
		s.hookInstalled = true
	case strings.Contains(line, "SIGLUS_LIVE_WORKER_STARTED"):
		s.workerStarted = true
	case strings.Contains(line, "SIGLUS_LIVE_WORKER_READY"):
		s.workerReady = true
	}
	return nil
}

func (s siglusLiveStartupState) Ready() bool {
	// Do not keep the game launcher waiting for OPUS/model loading.
	// Once the native hook is installed, the game continues while LIVE warms.
	return s.hookInstalled
}

func siglusLiveRestoreScenePatches(worker string, detection siglusDetection) error {
	manifest := filepath.Join(siglusLivePatchRoot(detection), "scene-patches.json")
	if _, err := os.Lstat(manifest); os.IsNotExist(err) {
		return nil
	} else if err != nil {
		return errors.New("IA_SIGLUS_LIVE_PCK_RESTORE_FAILED")
	}
	if !ordinary(worker) || vxaceCloneCheckAncestors(filepath.Dir(worker)) != nil {
		return errors.New("IA_SIGLUS_LIVE_RUNTIME_ARCHIVO_AUSENTE")
	}
	command := exec.Command(
		worker,
		"--siglus-live-restore",
		"--siglus-live-engine", detection.EngineEXE,
		"--siglus-live-patch-root", siglusLivePatchRoot(detection),
	)
	command.Dir = filepath.Dir(worker)
	siglusConfigureCommand(command)
	if output, err := command.CombinedOutput(); err != nil {
		_ = output
		return errors.New("IA_SIGLUS_LIVE_PCK_RESTORE_FAILED")
	}
	return nil
}

// siglusRunLiveProbe launches the original game through the native x86 hook.
// It returns as soon as the native hook is confirmed; the game keeps
// running independently while OPUS and scene choices warm. The monitor goroutine
// continues collecting diagnostics and reports when the game closes.
func siglusRunLiveProbe(engineEXE string, pkg *packageReader,
	progress func(string)) error {
	detection, err := siglusDetectEngine(engineEXE)
	if err != nil {
		return err
	}
	if err = siglusEnsureGameClosed(detection.EngineEXE); err != nil {
		return err
	}
	worker, _, _, _, err := siglusEnsureLiveRuntime(pkg)
	if err != nil {
		return err
	}
	// Recover a patch left by an interrupted previous session before the
	// install receipt compares the original Scene*.pck hashes.
	if err = siglusLiveRestoreScenePatches(worker, detection); err != nil {
		return err
	}
	worker, cli, launcher, _, cacheRoot, err := siglusVerifyLiveInstallation(engineEXE, pkg)
	if err != nil {
		return err
	}
	command := exec.Command(
		launcher,
		engineEXE,
		"--worker", worker,
		"--cli", cli,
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

	events := make(chan string, 32)
	done := make(chan error, 1)
	var readers sync.WaitGroup
	readOutput := func(reader io.Reader) {
		defer readers.Done()
		scanner := bufio.NewScanner(reader)
		scanner.Buffer(make([]byte, 4096), 64*1024)
		for scanner.Scan() {
			line := strings.TrimSpace(scanner.Text())
			if line == "" {
				continue
			}
			if progress != nil {
				progress(line)
			}
			select {
			case events <- line:
			default:
			}
		}
	}
	readers.Add(2)
	go readOutput(stdout)
	go readOutput(stderr)

	go func() {
		readers.Wait()
		waitErr := command.Wait()
		if progress != nil {
			if waitErr != nil {
				progress("[IA_SIGLUS_LIVE_GAME_EXIT_ERROR] El lanzador terminó con un error.")
			} else {
				progress("[IA_SIGLUS_LIVE_GAME_CLOSED] El juego se cerró. La memoria persistente se conserva.")
			}
		}
		done <- waitErr
	}()

	// The native launcher has bounded module lookup, remote LoadLibrary and
	// hook/worker readiness waits; allow their combined maximum plus margin.
	timer := time.NewTimer(55 * time.Second)
	defer timer.Stop()
	startup := siglusLiveStartupState{}

	for {
		select {
		case line := <-events:
			if observeErr := startup.Observe(line); observeErr != nil {
				return observeErr
			}
			if startup.Ready() {
				return nil
			}
		case waitErr := <-done:
			if waitErr != nil {
				return errors.New("IA_SIGLUS_LIVE_GAME_EXIT_ERROR")
			}
			return errors.New("IA_SIGLUS_LIVE_EXITED_BEFORE_READY")
		case <-timer.C:
			return errors.New("IA_SIGLUS_LIVE_START_TIMEOUT")
		}
	}
}
