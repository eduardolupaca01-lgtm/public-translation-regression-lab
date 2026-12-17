//go:build windows && 386

package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"net/http"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const (
	receiptName = ".ia-bgi-install-v1"
	launcherName = "BGI IA.exe"
	engineRelative = "IA Traductora/.local/BGI/engine"
	bridgeRelative = "IA Traductora/.local/BGI/bridge.json"
	statusRelative = "IA Traductora/.local/BGI/worker.status"
	logRelative = "IA Traductora/.local/BGI/worker.log"
	createSuspended = 0x00000004
	memCommitReserve = 0x00003000
	memRelease = 0x00008000
	pageReadWrite = 0x04
	startfUseShowWindow = 0x00000001
	showNormal = 1
	waitObject0 = 0
	waitFailed = 0xffffffff
	infinite = 0xffffffff
	processQueryLimitedInformation = 0x1000
)

type receipt struct {
	Schema string "json:\"schema\""
	GameEXE string "json:\"game_exe\""
	GameSHA256 string "json:\"game_sha256\""
	LauncherSHA256 string "json:\"launcher_sha256\""
	EngineFiles map[string]string "json:\"engine_files\""
}

type bridge struct {
	Schema string "json:\"schema\""
	Token string "json:\"token\""
	Port int "json:\"port\""
	PID int "json:\"pid\""
	StartUnix int64 "json:\"start_unix\""
}

type startupInfo struct {
	Cb uint32
	Reserved *uint16
	Desktop *uint16
	Title *uint16
	X uint32
	Y uint32
	XSize uint32
	YSize uint32
	XCountChars uint32
	YCountChars uint32
	FillAttribute uint32
	Flags uint32
	ShowWindow uint16
	CbReserved2 uint16
	Reserved2 *byte
	StdInput syscall.Handle
	StdOutput syscall.Handle
	StdErr syscall.Handle
}

type processInformation struct {
	Process syscall.Handle
	Thread syscall.Handle
	ProcessID uint32
	ThreadID uint32
}

var (
	kernel32 = syscall.NewLazyDLL("kernel32.dll")
	user32 = syscall.NewLazyDLL("user32.dll")
	procCreateProcess = kernel32.NewProc("CreateProcessW")
	procCreateEvent = kernel32.NewProc("CreateEventW")
	procWait = kernel32.NewProc("WaitForSingleObject")
	procClose = kernel32.NewProc("CloseHandle")
	procVirtualAllocEx = kernel32.NewProc("VirtualAllocEx")
	procVirtualFreeEx = kernel32.NewProc("VirtualFreeEx")
	procWriteProcessMemory = kernel32.NewProc("WriteProcessMemory")
	procCreateRemoteThread = kernel32.NewProc("CreateRemoteThread")
	procGetExitCodeThread = kernel32.NewProc("GetExitCodeThread")
	procResumeThread = kernel32.NewProc("ResumeThread")
	procTerminateProcess = kernel32.NewProc("TerminateProcess")
	procGetExitCodeProcess = kernel32.NewProc("GetExitCodeProcess")
	procOpenProcess = kernel32.NewProc("OpenProcess")
	procGetModuleHandle = kernel32.NewProc("GetModuleHandleW")
	procGetProcAddress = kernel32.NewProc("GetProcAddress")
	procMessageBox = user32.NewProc("MessageBoxW")
)

func main() {
	if err := run(); err != nil {
		showError(err.Error())
		os.Exit(1)
	}
}

