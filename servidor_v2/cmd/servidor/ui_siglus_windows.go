//go:build windows

package main

import (
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"unsafe"
)

const iaSiglusProfileAuto = -1

func iaCreateSiglusControls(ui *iaUI) {
	h := ui.hwnd
	ui.siglusInfo = iaControl(h, "STATIC", "1. Selecciona SiglusEngine.exe de la instalación completa y cerrada del juego SIGLUS:", 0, 230, 187, 780, 34, 0)
	ui.siglusInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.siglusBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdSiglusBrowse)
	ui.siglusInstall = iaControl(h, "BUTTON", "2. INSTALAR TRADUCTOR", 0, 230, 302, 326, 59, iaCmdSiglusInstall)
	ui.siglusOpen = iaControl(h, "BUTTON", "Estado IA Traductora", 0, 566, 302, 446, 59, iaCmdSiglusOpen)
	ui.siglusRestore = iaControl(h, "BUTTON", "Restaurar SIGLUS", 0, 501, 710, 274, 36, iaCmdSiglusRestore)
	ui.siglusLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.siglusStatus = iaControl(h, "STATIC", "Selecciona SiglusEngine.exe. El instalador conservará el juego y sus Scene*.pck.", 0, 230, 664, 773, 39, 0)
	iaSiglusLog(ui, "[IA_SIGLUS_LIVE_BETA] Adaptador nativo x86 + OPUS JA/EN + memoria persistente. La instalación es en la carpeta del juego; no se crea una copia ni se reescriben los PCK.")
}

func iaSiglusLog(ui *iaUI, line string) {
	ui.mu.Lock()
	if ui.siglusLogText != "" {
		ui.siglusLogText += "\r\n"
	}
	ui.siglusLogText += line
	if len(ui.siglusLogText) > 30000 {
		ui.siglusLogText = ui.siglusLogText[len(ui.siglusLogText)-30000:]
	}
	ui.siglusProgress = line
	ui.mu.Unlock()
	if ui.hwnd != 0 {
		iaPostMessage.Call(ui.hwnd, iaWMSiglusProgress, 0, 0)
	}
}

func iaSiglusDrain(ui *iaUI) {
	ui.mu.Lock()
	logText := ui.siglusLogText
	status := ui.siglusProgress
	ui.mu.Unlock()
	if ui.siglusLogs != 0 {
		iaSet(ui.siglusLogs, logText)
		iaSendMessage.Call(ui.siglusLogs, 0x00B1, ^uintptr(0), ^uintptr(0))
		iaSendMessage.Call(ui.siglusLogs, 0x00B7, 0, 0)
	}
	if ui.siglusStatus != 0 && status != "" {
		iaSet(ui.siglusStatus, status)
	}
}

func iaRefreshSiglus(ui *iaUI) {
	active := ui.siglusActive && !ui.busy
	for _, handle := range []uintptr{ui.siglusBrowse} {
		if handle != 0 {
			value := uintptr(0)
			if active {
				value = 1
			}
			iaEnableWindow.Call(handle, value)
		}
	}
	if ui.siglusInstall != 0 {
		value := uintptr(0)
		if active && ui.siglusFile != "" {
			value = 1
		}
		iaEnableWindow.Call(ui.siglusInstall, value)
	}
	if ui.siglusOpen != 0 {
		value := uintptr(0)
		if active && ui.siglusFile != "" {
			value = 1
		}
		iaEnableWindow.Call(ui.siglusOpen, value)
	}
	if ui.siglusRestore != 0 {
		value := uintptr(0)
		if active && ui.siglusFile != "" && siglusLiveInstallExists(ui.siglusFile) {
			value = 1
		}
		iaEnableWindow.Call(ui.siglusRestore, value)
	}
}

