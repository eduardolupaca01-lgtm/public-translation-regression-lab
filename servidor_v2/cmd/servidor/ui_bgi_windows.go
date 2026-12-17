//go:build windows

package main

import (
	"os"
	"path/filepath"
	"strings"
	"unsafe"
)

func iaCreateBGIControls(ui *iaUI) {
	h := ui.hwnd
	ui.bgiInfo = iaControl(h, "STATIC", "1. Selecciona el EXE principal de una copia cerrada BGI / Ethornell:", 0, 230, 187, 780, 34, 0)
	ui.bgiInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.bgiBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdBGIBrowse)
	ui.bgiInspect = iaControl(h, "BUTTON", "1. DETECTAR BGI", 0, 230, 302, 250, 59, iaCmdBGIInspect)
	ui.bgiInstall = iaControl(h, "BUTTON", "2. INSTALAR IA TRADUCTORA", 0, 490, 302, 310, 59, iaCmdBGIInstall)
	ui.bgiCheck = iaControl(h, "BUTTON", "Estado IA Traductora", 0, 810, 302, 202, 59, iaCmdBGIStatus)
	ui.bgiLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.bgiStatus = iaControl(h, "STATIC", "Motor 10 · BGI / Ethornell · OPUS japonés e inglés", 0, 230, 664, 773, 39, 0)
	ui.bgiRestore = iaControl(h, "BUTTON", "Restaurar BGI", 0, 501, 710, 274, 36, iaCmdBGIRestore)
	iaBGILog(ui, "[IA_BGI] Adaptador BGI / Ethornell. Selecciona shuffle.exe u otro EXE principal de una copia cerrada.")
	iaRefreshBGI(ui)
}

func iaBGILog(ui *iaUI, line string) {
	if ui.bgiLogText != "" {
		ui.bgiLogText += "\r\n"
	}
	ui.bgiLogText += line
	if ui.bgiLogs != 0 {
		iaSet(ui.bgiLogs, ui.bgiLogText)
		iaSendMessage.Call(ui.bgiLogs, 0x00B1, ^uintptr(0), ^uintptr(0))
		iaSendMessage.Call(ui.bgiLogs, 0x00B7, 0, 0)
	}
}

func iaRefreshBGI(ui *iaUI) {
	if ui == nil {
		return
	}
	enabled := ui.bgiActive && !ui.busy
	for _, item := range []struct {
		handle uintptr
		ready bool
	}{
		{ui.bgiBrowse, true},
		{ui.bgiInspect, ui.bgiFile != ""},
		{ui.bgiInstall, ui.bgiFile != ""},
		{ui.bgiCheck, ui.bgiFile != ""},
		{ui.bgiRestore, ui.bgiFile != ""},
	} {
		if item.handle == 0 {
			continue
		}
		value := uintptr(0)
		if enabled && item.ready {
			value = 1
		}
		iaEnableWindow.Call(item.handle, value)
		iaInvalidateRect.Call(item.handle, 0, 1)
	}
}

func iaBGISelect(ui *iaUI) {
	if ui == nil || !ui.bgiActive || ui.busy {
		return
	}
	path, err := iaChooseFile(ui.hwnd, iaExeFilterUTF16(), "Selecciona el EXE principal de una COPIA cerrada BGI / Ethornell")
	if err != nil {
		iaBGILog(ui, "[IA_BGI_SELECTOR_ERROR] "+err.Error())
		iaSet(ui.bgiStatus, "No se pudo abrir el selector de juegos BGI.")
		return
	}
	if path == "" {
		iaBGILog(ui, "[IA_BGI_SELECTOR_CANCELADO]")
		return
	}
	ui.bgiFile = ""
	iaSet(ui.bgiInput, "")
	detection, err := detectBGI(path)
	if err != nil {
		iaBGILog(ui, "["+err.Error()+"] No se ha modificado ningún archivo.")
		iaSet(ui.bgiStatus, "El EXE seleccionado no coincide con el perfil BGI admitido.")
		iaRefreshBGI(ui)
		return
	}
	ui.bgiFile = path
	iaSet(ui.bgiInput, path)
	iaBGILog(ui, "[IA_BGI_DETECTADO] "+detection.summary())
	iaSet(ui.bgiStatus, "BGI / Ethornell detectado. Listo para instalar IA Traductora.")
	iaRefreshBGI(ui)
}