func run() error {
	self, err := os.Executable()
	if err != nil {
		return errors.New("IA_BGI_LANZADOR_NO_IDENTIFICADO")
	}
	root := filepath.Dir(self)
	if err := verifyDirectory(root); err != nil {
		return err
	}
	raw, err := readLimited(filepath.Join(root, receiptName), 64<<10)
	if err != nil {
		return errors.New("IA_BGI_INSTALACION_NO_VERIFICADA")
	}
	var installed receipt
	if json.Unmarshal(raw, &installed) != nil ||
		installed.Schema != "ia-bgi-install-v1" ||
		filepath.Base(installed.GameEXE) != installed.GameEXE ||
		!strings.EqualFold(filepath.Ext(installed.GameEXE), ".exe") ||
		!validSHA(installed.GameSHA256) || !validSHA(installed.LauncherSHA256) ||
		len(installed.EngineFiles) != 18 {
		return errors.New("IA_BGI_RECIBO_INVALIDO")
	}
	if got, err := hashFile(self, 16<<20); err != nil || got != installed.LauncherSHA256 {
		return errors.New("IA_BGI_LANZADOR_MODIFICADO")
	}
	game := filepath.Join(root, installed.GameEXE)
	gameRaw, err := readLimited(game, 128<<20)
	if err != nil || hashBytes(gameRaw) != installed.GameSHA256 {
		return errors.New("IA_BGI_JUEGO_MODIFICADO")
	}
	if err := validateBGI(gameRaw, root); err != nil {
		return err
	}
	engine := filepath.Join(root, filepath.FromSlash(engineRelative))
	if err := verifyEngine(engine, installed.EngineFiles); err != nil {
		return err
	}
	hook := filepath.Join(engine, "bgi_live.dll")
	worker := filepath.Join(engine, "IATraductora.exe")
	statusPath := filepath.Join(root, filepath.FromSlash(statusRelative))
	bridgePath := filepath.Join(root, filepath.FromSlash(bridgeRelative))
	logPath := filepath.Join(root, filepath.FromSlash(logRelative))

	return launchGame(game, root, worker, hook, statusPath, bridgePath, logPath)
}

func verifyDirectory(path string) error {
	info, err := os.Lstat(path)
	if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 || isReparse(info) {
		return errors.New("IA_BGI_ROOT_INVALIDO")
	}
	return nil
}

func isReparse(info os.FileInfo) bool {
	data, ok := info.Sys().(*syscall.Win32FileAttributeData)
	return ok && data.FileAttributes&0x400 != 0
}

func readLimited(path string, limit int64) ([]byte, error) {
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 ||
		isReparse(info) || info.Size() <= 0 || info.Size() > limit {
		return nil, errors.New("IA_BGI_ARCHIVO_INVALIDO")
	}
	return os.ReadFile(path)
}

func validSHA(value string) bool {
	if len(value) != 64 {
		return false
	}
	for _, c := range value {
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'f') {
			return false
		}
	}
	return true
}

func hashBytes(raw []byte) string {
	sum := sha256.Sum256(raw)
	return hex.EncodeToString(sum[:])
}

func hashFile(path string, limit int64) (string, error) {
	raw, err := readLimited(path, limit)
	if err != nil {
		return "", err
	}
	return hashBytes(raw), nil
}

func verifyEngine(engine string, expected map[string]string) error {
	if err := verifyDirectory(engine); err != nil {
		return errors.New("IA_BGI_ENGINE_NO_INSTALADO")
	}
	remaining := make(map[string]string, len(expected))
	for name, digest := range expected {
		if filepath.IsAbs(name) || strings.Contains(name, "..") || !validSHA(digest) {
			return errors.New("IA_BGI_RECIBO_INVALIDO")
		}
		remaining[filepath.ToSlash(name)] = digest
	}
	err := filepath.WalkDir(engine, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		info, err := entry.Info()
		if err != nil || info.Mode()&os.ModeSymlink != 0 || isReparse(info) {
			return errors.New("IA_BGI_ENGINE_RUTA_AJENA")
		}
		if entry.IsDir() {
			return nil
		}
		relative, err := filepath.Rel(engine, path)
		if err != nil {
			return err
		}
		name := filepath.ToSlash(relative)
		digest, ok := remaining[name]
		if !ok {
			return errors.New("IA_BGI_ENGINE_ARCHIVO_AJENO")
		}
		actual, err := hashFile(path, 512<<20)
		if err != nil || actual != digest {
			return errors.New("IA_BGI_ENGINE_ARCHIVO_MODIFICADO")
		}
		delete(remaining, name)
		return nil
	})
	if err != nil {
		return err
	}
	if len(remaining) != 0 {
		return errors.New("IA_BGI_ENGINE_ARCHIVO_FALTANTE")
	}
	return nil
}