func iaSiglusSelect(ui *iaUI) {
	if ui.busy || !ui.siglusActive {
		return
	}
	selected, err := iaChooseFile(ui.hwnd, iaExeFilterUTF16(), "Selecciona SiglusEngine.exe de la instalación completa y cerrada")
	if err != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_SELECTOR_ERROR] No se pudo abrir el selector.")
		iaSet(ui.siglusStatus, "No se pudo abrir el selector de archivos.")
		return
	}
	if selected == "" {
		iaSiglusLog(ui, "[IA_SIGLUS_SELECTOR_CANCELADO] Se conserva la selección anterior.")
		return
	}
	ui.siglusFile = ""
	ui.siglusResultGame = ""
	iaSet(ui.siglusInput, "")
	iaRefreshSiglus(ui)
	detection, err := siglusDetectEngine(selected)
	if err != nil {
		code := iaSafeInstallCode(err.Error())
		iaSiglusLog(ui, "["+code+"]")
		if code == "IA_SIGLUS_OVERLAY_REQUIRES_BASE_GAME" {
			iaSet(ui.siglusStatus, "El paquete seleccionado es un mod/overlay y no incluye Scene*.pck. Selecciona la carpeta completa del juego base con SiglusEngine y sus paquetes Scene*.pck.")
		} else if code == "IA_SIGLUS_SCENE_PCK_NO_ENCONTRADO" {
			iaSet(ui.siglusStatus, "Faltan Scene*.pck. Selecciona la instalación completa del juego, no solo un paquete de recursos.")
		} else {
			iaSet(ui.siglusStatus, "No se reconoce un juego Siglus compatible con Scene*.pck.")
		}
		return
	}
	ui.siglusFile = detection.EngineEXE
	iaSet(ui.siglusInput, detection.EngineEXE)
	iaSiglusLog(ui, "[IA_SIGLUS_DETECTADO] Scene*.pck y SiglusEngine.exe verificados.")
	iaSet(ui.siglusStatus, "Juego Siglus detectado. Listo para preparar la IA dinámica.")
	iaRefreshSiglus(ui)
}


func iaStartSiglus(ui *iaUI) {
	if !ui.siglusActive || ui.busy || ui.siglusFile == "" {
		return
	}
	question := "Se instalará el traductor SIGLUS y su lanzador SIGLUS IA.exe dentro de la carpeta del juego. No se creará una copia ni se modificarán el EXE original o los Scene*.pck. Después podrás abrir SIGLUS IA.exe para iniciar el juego original con el adaptador LIVE. ¿Continuar?"
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(
		ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16(question))),
		uintptr(unsafe.Pointer(iaUTF16("IA Traductora · Siglus experimental"))),
		0x24|0x100,
	)
	if yes != 6 {
		return
	}
	ui.busy = true
	ui.siglusResultGame = ""
	ui.mu.Lock()
	ui.siglusLogText = ""
	ui.siglusProgress = "Instalando IA Traductora dentro de la carpeta del juego..."
	ui.mu.Unlock()
	iaRefreshSiglus(ui)
	iaSiglusDrain(ui)
	game := ui.siglusFile
	go func() {
		result := "IA_SIGLUS_FALLO"
		final := ""
		defer func() {
			if recover() != nil {
				result = "IA_SIGLUS_FALLO_RECUPERADO"
				final = ""
			}
			ui.mu.Lock()
			ui.siglusResult = result
			ui.siglusResultGame = final
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd, iaWMSiglusDone, 0, 0)
		}()
		executable, runErr := os.Executable()
		if runErr != nil {
			result = "IA_SIGLUS_PAQUETE_NO_LEIBLE"
			return
		}
		pkg, runErr := readPackage(executable)
		if runErr != nil {
			result = iaSafeInstallCode(runErr.Error())
			return
		}
		defer pkg.Close()
		if runErr = siglusInstallLive(game, pkg); runErr != nil {
			result = iaSafeInstallCode(runErr.Error())
			return
		}
		if _, _, _, _, _, runErr = siglusVerifyLiveInstallation(game, pkg); runErr != nil {
			result = iaSafeInstallCode(runErr.Error())
			return
		}
		final = game
		result = "IA_SIGLUS_LIVE_INSTALLED|" + final
	}()
}

