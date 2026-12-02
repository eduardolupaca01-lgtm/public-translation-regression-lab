//go:build windows

package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"strings"
	"unsafe"
)

type iaUnityProcess struct {
	cmd   *exec.Cmd
	stdin io.WriteCloser
}

func iaCreateUnityControls(ui *iaUI) {
	h := ui.hwnd
	ui.unityInfo = iaControl(h, "STATIC", "1. Selecciona el EXE de una copia cerrada del juego Unity:", 0, 230, 187, 780, 34, 0)
	ui.unityCopyInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.unityCopyBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdUnityCopyBrowse)
	ui.unityStart = iaControl(h, "BUTTON", "2. INSTALAR TRADUCTOR", 0, 230, 302, 326, 59, iaCmdUnityStart)
	ui.unityStatusBtn = iaControl(h, "BUTTON", "Estado IA Traductora", 0, 566, 302, 446, 59, iaCmdUnityStatus)
	ui.unityPlayNow = iaControl(h, "BUTTON", "JUGAR AHORA", 0, 230, 360, 326, 44, iaCmdUnityPlayNow)
	ui.unityCancel = iaControl(h, "BUTTON", "CANCELAR", 0, 566, 360, 446, 44, iaCmdUnityCancel)
	ui.unityLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.unityStatus = iaControl(h, "STATIC", "Selecciona un juego Unity.", 0, 230, 664, 773, 39, 0)
	ui.unityRestore = iaControl(h, "BUTTON", "Restaurar Unity", 0, 501, 710, 274, 36, iaCmdUnityRestore)
	iaShowWindow.Call(ui.unityPlayNow, 0)
	iaShowWindow.Call(ui.unityCancel, 0)
	iaUnityAppend(ui, "[IA_UNITY_R1_LISTA] Motor E1; worker OPUS local por sesión; piloto reversible.")
	iaUnitySetStatus(ui, "Selecciona el EXE de una copia independiente y cerrada del juego.")
}

func iaUnityRefresh(ui *iaUI) {
	iaUnityRefreshGameExit(ui)
	ui.mu.Lock()
	copyExe := ui.unityCopyFile
	active := ui.unitySessionActive
	ready := ui.unitySessionReady
	launched := ui.unityGameLaunched
	gameExited := ui.unityGameExited
	restoring := ui.unityRestoring
	restoreRequired := ui.unityRestoreRequired
	busy := ui.busy
	ui.mu.Unlock()

	browseEnabled := iaUnityCanSelectCopy(ui.unityActive, busy, active, launched, gameExited, restoreRequired)
	installEnabled := browseEnabled && copyExe != ""
	statusEnabled := ui.unityActive && (active || (!busy && copyExe != ""))
	playEnabled := ui.unityActive && active && ready && !launched
	cancelEnabled := ui.unityActive && active && !launched
	restoreEnabled := ui.unityActive && iaUnityCanRestore(active, launched, gameExited, busy, restoring, copyExe != "")

	for _, item := range []struct { handle uintptr; enabled bool }{
		{ui.unityCopyBrowse, browseEnabled},
		{ui.unityStart, installEnabled},
		{ui.unityPlayNow, playEnabled},
		{ui.unityCancel, cancelEnabled},
		{ui.unityStatusBtn, statusEnabled},
		{ui.unityRestore, restoreEnabled},
	} {
		if item.handle == 0 { continue }
		value := uintptr(0)
		if item.enabled { value = 1 }
		iaEnableWindow.Call(item.handle, value)
		iaInvalidateRect.Call(item.handle, 0, 1)
	}
	if ui.unityPlayNow != 0 {
		show := uintptr(0)
		if playEnabled { show = 5 }
		iaShowWindow.Call(ui.unityPlayNow, show)
	}
	if ui.unityCancel != 0 {
		show := uintptr(0)
		if cancelEnabled { show = 5 }
		iaShowWindow.Call(ui.unityCancel, show)
	}
}

func iaUnityCanSelectCopy(active, busy, sessionActive, launched, gameExited, restoreRequired bool) bool {
	return active && !busy && !sessionActive && !restoreRequired && (!launched || gameExited)
}

func iaUnityCanRestore(active, launched, gameExited, busy, restoring, copySelected bool) bool {
	if !copySelected || busy || restoring { return false }
	if active { return gameExited }
	return !launched || gameExited
}