func validateBGI(raw []byte, root string) error {
	if len(raw) < 128 || string(raw[:2]) != "MZ" {
		return errors.New("IA_BGI_EJECUTABLE_INVALIDO")
	}
	offset := int(uint32LE(raw[60:64]))
	if offset < 64 || offset+26 > len(raw) || string(raw[offset:offset+4]) != "PE\x00\x00" ||
		uint16LE(raw[offset+4:offset+6]) != 0x014c || uint16LE(raw[offset+24:offset+26]) != 0x010b {
		return errors.New("IA_BGI_ARQUITECTURA_NO_ADMITIDA")
	}
	lower := strings.ToLower(string(raw))
	if !strings.Contains(lower, "ethornell") && !strings.Contains(lower, "buriko general interpreter") {
		return errors.New("IA_BGI_MOTOR_NO_RECONOCIDO")
	}
	if !strings.Contains(lower, "gdi32.dll") || !strings.Contains(string(raw), "TextOutA") {
		return errors.New("IA_BGI_TEXT_API_NO_ADMITIDA")
	}
	found := false
	for _, directory := range []string{root, filepath.Join(root, "data"), filepath.Join(root, "Data")} {
		if verifyDirectory(directory) != nil {
			continue
		}
		entries, err := os.ReadDir(directory)
		if err != nil {
			continue
		}
		for _, entry := range entries {
			if entry.IsDir() || !strings.EqualFold(filepath.Ext(entry.Name()), ".arc") {
				continue
			}
			if validateARC(filepath.Join(directory, entry.Name())) {
				found = true
				break
			}
		}
		if found {
			break
		}
	}
	if !found {
		return errors.New("IA_BGI_ARC_ARCHIVE_MISSING")
	}
	return nil
}

func uint16LE(raw []byte) uint16 {
	return uint16(raw[0]) | uint16(raw[1])<<8
}

func uint32LE(raw []byte) uint32 {
	return uint32(raw[0]) | uint32(raw[1])<<8 | uint32(raw[2])<<16 | uint32(raw[3])<<24
}

func validateARC(path string) bool {
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || isReparse(info) || info.Size() < 16 {
		return false
	}
	file, err := os.Open(path)
	if err != nil {
		return false
	}
	defer file.Close()
	header := make([]byte, 16)
	if n, err := file.ReadAt(header, 0); err != nil || n != len(header) {
		return false
	}
	var entrySize uint64
	switch {
	case string(header[:4]) == "Pack" && string(header[4:12]) == "File    ":
		entrySize = 0x20
	case string(header[:12]) == "BURIKO ARC20":
		entrySize = 0x80
	default:
		return false
	}
	count := uint32LE(header[12:16])
	indexEnd := uint64(16) + uint64(count)*entrySize
	return count > 0 && count <= 0xfffff && indexEnd <= uint64(info.Size())
}

