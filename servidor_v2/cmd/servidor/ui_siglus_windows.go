//go:build windows

package main

import (
	"os"
	"path/filepath"
	"unsafe"
)

const iaSiglusProfileAuto = -1

func iaCreateSiglusControls(ui *iaUI) {
	h := ui.hwnd
	ui.siglusInfo = iaControl(h, "STATIC", "1. Selecciona SiglusEngine.exe de la instalación completa y cerrada del juego SIGLUS:", 0, 230, 187, 780, 34, 0)
	ui.siglusInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.siglusBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdSiglusBrowse)
	ui.siglusInstall = iaControl(h, "BUTTON", "2. INSTALAR TRADUCTOR", 0, 230, 302, 326, 59, iaCmdSiglusInstall)
	ui.siglusStatusBtn = iaControl(h, "BUTTON", "Estado IA Traductora", 0, 566, 302, 446, 59, iaCmdSiglusStatus)
	ui.siglusLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.siglusStatus = iaControl(h, "STATIC", "Selecciona el juego SIGLUS completo para instalar la IA Traductora.", 0, 230, 664, 773, 39, 0)
	// Match the bottom action row used by FLASH, SRPG and the other motors.
	ui.siglusRestore = iaControl(h, "BUTTON", "Restaurar SIGLUS", 0, 501, 710, 274, 36, iaCmdSiglusRestore)
	iaSiglusLog(ui, "[IA_SIGLUS_LIVE_BETA] El instalador coloca el adaptador. Al abrir SIGLUS IA.exe, prepara de forma reversible las opciones tipo 3 de Scene*.pck con el mismo OPUS y restaura los paquetes al cerrar el juego; los diálogos siguen por la ruta LIVE.")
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
	if ui.siglusStatusBtn != 0 {
		value := uintptr(0)
		if active && ui.siglusFile != "" {
			value = 1
		}
		iaEnableWindow.Call(ui.siglusStatusBtn, value)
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
	iaSet(ui.siglusStatus, "Juego SIGLUS detectado. Listo para instalar IA Traductora.")
	iaRefreshSiglus(ui)
}

func iaStartSiglus(ui *iaUI) {
	if !ui.siglusActive || ui.busy || ui.siglusFile == "" {
		return
	}
	question := "Se instalarán SIGLUS IA.exe y el adaptador LIVE. Al abrir el juego, el lanzador preparará con OPUS las opciones almacenadas como registros tipo 3 en Scene*.pck, usando copias de seguridad verificadas y restaurándolas al cerrar el juego. Los diálogos, nombres y textos visibles seguirán usando el hook LIVE y la misma memoria OPUS. Si la preparación falla, el juego no se inicia y los paquetes se restauran. ¿Continuar?"
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(
		ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16(question))),
		uintptr(unsafe.Pointer(iaUTF16("IA Traductora · SIGLUS LIVE beta"))),
		0x24|0x100,
	)
	if yes != 6 {
		return
	}
	ui.busy = true
	ui.mu.Lock()
	ui.siglusResult = ""
	ui.siglusLogText = ""
	ui.siglusProgress = "Instalando IA Traductora dentro de la carpeta del juego..."
	ui.mu.Unlock()
	iaRefreshSiglus(ui)
	iaSiglusDrain(ui)
	iaSiglusLog(ui, "[IA_SIGLUS_INSTALACION_INICIADA] Instalando IA Traductora...")
	game := ui.siglusFile
	go func() {
		result := "IA_SIGLUS_FALLO"
		defer func() {
			if recover() != nil {
				result = "IA_SIGLUS_FALLO_RECUPERADO"
			}
			ui.mu.Lock()
			ui.siglusResult = result
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd, iaWMSiglusDone, 0, 0)
		}()
		iaSiglusLog(ui, "[IA_SIGLUS_PAQUETE] Abriendo y verificando el paquete del servidor...")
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
		iaSiglusLog(ui, "[IA_SIGLUS_LIVE_INSTALANDO] Instalando runtime y adaptador SIGLUS LIVE...")
		if runErr = siglusInstallLiveWithProgress(game, pkg, func(message string) {
			iaSiglusLog(ui, "[IA_SIGLUS_PROGRESO] "+message)
		}); runErr != nil {
			result = iaSafeInstallCode(runErr.Error())
			return
		}
		// Installation verifies only the runtime files. The launcher prepares
		// type-3 choice records reversibly at game start; dialogue and other
		// rendered text continue through the shared asynchronous OPUS pipe.
		if _, _, _, _, _, runErr = siglusVerifyLiveInstallation(game, pkg); runErr != nil {
			result = iaSafeInstallCode(runErr.Error())
			return
		}
		iaSiglusLog(ui, "[IA_SIGLUS_INSTALACION_LISTA] Adaptador y trabajador verificados. Las opciones se prepararán antes de iniciar el motor; los diálogos seguirán por OPUS LIVE.")
		result = "IA_SIGLUS_LIVE_INSTALLED"
	}()
}