func iaUnityRefreshGameExit(ui *iaUI) {
	ui.mu.Lock()
	pid := ui.unityGamePID
	launched := ui.unityGameLaunched
	exited := ui.unityGameExited
	ui.mu.Unlock()
	if !launched || exited || pid <= 0 { return }
	if unityGameProcessExited(pid) {
		ui.mu.Lock()
		if ui.unityGamePID == pid && !ui.unityGameExited {
			ui.unityGameExited = true
			ui.unityGamePID = 0
			ui.unityStatusText = "El juego se cerró. Puedes restaurar Unity R1 en la copia."
			iaUnityAppendLocked(ui, "[UNITY_R1_GAME_EXITED_PROCESS_CHECK]")
		}
		ui.mu.Unlock()
		iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
	}
}

func iaUnitySafeStderr(raw string) string {
	lines := strings.Split(strings.TrimSpace(raw), "\n")
	safe := make([]string, 0, 8)
	for _, line := range lines {
		line = strings.TrimSpace(line)
		if line == "" { continue }
		lower := strings.ToLower(line)
		if strings.HasPrefix(lower, "traceback") || strings.HasPrefix(lower, "file ") ||
			strings.Contains(lower, "/home/") || strings.Contains(lower, "/users/") ||
			strings.Contains(lower, "ia_unity_e1_token") ||
			(len(line) > 2 && line[1] == ':' && ((line[0] >= 'A' && line[0] <= 'Z') || (line[0] >= 'a' && line[0] <= 'z'))) {
			continue
		}
		if len(line) > 240 { line = line[:240] }
		safe = append(safe, line)
	}
	if len(safe) > 8 { safe = safe[len(safe)-8:] }
	return strings.Join(safe, "\n")
}

func unityDiagnosticJSON(diagnostic map[string]any) string {
	if len(diagnostic) == 0 { return "" }
	encoded, err := json.Marshal(diagnostic)
	if err != nil { return "" }
	return string(encoded)
}

func iaUnityAppendLocked(ui *iaUI, line string) {
	if line == "" {
		return
	}
	if ui.unityLogText != "" {
		ui.unityLogText += "\r\n"
	}
	ui.unityLogText += line
}

func iaUnityAppend(ui *iaUI, line string) {
	ui.mu.Lock()
	iaUnityAppendLocked(ui, line)
	ui.mu.Unlock()
	iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
}

func iaUnitySetStatus(ui *iaUI, status string) {
	ui.mu.Lock()
	ui.unityStatusText = status
	ui.mu.Unlock()
	iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
}

func iaUnitySelectOriginal(ui *iaUI) bool {
	if !ui.unityActive || ui.busy { return false }
	filename, err := iaChooseFile(ui.hwnd, iaExeFilterUTF16(), "Selecciona el EXE ORIGINAL que corresponde a la copia Unity")
	if err != nil {
		iaUnityAppend(ui, "[UNITY_R1_ORIGINAL_SELECTOR_ERROR]")
		iaUnitySetStatus(ui, "No se pudo seleccionar el EXE original.")
		return false
	}
	if filename == "" { return false }
	ui.mu.Lock()
	ui.unityOriginalFile = filename
	ui.unityInspectionOK = false
	ui.unityPluginFilename = ""
	ui.unityPluginPath = ""
	ui.unityPluginSHA = ""
	ui.unitySessionReady = false
	ui.mu.Unlock()
	iaUnityAppend(ui, "[UNITY_R1_ORIGINAL_SELECTED] EXE original de referencia seleccionado.")
	iaUnitySetStatus(ui, "Referencia seleccionada. Se comprobará que la copia sea independiente y tenga el mismo ejecutable.")
	iaUnityRefresh(ui)
	return true
}