func iaSiglusFinish(ui *iaUI) {
	ui.mu.Lock()
	result := ui.siglusResult
	final := ui.siglusResultGame
	ui.siglusResult = ""
	ui.mu.Unlock()
	ui.busy = false
	iaRefreshSiglus(ui)

	if strings.HasPrefix(result, "IA_SIGLUS_LIVE_INSTALLED|") {
		parts := strings.SplitN(result, "|", 2)
		if len(parts) == 2 {
			final = parts[1]
			ui.siglusResultGame = final
			iaSiglusLog(ui, "[IA_SIGLUS_LIVE_INSTALLED] Instalación correcta. SIGLUS IA.exe, el trabajador OPUS y el adaptador LIVE quedaron en la carpeta del juego. El motor original y Scene*.pck no se modificaron.")
			ui.mu.Lock()
			ui.siglusProgress = "Se instaló correctamente. Abre SIGLUS IA.exe en la carpeta del juego para iniciar el juego original."
			ui.mu.Unlock()
			iaSiglusDrain(ui)
			iaSet(ui.siglusStatus, "Se instaló correctamente. Abre SIGLUS IA.exe dentro de la carpeta del juego.")
			iaRefreshSiglus(ui)
			return
		}
	}
	if strings.HasPrefix(result, "IA_SIGLUS_LIVE_READY|") {
		parts := strings.SplitN(result, "|", 5)
		if len(parts) == 5 {
			final = parts[1]
			ui.siglusResultGame = final
			iaSiglusLog(ui, "[IA_SIGLUS_LIVE_READY] Textos preparados en memoria: "+parts[2]+". Rechazados por control de calidad: "+parts[3]+".")
			if parts[4] == "true" {
				iaSiglusLog(ui, "[IA_SIGLUS_LIVE_PARTIAL] Se alcanzó el límite de 25 segundos. Se conserva la memoria parcial; el worker LIVE completará traducciones bajo demanda.")
			}
			iaSiglusLog(ui, "[IA_SIGLUS_SIDECAR_INSTALADO] SIGLUS IA.exe y el adaptador se instalaron junto al juego. El EXE original y los Scene*.pck permanecen intactos: "+filepath.Dir(final))
			ui.mu.Lock()
			ui.siglusProgress = "IA preparada. Abre el mismo juego con traducción dinámica."
			ui.mu.Unlock()
			iaSiglusDrain(ui)
			iaSet(ui.siglusStatus, "IA preparada. Pulsa ABRIR JUEGO CON IA.")
			iaRefreshSiglus(ui)
			iaUser32.NewProc("MessageBoxW").Call(
				ui.hwnd,
				uintptr(unsafe.Pointer(iaUTF16("La IA está preparada en la misma instalación.\n\nSe añadió SIGLUS IA.exe y el adaptador LIVE en IA Traductora/SIGLUS. El EXE original y los Scene*.pck no se modificaron.\n\nPulsa ABRIR JUEGO CON IA para iniciar el juego original."))),
				uintptr(unsafe.Pointer(iaUTF16("IA Traductora · Siglus LIVE beta"))),
				0x40,
			)
			return
		}
	}
	if result == "IA_SIGLUS_LIVE_RESTORED" {
		iaSiglusLog(ui, "[IA_SIGLUS_LIVE_RESTORED] Se retiró el launcher y el adaptador. El juego original, Scene*.pck, partidas y memoria permanecen intactos.")
		iaSet(ui.siglusStatus, "SIGLUS restaurado. La memoria de traducción se conserva.")
		iaSiglusDrain(ui)
		iaRefreshSiglus(ui)
		return
	}
	if result == "IA_SIGLUS_LIVE_GAME_STARTED" {
		iaSiglusLog(ui, "[IA_SIGLUS_LIVE_STARTED] Adaptador y trabajador confirmados. El juego continúa en su propia ventana; el servidor vuelve a estar disponible.")
		iaSet(ui.siglusStatus, "SIGLUS LIVE activo. Puedes seguir usando el servidor; al cerrar el juego se conservará la memoria.")
		iaSiglusDrain(ui)
		iaRefreshSiglus(ui)
		return
	}
	if result == "IA_SIGLUS_LIVE_GAME_CLOSED" {
		iaSiglusLog(ui, "[IA_SIGLUS_LIVE_CLOSED] El juego se cerró. La memoria persistente se conserva.")
		iaSet(ui.siglusStatus, "Sesión LIVE finalizada. La memoria de traducción se conserva.")
		iaSiglusDrain(ui)
		iaRefreshSiglus(ui)
		return
	}
	code := iaSafeInstallCode(result)
	iaSiglusLog(ui, "["+code+"]")
	if code == "IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE" {
		iaSet(ui.siglusStatus, "No se pudo identificar el perfil de las escenas. El original permanece intacto.")
	} else if code == "IA_SIGLUS_LIVE_WORKER_NOT_STARTED" ||
		code == "IA_SIGLUS_LIVE_WORKER_NOT_READY" {
		iaSet(ui.siglusStatus, "No se pudo confirmar la conexión del trabajador OPUS. El juego no se inició; revisa el diagnóstico y vuelve a intentarlo.")
	} else {
		iaSet(ui.siglusStatus, "La beta LIVE no pudo terminar. El juego original permanece intacto; revisa el diagnóstico.")
	}
	iaRefreshSiglus(ui)
}