func iaSiglusFinish(ui *iaUI) {
	ui.mu.Lock()
	result := ui.siglusResult
	ui.siglusResult = ""
	ui.mu.Unlock()
	ui.busy = false
	iaRefreshSiglus(ui)

	if result == "IA_SIGLUS_LIVE_INSTALLED_PARTIAL" {
		iaSiglusLog(ui, "[IA_SIGLUS_LIVE_INSTALLED_PARTIAL] La instalación del adaptador quedó incompleta. La memoria ya guardada se conserva.")
		ui.mu.Lock()
		ui.siglusProgress = "Instalación parcial; revisa el diagnóstico y vuelve a instalar."
		ui.mu.Unlock()
		iaSiglusDrain(ui)
		iaSet(ui.siglusStatus, "Instalación parcial. Puedes repetir la instalación para completar los archivos.")
		iaRefreshSiglus(ui)
		iaUser32.NewProc("MessageBoxW").Call(
			ui.hwnd,
			uintptr(unsafe.Pointer(iaUTF16("El adaptador quedó instalado parcialmente. Repite la instalación desde el Servidor para completar los archivos; la memoria ya guardada se conserva y los paquetes originales del juego no se modifican."))),
			uintptr(unsafe.Pointer(iaUTF16("IA Traductora · SIGLUS LIVE beta"))),
			0x40,
		)
		return
	}
	if result == "IA_SIGLUS_LIVE_INSTALLED" {
		iaSiglusLog(ui, "[IA_SIGLUS_LIVE_INSTALLED] Instalación completada. SIGLUS IA.exe preparará las opciones tipo 3 y restaurará Scene*.pck al cerrar el juego; los diálogos usarán la ruta OPUS LIVE.")
		ui.mu.Lock()
		ui.siglusProgress = "Instalación completada; traducción LIVE bajo demanda."
		ui.mu.Unlock()
		iaSiglusDrain(ui)
		iaSet(ui.siglusStatus, "Instalación completada. Abre SIGLUS IA.exe para preparar las opciones y activar la traducción LIVE de diálogos.")
		iaRefreshSiglus(ui)
		iaUser32.NewProc("MessageBoxW").Call(
			ui.hwnd,
			uintptr(unsafe.Pointer(iaUTF16("Se instaló correctamente. Al abrir SIGLUS IA.exe, las opciones tipo 3 se prepararán con OPUS antes de iniciar el motor y se restaurarán al cerrar el juego. Los diálogos seguirán traduciendo por la ruta LIVE. Si la preparación no termina o no valida todas las opciones, el juego no se iniciará."))),
			uintptr(unsafe.Pointer(iaUTF16("IA Traductora · SIGLUS LIVE beta"))),
			0x40,
		)
		return
	}
	if result == "IA_SIGLUS_LIVE_RESTORED" {
		iaSiglusLog(ui, "[IA_SIGLUS_LIVE_RESTORED] Se retiró el launcher y el adaptador. El juego original, Scene*.pck, partidas y memoria permanecen intactos.")
		iaSet(ui.siglusStatus, "SIGLUS restaurado. La memoria de traducción se conserva.")
		iaSiglusDrain(ui)
		iaRefreshSiglus(ui)
		return
	}
	code := iaSafeInstallCode(result)
	iaSiglusLog(ui, "["+code+"]")
	if code == "IA_SIGLUS_ENGINE_ARQUITECTURA_NO_COMPATIBLE" {
		iaSet(ui.siglusStatus, "Este ejecutable SIGLUS no es x86 compatible. No se modificó el juego.")
	} else if code == "IA_SIGLUS_LIVE_ARCHIVO_AJENO_EXISTE" {
		iaSet(ui.siglusStatus, "Ya existe un archivo con el nombre del launcher. No se sobrescribió; revisa el diagnóstico.")
	} else if code == "IA_SIGLUS_LIVE_VERSION_DISTINTA_RESTAURAR_PRIMERO" {
		iaSet(ui.siglusStatus, "Hay una versión anterior instalada. Pulsa Restaurar SIGLUS y después instala esta beta.")
	} else {
		iaSet(ui.siglusStatus, "La instalación no pudo completarse. El juego original permanece intacto; revisa el diagnóstico.")
	}
	iaRefreshSiglus(ui)
}