func iaUnitySelectCopy(ui *iaUI) {
	if !ui.unityActive || ui.busy { return }
	iaUnityRefreshGameExit(ui)
	ui.mu.Lock()
	allowed := iaUnityCanSelectCopy(ui.unityActive, ui.busy, ui.unitySessionActive, ui.unityGameLaunched, ui.unityGameExited, ui.unityRestoreRequired)
	ui.mu.Unlock()
	if !allowed {
		iaUnitySetStatus(ui, "Restaura la copia actual y cierra el juego antes de seleccionar otra.")
		return
	}
	filename, err := iaChooseFile(ui.hwnd, iaExeFilterUTF16(), "Selecciona el EXE de una copia independiente y cerrada del juego Unity")
	if err != nil {
		iaUnityAppend(ui, "[UNITY_R1_COPY_SELECTOR_ERROR]")
		iaUnitySetStatus(ui, "No se pudo seleccionar la copia.")
		return
	}
	if filename == "" { return }
	ui.mu.Lock()
	ui.unityCopyFile = filename
	ui.unityOriginalFile = ""
	ui.unityInspectionOK = false
	ui.unityPluginFilename = ""
	ui.unityPluginPath = ""
	ui.unityPluginSHA = ""
	ui.unitySessionReady = false
	ui.unityGameLaunched = false
	ui.unityGameExited = false
	ui.unityGamePID = 0
	ui.mu.Unlock()
	iaSet(ui.unityCopyInput, filename)
	iaUnityAppend(ui, "[UNITY_R1_COPY_SELECTED] EXE de la copia independiente seleccionado.")
	iaUnitySetStatus(ui, "Pulsa INSTALAR TRADUCTOR. Se solicitará el EXE original como referencia de seguridad.")
	iaUnityRefresh(ui)
}

func iaUnityInspect(ui *iaUI) {
	if !ui.unityActive || ui.busy {
		return
	}
	ui.mu.Lock()
	original, copyExe := ui.unityOriginalFile, ui.unityCopyFile
	ui.unityOperation = "inspect"
	ui.unityResult = ""
	ui.unityInspectionOK = false
	ui.mu.Unlock()
	if original == "" || copyExe == "" {
		iaUnitySetStatus(ui, "Selecciona el EXE original y el EXE de la copia.")
		return
	}
	ui.busy = true
	iaUnityRefresh(ui)
	iaUnitySetStatus(ui, "Verificando que la copia sea independiente y conserve el mismo EXE...")
	go func() {
		paths, err := unityAssetsFromExecutable()
		if err != nil {
			iaUnityCompleteOperation(ui, "inspect", "No se pudo preparar el runtime de Unity R1: "+err.Error(), false)
			return
		}
		if err = unityValidatePilotCopies(original, copyExe); err != nil {
			iaUnityCompleteOperation(ui, "inspect", "Copia bloqueada: "+err.Error(), false)
			return
		}
		inspection, err := unityInspectExecutable(paths.Runtime, copyExe)
		if err != nil {
			iaUnityCompleteOperation(ui, "inspect", "Diagnóstico detenido: "+err.Error(), false)
			return
		}
		pluginPath, err := unityPluginPath(paths, inspection.PluginFilename)
		if err != nil {
			iaUnityCompleteOperation(ui, "inspect", "No existe un adaptador nativo para esta combinación: "+err.Error(), false)
			return
		}
		pluginSHA, err := unityFileSHA256(pluginPath)
		if err != nil {
			iaUnityCompleteOperation(ui, "inspect", "No se pudo verificar el adaptador nativo.", false)
			return
		}
		ui.mu.Lock()
		ui.unityRuntimePath = paths.Runtime
		ui.unityEngineRoot = paths.Root
		ui.unityPluginPath = pluginPath
		ui.unityPluginSHA = pluginSHA
		ui.unityPluginFilename = inspection.PluginFilename
		ui.unityInspectionOK = true
		ui.unityStatusText = unityFormatInspection(inspection) + " · copia verificada; perfil piloto, no certificado. Pulsa INSTALAR TRADUCTOR para continuar."
		ui.unityResult = "inspect-complete"
		iaUnityAppendLocked(ui, "[UNITY_R1_INSPECTION_OK] "+unityFormatInspection(inspection))
		iaUnityAppendLocked(ui, "[UNITY_R1_PILOT_COPY_SHA_OK] El EXE de la copia coincide con el original.")
		ui.mu.Unlock()
		iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
	}()
}