func iaBGIRunAsync(ui *iaUI, operation func() string) {
	if ui == nil || !ui.bgiActive || ui.busy || ui.bgiFile == "" {
		return
	}
	ui.busy = true
	iaRefreshBGI(ui)
	iaSet(ui.bgiStatus, "Procesando BGI / Ethornell...")
	iaBGILog(ui, "[IA_BGI_OPERACION_INICIADA]")
	go func() {
		result := "IA_BGI_OPERACION_FALLO"
		defer func() {
			if recover() != nil {
				result = "IA_BGI_PANICO_RECUPERADO"
			}
			ui.mu.Lock()
			ui.bgiResult = result
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd, iaWMBGIDone, 0, 0)
		}()
		result = operation()
	}()
}

func iaBGIInspect(ui *iaUI) {
	if ui == nil || !ui.bgiActive || ui.busy || ui.bgiFile == "" {
		return
	}
	game := ui.bgiFile
	iaBGIRunAsync(ui, func() string {
		detection, err := detectBGI(game)
		if err != nil {
			return err.Error()
		}
		return "[IA_BGI_DETECTADO] " + detection.summary()
	})
}

func iaBGIInstall(ui *iaUI) {
	if ui == nil || !ui.bgiActive || ui.busy || ui.bgiFile == "" {
		return
	}
	question := "Cierra el juego antes de continuar. Se instalará IA Traductora en una carpeta propia, se añadirá BGI IA.exe y se conservarán el EXE original y los archivos ARC. OPUS japonés e inglés se ejecutará localmente. ¿Instalar?"
	title := "IA Traductora · BGI / Ethornell"
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16(question))),
		uintptr(unsafe.Pointer(iaUTF16(title))), 0x24|0x100)
	if yes != 6 {
		return
	}
	game := ui.bgiFile
	iaBGIRunAsync(ui, func() string {
		executable, err := os.Executable()
		if err != nil {
			return "IA_BGI_PAQUETE_NO_DISPONIBLE"
		}
		pkg, err := readPackage(executable)
		if err != nil {
			return "IA_BGI_PAQUETE_INVALIDO: " + err.Error()
		}
		defer pkg.Close()
		if err := bgiInstallPackage(game, pkg); err != nil {
			return err.Error()
		}
		return "[IA_BGI_INSTALADO] Instalación completa. Abre BGI IA.exe para iniciar el juego con OPUS y el indicador IA Traductora."
	})
}

func iaBGIStatus(ui *iaUI) {
	if ui == nil || !ui.bgiActive || ui.busy || ui.bgiFile == "" {
		return
	}
	root := filepath.Dir(ui.bgiFile)
	iaBGIRunAsync(ui, func() string {
		status, err := bgiInspectInstall(root)
		if err != nil {
			return err.Error()
		}
		return "[IA_BGI_ESTADO] " + status
	})
}

func iaBGIRestore(ui *iaUI) {
	if ui == nil || !ui.bgiActive || ui.busy || ui.bgiFile == "" {
		return
	}
	question := "Cierra el juego antes de restaurar. Se retirarán únicamente BGI IA.exe y los archivos propios del motor BGI. Se conservarán el EXE original, los archivos ARC y la memoria de traducción. ¿Continuar?"
	title := "Restaurar BGI / Ethornell"
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16(question))),
		uintptr(unsafe.Pointer(iaUTF16(title))), 0x24|0x100)
	if yes != 6 {
		return
	}
	root := filepath.Dir(ui.bgiFile)
	iaBGIRunAsync(ui, func() string {
		if err := bgiRestore(root); err != nil {
			return err.Error()
		}
		return "[IA_BGI_RESTAURADO] Restauración completa. El juego original y la memoria de traducción se conservaron."
	})
}

func iaBGIFinish(ui *iaUI) {
	if ui == nil {
		return
	}
	ui.busy = false
	ui.mu.Lock()
	result := ui.bgiResult
	ui.bgiResult = ""
	ui.mu.Unlock()
	iaBGILog(ui, result)
	switch {
	case strings.HasPrefix(result, "[IA_BGI_INSTALADO]"):
		iaSet(ui.bgiStatus, "Instalación completada. Abre BGI IA.exe para jugar con traducción.")
	case strings.HasPrefix(result, "[IA_BGI_RESTAURADO]"):
		iaSet(ui.bgiStatus, "Restauración completada. El EXE original permanece intacto.")
	case strings.HasPrefix(result, "[IA_BGI_ESTADO]"):
		iaSet(ui.bgiStatus, strings.TrimPrefix(result, "[IA_BGI_ESTADO] "))
	case strings.HasPrefix(result, "[IA_BGI_DETECTADO]"):
		iaSet(ui.bgiStatus, "BGI / Ethornell detectado y verificado.")
	default:
		iaSet(ui.bgiStatus, "Operación detenida. Revisa el diagnóstico BGI.")
	}
	iaRefreshBGI(ui)
}