func iaSiglusStatus(ui *iaUI) {
	if !ui.siglusActive || ui.busy || ui.siglusFile == "" {
		return
	}
	if !siglusLiveInstallExists(ui.siglusFile) {
		iaSiglusLog(ui, "[IA_SIGLUS_NO_INSTALADO] No se encontró una instalación LIVE válida para este juego.")
		iaSet(ui.siglusStatus, "La IA Traductora todavía no está instalada en este juego.")
		return
	}
	detection, err := siglusDetectEngine(ui.siglusFile)
	if err != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_ESTADO_ERROR] "+iaSafeInstallCode(err.Error()))
		iaSet(ui.siglusStatus, "No se pudo verificar el estado de la instalación.")
		return
	}
	cacheRoot, err := siglusCacheRoot(detection)
	if err != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_CACHE_ERROR] "+iaSafeInstallCode(err.Error()))
		iaSet(ui.siglusStatus, "La instalación existe, pero no se pudo leer su memoria local.")
		return
	}
	status, statusErr := siglusReadLatestLiveStatus(cacheRoot)
	if statusErr != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_INSTALADO_SESION_NO_INICIADA] SIGLUS IA.exe está instalado. Todavía no se ha abierto una sesión del juego.")
		iaSet(ui.siglusStatus, "IA Traductora instalada. Abre SIGLUS IA.exe en la carpeta del juego.")
		return
	}
	summary := "[IA_SIGLUS_LIVE_STATUS] fase="+status.Phase+
		" · precargadas="+strconv.Itoa(status.Warmed)+
		" · solicitudes="+strconv.Itoa(status.Requests)+
		" · traducidas="+strconv.Itoa(status.Translated)+
		" · rechazadas="+strconv.Itoa(status.Rejected)
	if status.Error != "" {
		summary += " · error="+status.Error
	}
	iaSiglusLog(ui, summary)
	if status.Phase == "ready" {
		iaSet(ui.siglusStatus, "SIGLUS LIVE conectado. Traducciones: "+strconv.Itoa(status.Translated)+". Rechazadas: "+strconv.Itoa(status.Rejected)+".")
	} else if status.Phase == "failed" {
		iaSet(ui.siglusStatus, "SIGLUS LIVE informó un error. Copia el diagnóstico para revisarlo.")
	} else {
		iaSet(ui.siglusStatus, "Último estado SIGLUS LIVE: "+status.Phase+".")
	}
}
func iaSiglusRestore(ui *iaUI) {
	if !ui.siglusActive || ui.busy || ui.siglusFile == "" {
		return
	}
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(
		ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16("Se retirarán SIGLUS IA.exe y los archivos propios del adaptador. El EXE original, Scene*.pck, partidas y memoria de traducción se conservarán. Cierra el juego antes de continuar. ¿Restaurar?"))),
		uintptr(unsafe.Pointer(iaUTF16("IA Traductora · Restaurar SIGLUS"))),
		0x24|0x100,
	)
	if yes != 6 {
		return
	}
	ui.busy = true
	ui.mu.Lock()
	ui.siglusResult = ""
	ui.siglusResultGame = ""
	ui.siglusProgress = "Verificando y retirando los archivos propios de SIGLUS LIVE..."
	ui.mu.Unlock()
	iaRefreshSiglus(ui)
	iaSiglusDrain(ui)
	engine := ui.siglusFile
	go func() {
		result := "IA_SIGLUS_LIVE_RESTORE_FAIL"
		defer func() {
			if recover() != nil {
				result = "IA_SIGLUS_LIVE_RESTORE_FAIL"
			}
			ui.mu.Lock()
			ui.siglusResult = result
			ui.siglusResultGame = ""
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd, iaWMSiglusDone, 0, 0)
		}()
		if err := siglusRestoreLive(engine); err != nil {
			result = iaSafeInstallCode(err.Error())
			return
		}
		result = "IA_SIGLUS_LIVE_RESTORED"
	}()
}