func iaUnityStart(ui *iaUI) {
	if !ui.unityActive || ui.busy { return }
	ui.mu.Lock()
	original, copyExe := ui.unityOriginalFile, ui.unityCopyFile
	inspected, pluginFilename := ui.unityInspectionOK, ui.unityPluginFilename
	restoreRequired := ui.unityRestoreRequired
	ui.mu.Unlock()
	if copyExe == "" {
		iaUnitySetStatus(ui, "Selecciona primero el EXE de una copia independiente.")
		return
	}
	if restoreRequired {
		iaUnitySetStatus(ui, "La copia conserva una instalación piloto. Restaura Unity antes de volver a instalar.")
		return
	}
	if original == "" {
		if !iaUnitySelectOriginal(ui) { return }
		ui.mu.Lock()
		original = ui.unityOriginalFile
		inspected = ui.unityInspectionOK
		pluginFilename = ui.unityPluginFilename
		ui.mu.Unlock()
	}
	if !inspected || original == "" || pluginFilename == "" {
		iaUnityInspect(ui)
		return
	}
	question := "Se instalará Unity R1 únicamente en la copia independiente verificada. Se prepararán hasta 48 textos con OPUS local y el juego podrá iniciarse al terminar ese lote o al alcanzar 25 segundos. JUGAR AHORA permite adelantar el inicio; CANCELAR restaura el piloto si el juego aún no se abrió. ¿Continuar?"
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16(question))),
		uintptr(unsafe.Pointer(iaUTF16("Servidor · Unity R1"))), 0x24|0x100)
	if yes != 6 { return }
	ui.busy = true
	ui.mu.Lock()
	ui.unityOperation = "session"
	ui.unityResult = ""
	ui.unitySessionActive = false
	ui.unitySessionReady = false
	ui.unityGameLaunched = false
	ui.unityGameExited = false
	ui.unityGamePID = 0
	ui.mu.Unlock()
	iaUnityRefresh(ui)
	iaUnitySetStatus(ui, "Iniciando el piloto reversible y la preparación local OPUS...")
	go iaUnityRunSession(ui, original, copyExe, pluginFilename)
}

func iaUnityRunSession(ui *iaUI, original, copyExe, pluginFilename string) {
	paths, err := unityAssetsFromExecutable()
	if err != nil {
		iaUnityCompleteOperation(ui, "session", "No se pudo abrir el paquete Unity R1: "+err.Error(), false)
		return
	}
	if err = unityValidatePilotCopies(original, copyExe); err != nil {
		iaUnityCompleteOperation(ui, "session", "Copia bloqueada: "+err.Error(), false)
		return
	}
	args, pluginSHA, err := unitySessionArgs(paths, copyExe, original, pluginFilename, os.Getpid())
	if err != nil {
		iaUnityCompleteOperation(ui, "session", "No se pudo preparar el adaptador Unity: "+err.Error(), false)
		return
	}
	command := exec.Command(paths.Runtime, args...)
	unityPrepareProcess(command)
	stdin, err := command.StdinPipe()
	if err != nil {
		iaUnityCompleteOperation(ui, "session", "No se pudo abrir el canal de control Unity R1.", false)
		return
	}
	stdout, err := command.StdoutPipe()
	if err != nil {
		_ = stdin.Close()
		iaUnityCompleteOperation(ui, "session", "No se pudo abrir el canal de progreso Unity R1.", false)
		return
	}
	var stderr bytes.Buffer
	command.Stderr = &stderr
	if err = command.Start(); err != nil {
		_ = stdin.Close()
		iaUnityCompleteOperation(ui, "session", "No se pudo iniciar UnityR1Runtime.exe: "+err.Error(), false)
		return
	}
	ui.mu.Lock()
	ui.unityProcess = &iaUnityProcess{cmd: command, stdin: stdin}
	ui.unityRuntimePath = paths.Runtime
	ui.unityEngineRoot = paths.Root
	ui.unityPluginSHA = pluginSHA
	ui.unitySessionActive = true
	ui.unitySessionReady = false
	ui.unityGameLaunched = false
	ui.unityGameExited = false
	ui.unityGamePID = 0
	ui.unityRestoreRequired = true
	ui.unityStatusText = "Unity R1 inició. Esperando confirmación del trabajador local..."
	iaUnityAppendLocked(ui, "[UNITY_R1_SESSION_STARTED] Trabajador local conectado.")
	ui.mu.Unlock()
	iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)

	scanner := bufio.NewScanner(stdout)
	scanner.Buffer(make([]byte, 64*1024), 4*1024*1024)
	for scanner.Scan() {
		iaUnityHandleWorkerLine(ui, scanner.Text())
	}
	scanErr := scanner.Err()
	waitErr := command.Wait()
	_ = stdin.Close()
	iaUnityRefreshGameExit(ui)
	stderrSummary := iaUnitySafeStderr(stderr.String())

	ui.mu.Lock()
	ui.unityProcess = nil
	ui.unitySessionActive = false
	ui.unitySessionReady = false
	ui.unityRestoring = false
	ui.unityResult = "session-exited"
	if scanErr != nil {
		iaUnityAppendLocked(ui, "[UNITY_R1_OUTPUT_CHANNEL_ERROR]")
		if ui.unityStatusText == "" { ui.unityStatusText = "El canal de progreso Unity R1 se interrumpió." }
	}
	if waitErr != nil {
		code := "process-wait-failed"
		if exitErr, ok := waitErr.(*exec.ExitError); ok { code = fmt.Sprintf("exit=%d", exitErr.ExitCode()) }
		iaUnityAppendLocked(ui, "[UNITY_R1_WORKER_EXIT_ERROR] "+code)
		if ui.unityStatusText == "" { ui.unityStatusText = "La sesión Unity R1 terminó con error. Revisa el diagnóstico." }
	}
	if stderrSummary != "" {
		iaUnityAppendLocked(ui, "[UNITY_R1_WORKER_STDERR] "+strings.ReplaceAll(stderrSummary, "\n", " | "))
		if ui.unityStatusText == "" { ui.unityStatusText = "El trabajador Unity R1 informó un error de inicio. Copia el diagnóstico." }
	}
	if !ui.unityGameLaunched && !ui.unityGameExited && waitErr == nil && ui.unityStatusText == "" {
		ui.unityStatusText = "La preparación Unity R1 terminó. La copia permanece cerrada."
	}
	ui.mu.Unlock()
	iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
}

