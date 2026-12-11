//go:build windows

package main

import (
	"errors"
	"os"
	"runtime"
	"strconv"
	"strings"
	"syscall"
	"unsafe"
)

func iaCreateSiglusControls(ui *iaUI) {
	h := ui.hwnd
	ui.siglusInfo = iaControl(h, "STATIC", "1. Selecciona SiglusEngine.exe de una copia cerrada del juego SIGLUS:", 0, 230, 187, 780, 34, 0)
	ui.siglusInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.siglusBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdSiglusBrowse)
	ui.siglusProfileLabel = iaControl(h, "STATIC", "Perfil (AUTO / 0-11):", 0, 750, 270, 140, 28, 0)
	ui.siglusProfile = iaControl(h, "EDIT", "AUTO", iaWSBorder, 895, 267, 117, 32, 0)
	ui.siglusInstall = iaControl(h, "BUTTON", "CREAR COPIA TRADUCIDA (BETA)", 0, 230, 302, 326, 59, iaCmdSiglusInstall)
	ui.siglusOpen = iaControl(h, "BUTTON", "ABRIR COPIA TRADUCIDA", 0, 566, 302, 446, 59, iaCmdSiglusOpen)
	ui.siglusLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.siglusStatus = iaControl(h, "STATIC", "Selecciona una copia cerrada de SIGLUS. El original se conservará.", 0, 230, 664, 773, 39, 0)
	iaSiglusLog(ui, "[IA_SIGLUS_BETA] SiglusSceneScriptUtility 0.5.10 + OPUS japonés/inglés. Scene*.pck, diálogos y nombres; copia independiente.")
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
	for _, handle := range []uintptr{ui.siglusBrowse, ui.siglusProfile} {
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
		if active && ui.siglusResultGame != "" {
			value = 1
		}
		iaEnableWindow.Call(ui.siglusOpen, value)
	}
}

func iaSiglusSelect(ui *iaUI) {
	if ui.busy || !ui.siglusActive {
		return
	}
	selected, err := iaChooseFile(ui.hwnd, iaExeFilterUTF16(), "Selecciona SiglusEngine.exe de una copia cerrada")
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
	iaSet(ui.siglusStatus, "Juego Siglus detectado. Listo para crear la copia traducida.")
	iaRefreshSiglus(ui)
}

func iaParseSiglusProfile(profileText string) (int, error) {
    profileText = strings.TrimSpace(profileText)
    if strings.EqualFold(profileText, "AUTO") {
        return -1, nil
    }
    value, err := strconv.Atoi(profileText)
    if err != nil || value < 0 || value > 11 {
        return 0, errors.New("IA_SIGLUS_PERFIL_INVALIDO")
    }
    return value, nil
}

func iaSiglusReadProfile(ui *iaUI) (int, error) {
    if ui.siglusProfile == 0 {
        return 0, errors.New("IA_SIGLUS_PERFIL_INVALIDO")
    }
    buffer := make([]uint16, 32)
    count, _, _ := iaUser32.NewProc("GetWindowTextW").Call(
        ui.siglusProfile,
        uintptr(unsafe.Pointer(&buffer[0])),
        uintptr(len(buffer)),
    )
    runtime.KeepAlive(buffer)
    return iaParseSiglusProfile(syscall.UTF16ToString(buffer[:int(count)]))
}

func iaStartSiglus(ui *iaUI) {
	if !ui.siglusActive || ui.busy || ui.siglusFile == "" {
		return
	}
	profile, err := iaSiglusReadProfile(ui)
	if err != nil {
		iaSiglusLog(ui, "[IA_SIGLUS_PERFIL_INVALIDO] El perfil debe ser AUTO o un número entre 0 y 11.")
		iaSet(ui.siglusStatus, "Selecciona AUTO o un perfil Siglus válido (0-11).")
		return
	}
	question := "Se creará una copia completa del juego y se traducirán sus escenas con OPUS japonés e inglés a español. El juego original y sus Scene*.pck no se modificarán. Puede requerir espacio adicional y varios minutos. ¿Continuar?"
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
	ui.siglusProgress = "Preparando el motor Siglus..."
	ui.mu.Unlock()
	iaRefreshSiglus(ui)
	iaSiglusDrain(ui)
	game := ui.siglusFile
	go func() {
		result := "IA_SIGLUS_FALLO"
		final := ""
		translated, rejected := 0, 0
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
		final, translated, rejected, runErr = siglusTranslateGame(game, profile, pkg, func(line string) {
			iaSiglusLog(ui, line)
		})
		if runErr != nil {
			result = iaSafeInstallCode(runErr.Error())
			final = ""
			return
		}
		result = "IA_SIGLUS_COPIA_LISTA|" + final + "|" + strconv.Itoa(translated) + "|" + strconv.Itoa(rejected)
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
	if strings.HasPrefix(result, "IA_SIGLUS_COPIA_LISTA|") {
		parts := strings.SplitN(result, "|", 4)
		if len(parts) == 4 {
			final = parts[1]
			ui.siglusResultGame = final
			iaSiglusLog(ui, "[IA_SIGLUS_COPIA_LISTA] Textos traducidos: "+parts[2]+". Rechazados por control de calidad: "+parts[3]+".")
			iaSiglusLog(ui, "[IA_SIGLUS_ORIGINAL_INTACTO] La copia experimental está lista en: "+final)
			ui.mu.Lock()
			ui.siglusProgress = "Beta lista. El juego original permanece intacto."
			ui.mu.Unlock()
			iaSiglusDrain(ui)
			iaSet(ui.siglusStatus, "Beta lista. El juego original permanece intacto.")
			iaRefreshSiglus(ui)
			iaUser32.NewProc("MessageBoxW").Call(
				ui.hwnd,
				uintptr(unsafe.Pointer(iaUTF16("Copia Siglus traducida creada:\n"+final+"\n\nEl original no fue modificado. Se conservaron todos los Scene*.pck originales como respaldos dentro de la copia."))),
				uintptr(unsafe.Pointer(iaUTF16("IA Traductora · Siglus beta"))),
				0x40,
			)
			return
		}
	}
	code := iaSafeInstallCode(result)
	iaSiglusLog(ui, "["+code+"]")
	if code == "IA_SIGLUS_PERFIL_AUTO_NO_DISPONIBLE" {
		iaSet(ui.siglusStatus, "AUTO no pudo detectar el perfil: Scene*.pck no contiene fuentes originales. Introduce un perfil manual de 0 a 11 y vuelve a probar.")
	} else {
		iaSet(ui.siglusStatus, "La beta no pudo terminar. El original permanece intacto; revisa el diagnóstico.")
	}
	iaRefreshSiglus(ui)
}

func iaSiglusOpen(ui *iaUI) {
	if !ui.siglusActive || ui.siglusResultGame == "" {
		return
	}
	shell := syscall.NewLazyDLL("shell32.dll").NewProc("ShellExecuteW")
	verb := iaUTF16("open")
	folder := iaUTF16(ui.siglusResultGame)
	shell.Call(ui.hwnd, uintptr(unsafe.Pointer(verb)), uintptr(unsafe.Pointer(folder)), 0, 0, 1)
	runtime.KeepAlive(verb)
	runtime.KeepAlive(folder)
}