func iaSiglusStatus(ui *iaUI) {
	if !ui.siglusActive || ui.busy || ui.siglusFile == "" {
		return
	}
	detection, err := siglusDetectEngine(ui.siglusFile)
	if err != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_STATUS_ENGINE_INVALIDO]")
		iaSet(ui.siglusStatus, "No se pudo verificar el juego seleccionado.")
		iaSiglusDrain(ui)
		return
	}
	paths := siglusLivePaths(detection)
	receipt, err := siglusLiveReadReceipt(paths.Receipt)
	if err != nil || receipt.State != "active" {
		iaSiglusLog(ui, "[IA_SIGLUS_STATUS_NO_INSTALADA] No existe una instalación LIVE activa.")
		iaSet(ui.siglusStatus, "La IA Traductora todavía no está instalada en este juego.")
		iaSiglusDrain(ui)
		return
	}
	if err = siglusLiveIdentityMatches(receipt, detection); err != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_STATUS_JUEGO_CAMBIADO]")
		iaSet(ui.siglusStatus, "El juego cambió desde la instalación. Reinstala la IA Traductora para verificarlo.")
		iaSiglusDrain(ui)
		return
	}
	if err = siglusLiveVerifyFiles(paths, receipt); err != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_STATUS_ARCHIVOS_INVALIDOS]")
		iaSet(ui.siglusStatus, "La instalación existe, pero uno de sus archivos cambió o falta. Reinstala para repararla.")
		iaSiglusDrain(ui)
		return
	}
	cacheRoot, cacheErr := siglusCacheRoot(detection)
	if cacheErr != nil || receipt.CacheKey == "" || receipt.CacheKey != filepath.Base(cacheRoot) {
		iaSiglusLog(ui, "[IA_SIGLUS_STATUS_ACTUALIZACION_REQUERIDA] La instalación anterior necesita actualizar su configuración de lanzamiento.")
		iaSet(ui.siglusStatus, "Instalación anterior detectada. Pulsa 2. INSTALAR TRADUCTOR para actualizarla.")
		iaSiglusDrain(ui)
		return
	}
	iaSiglusLog(ui, "[IA_SIGLUS_STATUS_FILES_OK] Archivos instalados y huellas SHA-256 verificadas. El hook y OPUS se confirman al iniciar SIGLUS IA.exe.")
	iaSet(ui.siglusStatus, "Archivos verificados. Inicia SIGLUS IA.exe para probar el hook y OPUS.")
	iaSiglusDrain(ui)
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