func iaUnityHandleWorkerLine(ui *iaUI, line string) {
	var event unityWorkerEvent
	if err := json.Unmarshal([]byte(strings.TrimSpace(line)), &event); err != nil { return }
	ui.mu.Lock()
	switch event.Event {
	case "ready":
		ui.unitySessionReady = true
		ui.unityStatusText = "Preparación Unity R1 en marcha. Puedes esperar o pulsar JUGAR AHORA."
		iaUnityAppendLocked(ui, "[UNITY_R1_READY] OPUS local conectado; memoria SQLite disponible.")
	case "progress":
		if len(event.Progress) > 0 { ui.unityStatusText = "Preparación Unity R1: " + unityProgressSummary(event.Progress) }
	case "status":
		ui.unityStatusText = "Estado Unity R1 actualizado."
		iaUnityAppendLocked(ui, "[UNITY_R1_STATUS_RECEIVED]")
	case "launched":
		ui.unityGameLaunched = true
		ui.unityGamePID = event.PID
		ui.unityStatusText = "Juego Unity iniciado. OPUS continúa preparando y atendiendo textos nuevos."
		iaUnityAppendLocked(ui, "[UNITY_R1_GAME_LAUNCHED]")
	case "game-exited":
		ui.unityGameExited = true
		ui.unityGamePID = 0
		ui.unityStatusText = "El juego se cerró. Puedes restaurar Unity R1 en la copia."
		iaUnityAppendLocked(ui, "[UNITY_R1_GAME_EXITED]")
	case "error":
		ui.unityRestoring = false
		ui.unityStatusText = unityDiagnosticSummary(event.Diagnostic)
		iaUnityAppendLocked(ui, "[UNITY_R1_DIAGNOSTIC] "+ui.unityStatusText)
		if encoded := unityDiagnosticJSON(event.Diagnostic); encoded != "" {
			iaUnityAppendLocked(ui, "[UNITY_R1_DIAGNOSTIC_JSON] "+encoded)
		}
	case "cancelled":
		ui.unityRestoreRequired = false
		ui.unityStatusText = "Preparación cancelada; se restauraron los archivos propios del piloto."
		iaUnityAppendLocked(ui, "[UNITY_R1_CANCELLED_AND_RESTORED]")
	case "restored":
		ui.unityRestoring = false
		ui.unityRestoreRequired = false
		ui.unityGameLaunched = false
		ui.unityGameExited = false
		ui.unityGamePID = 0
		ui.unityStatusText = "Unity R1 restaurado. La copia del juego conserva sus archivos ajenos."
		iaUnityAppendLocked(ui, "[UNITY_R1_RESTORED]")
	case "closed":
		ui.unityStatusText = "La sesión Unity R1 se cerró correctamente."
	case "host-disconnected":
		ui.unityStatusText = "El trabajador detectó el cierre del Servidor y ejecutó su protección de desconexión."
		iaUnityAppendLocked(ui, "[UNITY_R1_HOST_DISCONNECTED]")
	}
	ui.mu.Unlock()
	iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
}