func launchGame(game, root, worker, hook, statusPath, bridgePath, logPath string) error {
	// The previous PyInstaller child may have exited and removed bridge.json,
	// leaving its last READY status behind. Never consume a stale READY marker.
	if err := resetBGIStartupStatus(statusPath); err != nil {
		return err
	}
	workerLaunchStart := time.Now()
	game16, err := syscall.UTF16PtrFromString(game)
	if err != nil {
		return errors.New("IA_BGI_RUTA_JUEGO_INVALIDA")
	}
	commandLine, err := syscall.UTF16FromString("\"" + game + "\"")
	if err != nil {
		return errors.New("IA_BGI_COMANDO_JUEGO_INVALIDO")
	}
	root16, err := syscall.UTF16PtrFromString(root)
	if err != nil {
		return errors.New("IA_BGI_ROOT_INVALIDO")
	}
	var startup startupInfo
	startup.Cb = uint32(unsafe.Sizeof(startup))
	startup.Flags = startfUseShowWindow
	startup.ShowWindow = showNormal
	var process processInformation
	created, _, createErr := procCreateProcess.Call(
		uintptr(unsafe.Pointer(game16)),
		uintptr(unsafe.Pointer(&commandLine[0])),
		0, 0, 0, createSuspended, 0,
		uintptr(unsafe.Pointer(root16)),
		uintptr(unsafe.Pointer(&startup)),
		uintptr(unsafe.Pointer(&process)),
	)
	if created == 0 {
		return fmt.Errorf("IA_BGI_JUEGO_NO_INICIA: %v", createErr)
	}
	defer procClose.Call(uintptr(process.Process))
	defer procClose.Call(uintptr(process.Thread))
	terminated := false
	defer func() {
		if !terminated {
			// The child is resumed only after the translation bridge and hook are ready.
		}
	}()

	eventName := fmt.Sprintf("Local\\IA_BGI_HOOK_READY_%d", process.ProcessID)
	event16, _ := syscall.UTF16PtrFromString(eventName)
	event, _, eventErr := procCreateEvent.Call(0, 1, 0, uintptr(unsafe.Pointer(event16)))
	if event == 0 {
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return fmt.Errorf("IA_BGI_EVENTO_NO_CREADO: %v", eventErr)
	}
	defer procClose.Call(event)

	workerCommand := exec.Command(worker, "--bgi-root", root, "--parent-pid",
		strconv.FormatUint(uint64(process.ProcessID), 10), "--diagnostic-file", statusPath)
	workerCommand.Dir = root
	workerCommand.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	logMarker := []byte("IA_BGI_WORKER_LOG_V1\n")
	if info, statErr := os.Lstat(logPath); statErr == nil {
		if !info.Mode().IsRegular() || info.Mode()&os.ModeSymlink != 0 || isReparse(info) {
			procTerminateProcess.Call(uintptr(process.Process), 1)
			return errors.New("IA_BGI_LOG_AJENO")
		}
		existing, openErr := os.Open(logPath)
		if openErr != nil {
			procTerminateProcess.Call(uintptr(process.Process), 1)
			return errors.New("IA_BGI_LOG_INVALIDO")
		}
		marker := make([]byte, len(logMarker))
		n, readErr := existing.Read(marker)
		_ = existing.Close()
		if readErr != nil || n != len(logMarker) || string(marker) != string(logMarker) {
			procTerminateProcess.Call(uintptr(process.Process), 1)
			return errors.New("IA_BGI_LOG_AJENO")
		}
	} else if os.IsNotExist(statErr) {
		created, createErr := os.OpenFile(logPath, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if createErr != nil {
			procTerminateProcess.Call(uintptr(process.Process), 1)
			return errors.New("IA_BGI_LOG_NO_DISPONIBLE")
		}
		_, writeErr := created.Write(logMarker)
		if writeErr == nil {
			writeErr = created.Sync()
		}
		closeErr := created.Close()
		if writeErr != nil || closeErr != nil {
			_ = os.Remove(logPath)
			procTerminateProcess.Call(uintptr(process.Process), 1)
			return errors.New("IA_BGI_LOG_NO_DISPONIBLE")
		}
	} else {
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return errors.New("IA_BGI_LOG_INVALIDO")
	}
	log, err := os.OpenFile(logPath, os.O_APPEND|os.O_WRONLY, 0600)
	if err != nil {
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return errors.New("IA_BGI_LOG_NO_DISPONIBLE")
	}
	workerCommand.Stdout = log
	workerCommand.Stderr = log
	if err := workerCommand.Start(); err != nil {
		_ = log.Close()
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return errors.New("IA_BGI_WORKER_NO_INICIA")
	}
	_ = log.Close()
	workerPID := workerCommand.Process.Pid
	go func() { _ = workerCommand.Wait() }()

	if err := waitForWorker(statusPath, bridgePath, workerPID, workerLaunchStart, 300*time.Second); err != nil {
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return err
	}
	if err := injectHook(process.Process, hook); err != nil {
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return err
	}
	wait, _, waitErr := procWait.Call(event, 15000)
	if wait != waitObject0 {
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return fmt.Errorf("IA_BGI_HOOK_NO_LISTO: %v", waitErr)
	}
	resumed, _, resumeErr := procResumeThread.Call(uintptr(process.Thread))
	if resumed == waitFailed {
		procTerminateProcess.Call(uintptr(process.Process), 1)
		return fmt.Errorf("IA_BGI_JUEGO_NO_PUDO_REANUDARSE: %v", resumeErr)
	}
	terminated = true
	procWait.Call(uintptr(process.Process), infinite)
	var exitCode uint32
	procGetExitCodeProcess.Call(uintptr(process.Process), uintptr(unsafe.Pointer(&exitCode)))
	if exitCode != 0 {
		return fmt.Errorf("BGI game exited with code %d", exitCode)
	}
	return nil
}

// resetBGIStartupStatus takes ownership only of the status file created by the
// BGI installer. The worker atomically replaces it with a fresh startup result.
func resetBGIStartupStatus(path string) error {
	raw, err := readLimited(path, 1024)
	if err != nil { return errors.New("IA_BGI_DIAGNOSTICO_INVALIDO") }
	if string(raw) != "IA_BGI_NO_INICIADO" {
		var previous struct {
			Schema string `json:"schema"`
			Code string `json:"code"`
		}
		if json.Unmarshal(raw, &previous) != nil ||
			previous.Schema != "ia-traductora-startup-v1" ||
			len(previous.Code) < 4 || len(previous.Code) > 90 ||
			!strings.HasPrefix(previous.Code, "IA_") {
			return errors.New("IA_BGI_DIAGNOSTICO_AJENO")
		}
	}
	out, err := os.OpenFile(path, os.O_WRONLY|os.O_TRUNC, 0600)
	if err != nil { return errors.New("IA_BGI_DIAGNOSTICO_NO_DISPONIBLE") }
	_, writeErr := out.Write([]byte("IA_BGI_NO_INICIADO"))
	if writeErr == nil { writeErr = out.Sync() }
	closeErr := out.Close()
	if writeErr != nil || closeErr != nil {
		return errors.New("IA_BGI_DIAGNOSTICO_NO_ACTUALIZADO")
	}
	return nil
}

func bgiProcessAlive(pid int) bool {
	if pid <= 0 { return false }
	handle, _, _ := procOpenProcess.Call(processQueryLimitedInformation, 0, uintptr(pid))
	if handle == 0 { return false }
	defer procClose.Call(handle)
	var code uint32
	ok, _, _ := procGetExitCodeProcess.Call(handle, uintptr(unsafe.Pointer(&code)))
	return ok != 0 && code == 259
}

func validateBGIWorkerBridge(path string, launchedAt time.Time) error {
	raw, err := readLimited(path, 4096)
	if err != nil { return errors.New("IA_BGI_SESION_INVALIDA") }
	var session bridge
	if json.Unmarshal(raw, &session) != nil ||
		session.Schema != "ia-traductora-bridge-v1" || !validSHA(session.Token) ||
		session.Port <= 0 || session.Port > 65535 ||
		session.PID <= 0 || !bgiProcessAlive(session.PID) ||
		session.StartUnix < launchedAt.Add(-15*time.Second).Unix() ||
		session.StartUnix > time.Now().Add(30*time.Second).Unix() {
		return errors.New("IA_BGI_SESION_INVALIDA")
	}
	// PyInstaller --onefile has a parent bootstrap PID and a separate Python
	// child PID. The bridge records the child PID, not exec.Cmd.Process.Pid.
	// Prove possession of the fresh token with the actual local worker endpoint.
	client := &http.Client{
		Timeout: 2*time.Second,
		Transport: &http.Transport{Proxy: nil, DisableKeepAlives: true},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	req, err := http.NewRequest(http.MethodGet,
		fmt.Sprintf("http://127.0.0.1:%d/status", session.Port), nil)
	if err != nil { return errors.New("IA_BGI_SESION_INVALIDA") }
	req.Header.Set("X-IA-Token", session.Token)
	response, err := client.Do(req)
	if err != nil { return errors.New("IA_BGI_SESION_INVALIDA") }
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK { return errors.New("IA_BGI_SESION_INVALIDA") }
	var reply struct {
		Schema string `json:"schema"`
		Active bool `json:"active"`
	}
	if err := json.NewDecoder(io.LimitReader(response.Body, 4096)).Decode(&reply); err != nil ||
		reply.Schema != "ia-traductora-bridge-v1" || !reply.Active {
		return errors.New("IA_BGI_SESION_INVALIDA")
	}
	return nil
}

func waitForWorker(statusPath, bridgePath string, bootstrapPID int, launchedAt time.Time, timeout time.Duration) error {
	_ = bootstrapPID // PyInstaller's bootstrap PID is NOT the HTTP worker PID.
	deadline := time.Now().Add(timeout)
	var readySeen time.Time
	for time.Now().Before(deadline) {
		statusRaw, statusErr := readLimited(statusPath, 1024)
		if statusErr == nil {
			var status struct {
				Schema string `json:"schema"`
				Code string `json:"code"`
			}
			if json.Unmarshal(statusRaw, &status) == nil && status.Schema == "ia-traductora-startup-v1" {
				if strings.HasPrefix(status.Code, "IA_BGI_") &&
					status.Code != "IA_BGI_WORKER_VALIDADO" && status.Code != "IA_BGI_SESSION_READY" {
					return errors.New(status.Code)
				}
				if status.Code == "IA_BGI_SESSION_READY" {
					if err := validateBGIWorkerBridge(bridgePath, launchedAt); err == nil {
						return nil
					}
					if readySeen.IsZero() { readySeen = time.Now() }
					// Allow a brief atomic status/bridge race, not a five-minute hang.
					if time.Since(readySeen) >= 5*time.Second {
						return errors.New("IA_BGI_SESION_INVALIDA")
					}
				}
			}
		}
		time.Sleep(250*time.Millisecond)
	}
	return errors.New("IA_BGI_WORKER_TIMEOUT")
}

func injectHook(process syscall.Handle, hookPath string) error {
	path16, err := syscall.UTF16FromString(hookPath)
	if err != nil {
		return errors.New("IA_BGI_DLL_RUTA_INVALIDA")
	}
	size := uintptr(len(path16) * 2)
	remote, _, allocErr := procVirtualAllocEx.Call(uintptr(process), 0, size, memCommitReserve, pageReadWrite)
	if remote == 0 {
		return fmt.Errorf("IA_BGI_DLL_MEMORIA_NO_DISPONIBLE: %v", allocErr)
	}
	defer procVirtualFreeEx.Call(uintptr(process), remote, 0, memRelease)
	var written uintptr
	ok, _, writeErr := procWriteProcessMemory.Call(uintptr(process), remote,
		uintptr(unsafe.Pointer(&path16[0])), size, uintptr(unsafe.Pointer(&written)))
	if ok == 0 || written != size {
		return fmt.Errorf("IA_BGI_DLL_RUTA_NO_ESCRITA: %v", writeErr)
	}
	kernelName, _ := syscall.UTF16PtrFromString("kernel32.dll")
	kernel, _, _ := procGetModuleHandle.Call(uintptr(unsafe.Pointer(kernelName)))
	if kernel == 0 {
		return errors.New("IA_BGI_KERNEL32_NO_DISPONIBLE")
	}
	loadName := []byte("LoadLibraryW\x00")
	loadLibrary, _, _ := procGetProcAddress.Call(kernel, uintptr(unsafe.Pointer(&loadName[0])))
	if loadLibrary == 0 {
		return errors.New("IA_BGI_LOADLIBRARY_NO_DISPONIBLE")
	}
	var threadID uint32
	thread, _, threadErr := procCreateRemoteThread.Call(uintptr(process), 0, 0, loadLibrary, remote, 0, uintptr(unsafe.Pointer(&threadID)))
	if thread == 0 {
		return fmt.Errorf("IA_BGI_DLL_NO_INYECTADA: %v", threadErr)
	}
	defer procClose.Call(thread)
	wait, _, waitErr := procWait.Call(thread, 15000)
	if wait != waitObject0 {
		return fmt.Errorf("IA_BGI_DLL_TIMEOUT: %v", waitErr)
	}
	var module uint32
	procGetExitCodeThread.Call(thread, uintptr(unsafe.Pointer(&module)))
	if module == 0 {
		return errors.New("IA_BGI_DLL_CARGA_RECHAZADA")
	}
	return nil
}

func showError(message string) {
	title, _ := syscall.UTF16PtrFromString("IA Traductora - BGI / Ethornell")
	body, _ := syscall.UTF16PtrFromString(message)
	procMessageBox.Call(0, uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(title)), 0x10)
}