func iaSiglusOpen(ui *iaUI) {
	if !ui.siglusActive || ui.busy || ui.siglusResultGame == "" {
		return
	}
	engine := ui.siglusResultGame
	question := "Se leerán los Scene*.pck originales y se preparará la memoria durante un máximo de 25 segundos. Luego se iniciará el juego original con SIGLUS LIVE. No se creará una segunda carpeta ni se modificarán el EXE o los PCK originales. ¿Abrir el juego?"
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(
		ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16(question))),
		uintptr(unsafe.Pointer(iaUTF16("IA Traductora · Siglus LIVE beta"))),
		0x24|0x100,
	)
	if yes != 6 {
		return
	}
	ui.busy = true
	ui.mu.Lock()
	ui.siglusLogText = ""
	ui.siglusProgress = "Preparando escenas y memoria SIGLUS durante un máximo de 25 segundos..."
	ui.mu.Unlock()
	iaRefreshSiglus(ui)
	iaSiglusDrain(ui)
	go func() {
		result := "IA_SIGLUS_LIVE_LAUNCH_FAIL"
		defer func() {
			if recover() != nil {
				result = "IA_SIGLUS_LIVE_LAUNCH_FAIL"
			}
			ui.mu.Lock()
			ui.siglusResult = result
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd, iaWMSiglusDone, 0, 0)
		}()
		executable, err := os.Executable()
		if err != nil {
			result = "IA_SIGLUS_PAQUETE_NO_LEIBLE"
			return
		}
		pkg, err := readPackage(executable)
		if err != nil {
			result = iaSafeInstallCode(err.Error())
			return
		}
		defer pkg.Close()

		_, translated, rejected, timedOut, warmErr := siglusWarmLiveCache(engine, pkg, func(line string) {
			iaSiglusLog(ui, line)
		})
		if warmErr != nil {
			code := iaSafeInstallCode(warmErr.Error())
			if code == "IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE" ||
				code == "IA_SIGLUS_PERFIL_TOOL_FALLO" ||
				code == "IA_SIGLUS_PERFILES_DE_ESCENA_INCOMPATIBLES" {
				iaSiglusLog(ui, "[IA_SIGLUS_LIVE_PREWARM_SKIPPED] No se pudo exportar el catálogo de escenas con el perfil automático. Se continúa con traducción LIVE bajo demanda.")
			} else {
				result = code
				return
			}
		} else {
			iaSiglusLog(ui, "[IA_SIGLUS_LIVE_PREWARM_READY] Preparadas: "+strconv.Itoa(translated)+". Rechazadas por calidad: "+strconv.Itoa(rejected)+".")
			if timedOut {
				iaSiglusLog(ui, "[IA_SIGLUS_LIVE_PREWARM_PARTIAL] Se alcanzó el límite de 25 segundos. El worker completará los textos restantes bajo demanda.")
			}
		}

		if err = siglusRunLiveProbe(engine, pkg, func(line string) {
			iaSiglusLog(ui, line)
		}); err != nil {
			result = iaSafeInstallCode(err.Error())
			return
		}
		result = "IA_SIGLUS_LIVE_GAME_STARTED"
	}()
}