func unityProgressSummary(raw json.RawMessage) string {
	var progress map[string]any
	if json.Unmarshal(raw, &progress) != nil {
		return "consultando progreso..."
	}
	fields := []string{"initial_terminal", "initial_total", "total", "done", "pending", "gate_reason"}
	parts := make([]string, 0, len(fields))
	for _, name := range fields {
		if value, ok := progress[name]; ok {
			parts = append(parts, fmt.Sprintf("%s=%v", name, value))
		}
	}
	if len(parts) == 0 {
		return "actividad local en curso"
	}
	return strings.Join(parts, " · ")
}

func unityDiagnosticSummary(diagnostic map[string]any) string {
	title, _ := diagnostic["title"].(string)
	message, _ := diagnostic["message"].(string)
	code, _ := diagnostic["code"].(string)
	if title == "" {
		title = "Diagnóstico Unity R1"
	}
	if message == "" {
		message = "La operación no pudo completarse. Revisa el código de diagnóstico."
	}
	if code != "" {
		return title + ": " + message + " [" + code + "]"
	}
	return title + ": " + message
}

func iaUnityCompleteOperation(ui *iaUI, operation, message string, inspected bool) {
	ui.mu.Lock()
	ui.unityOperation = operation
	ui.unityResult = operation + "-complete"
	ui.unityStatusText = message
	if operation == "inspect" {
		ui.unityInspectionOK = inspected
	}
	if operation == "session" {
		ui.unitySessionActive = false
		ui.unitySessionReady = false
	}
	iaUnityAppendLocked(ui, "["+strings.ToUpper(operation)+"_FAILED] "+message)
	ui.mu.Unlock()
	iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
}

func iaUnityPlayNow(ui *iaUI) {
	iaUnitySendCommand(ui, "play-now")
}

func iaUnityCancel(ui *iaUI) {
	iaUnitySendCommand(ui, "cancel")
}

func iaUnityStatus(ui *iaUI) {
	ui.mu.Lock()
	active := ui.unitySessionActive
	copyExe := ui.unityCopyFile
	original := ui.unityOriginalFile
	ui.mu.Unlock()
	if active {
		iaUnitySendCommand(ui, "status")
		return
	}
	if copyExe == "" {
		iaUnitySetStatus(ui, "Selecciona el EXE de una copia independiente para consultar su estado.")
		return
	}
	if original == "" && !iaUnitySelectOriginal(ui) { return }
	iaUnityInspect(ui)
}

func iaUnitySendCommand(ui *iaUI, command string) {
	ui.mu.Lock()
	process := ui.unityProcess
	if process == nil || process.stdin == nil {
		ui.mu.Unlock()
		return
	}
	payload, err := json.Marshal(map[string]string{"command": command})
	if err == nil {
		_, err = io.WriteString(process.stdin, string(payload)+"\n")
	}
	if err != nil {
		iaUnityAppendLocked(ui, "[UNITY_R1_COMMAND_CHANNEL_ERROR]")
	}
	ui.mu.Unlock()
	if err != nil {
		iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
	}
}

func iaUnityRestore(ui *iaUI) {
	if !ui.unityActive { return }
	iaUnityRefreshGameExit(ui)
	ui.mu.Lock()
	copyExe := ui.unityCopyFile
	active := ui.unitySessionActive
	launched := ui.unityGameLaunched
	gameExited := ui.unityGameExited
	busy := ui.busy
	restoring := ui.unityRestoring
	ui.mu.Unlock()
	if copyExe == "" { return }
	if !iaUnityCanRestore(active, launched, gameExited, busy, restoring, true) {
		iaUnitySetStatus(ui, "No se puede restaurar todavía. Cierra el juego y espera a que el Servidor confirme su cierre.")
		return
	}
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16("Se comprobará el manifiesto y se restaurarán únicamente los archivos propios de Unity E1 en la copia seleccionada. El juego debe estar cerrado. ¿Continuar?"))),
		uintptr(unsafe.Pointer(iaUTF16("Restaurar Unity"))), 0x24|0x100)
	if yes != 6 { return }
	if active {
		ui.mu.Lock()
		ui.unityRestoring = true
		ui.mu.Unlock()
		iaUnityRefresh(ui)
		iaUnitySetStatus(ui, "Verificando y restaurando Unity R1 en la copia...")
		iaUnitySendCommand(ui, "restore")
		return
	}
	ui.busy = true
	ui.mu.Lock()
	ui.unityRestoring = true
	ui.unityOperation = "restore"
	ui.unityResult = ""
	ui.mu.Unlock()
	iaUnityRefresh(ui)
	iaUnitySetStatus(ui, "Verificando el manifiesto y restaurando Unity R1...")
	go func() {
		paths, err := unityAssetsFromExecutable()
		var event unityWorkerEvent
		if err == nil {
			command := exec.Command(paths.Runtime, unityRestoreArgs(paths.Runtime, copyExe)...)
			unityPrepareProcess(command)
			var output, stderr bytes.Buffer
			command.Stdout = &output
			command.Stderr = &stderr
			err = command.Run()
			for _, line := range strings.Split(output.String(), "\n") {
				if json.Unmarshal([]byte(strings.TrimSpace(line)), &event) == nil && event.Event != "" { break }
			}
			if err == nil && event.Event == "restored" {
				iaUnityAppend(ui, "[UNITY_R1_RESTORED]")
				iaUnitySetStatus(ui, "Unity R1 restaurado en la copia seleccionada.")
				ui.mu.Lock()
				ui.unityRestoreRequired = false
				ui.unityGameLaunched = false
				ui.unityGameExited = false
				ui.unityGamePID = 0
				ui.unityRestoring = false
				ui.mu.Unlock()
			} else if event.Event == "error" {
				iaUnityAppend(ui, "[UNITY_R1_RESTORE_DIAGNOSTIC] "+unityDiagnosticSummary(event.Diagnostic))
				if encoded := unityDiagnosticJSON(event.Diagnostic); encoded != "" { iaUnityAppend(ui, "[UNITY_R1_DIAGNOSTIC_JSON] "+encoded) }
				iaUnitySetStatus(ui, "No se pudo completar la restauración. Copia el diagnóstico.")
			} else {
				iaUnityAppend(ui, "[UNITY_R1_RESTORE_FAILED]")
				iaUnitySetStatus(ui, "No se pudo completar la restauración. Copia el diagnóstico.")
			}
			if summary := iaUnitySafeStderr(stderr.String()); summary != "" { iaUnityAppend(ui, "[UNITY_R1_RESTORE_STDERR] "+strings.ReplaceAll(summary, "\n", " | ")) }
		}
		if err != nil {
			safe := iaUnitySafeStderr(err.Error())
			if safe == "" { safe = "UNITY_R1_RESTORE_PROCESS_FAILED" }
			iaUnityAppend(ui, "[UNITY_R1_RESTORE_FAILED] "+safe)
			iaUnitySetStatus(ui, "Restauración detenida. Copia el diagnóstico.")
		}
		ui.mu.Lock()
		ui.unityRestoring = false
		ui.unityResult = "restore-complete"
		ui.mu.Unlock()
		iaPostMessage.Call(ui.hwnd, iaWMUnityEvent, 0, 0)
	}()
}

func iaUnityDrain(ui *iaUI) {
	ui.mu.Lock()
	logText := ui.unityLogText
	statusText := ui.unityStatusText
	operation := ui.unityOperation
	result := ui.unityResult
	if result != "" {
		ui.unityResult = ""
		ui.unityOperation = ""
		if operation == "inspect" || operation == "restore" || operation == "session" {
			ui.busy = false
		}
	}
	ui.mu.Unlock()
	if ui.unityLogs != 0 {
		iaSet(ui.unityLogs, logText)
		iaSendMessage.Call(ui.unityLogs, 0x00B1, ^uintptr(0), ^uintptr(0))
		iaSendMessage.Call(ui.unityLogs, 0x00B7, 0, 0)
	}
	if ui.unityStatus != 0 && statusText != "" {
		iaSet(ui.unityStatus, statusText)
	}
	iaUnityRefresh(ui)
}

func iaUnityCopyDiagnostics(ui *iaUI) error {
	ui.mu.Lock()
	text := ui.unityLogText
	ui.mu.Unlock()
	if text == "" {
		text = "Unity R1: todavía no hay diagnóstico."
	}
	return iaCopyDiagnostics(ui.hwnd, text)
}

