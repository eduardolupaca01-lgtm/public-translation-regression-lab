//go:build windows

package main

import (
	flashra "servidor-v2/flash_ra"
	"syscall"
	"unsafe"
)

const (
	iaCmdFlashBrowse  = 130
	iaCmdFlashInstall = 131
	iaCmdFlashStatus  = 132
	iaCmdFlashRestore = 133
	iaWMFlashDone     = 0x8009
)

func iaIsFlashButton(id int) bool { return id >= iaCmdFlashBrowse && id <= iaCmdFlashRestore }
func iaCreateFlashControls(ui *iaUI) {
	h := ui.hwnd
	ui.flashInfo = iaControl(h, "STATIC", "1. Selecciona el SWF o EXE proyector de una copia cerrada:", 0, 230, 187, 780, 34, 0)
	ui.flashInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.flashBrowse = iaControl(h, "BUTTON", "SWF / EXE", 0, 843, 226, 169, 46, iaCmdFlashBrowse)
	ui.flashInstall = iaControl(h, "BUTTON", "2. INSTALAR TRADUCTOR", 0, 230, 302, 326, 59, iaCmdFlashInstall)
	ui.flashCheck = iaControl(h, "BUTTON", "Estado IA Traductora", 0, 566, 302, 446, 59, iaCmdFlashStatus)
	ui.flashLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.flashStatus = iaControl(h, "STATIC", "Flash RA03 experimental. Selecciona una copia cerrada.", 0, 230, 664, 773, 39, 0)
	ui.flashRestore = iaControl(h, "BUTTON", "Restaurar Flash", 0, 501, 710, 274, 36, iaCmdFlashRestore)
	iaFlashLog(ui, "[FLASH_RA03] Rutas experimentales AVM1 y AVM2 / TextField. Original intacto; abre Jugar Flash con IA.exe. Glifos AVM1 simples: copia privada y memoria. AIR, mapas de bits y Stage3D no certificados. Un reproductor EXE con un unico SWF vecino selecciona ese SWF.")
}
func iaFlashLog(ui *iaUI, s string) {
	if ui.flashLogText != "" {
		ui.flashLogText += "\r\n"
	}
	ui.flashLogText += s
	if len(ui.flashLogText) > 60000 {
		ui.flashLogText = ui.flashLogText[len(ui.flashLogText)-60000:]
	}
	iaSet(ui.flashLogs, ui.flashLogText)
}
func iaRefreshFlash(ui *iaUI) {
	for _, h := range []uintptr{ui.flashBrowse, ui.flashInstall, ui.flashCheck, ui.flashRestore} {
		v := uintptr(0)
		if ui.flashActive && !ui.busy && (h == ui.flashBrowse || ui.flashFile != "") {
			v = 1
		}
		iaEnableWindow.Call(h, v)
		iaInvalidateRect.Call(h, 0, 1)
	}
}
func iaFlashSelect(ui *iaUI) {
	if !ui.flashActive || ui.busy {
		return
	}
	f := append(syscall.StringToUTF16("Flash (*.swf;*.exe)"), syscall.StringToUTF16("*.swf;*.exe")...)
	f = append(f, 0)
	p, e := iaChooseFile(ui.hwnd, f, "Selecciona una copia cerrada de Flash")
	if e != nil {
		iaFlashLog(ui, "[FLASH_SELECTOR_ERROR]")
		return
	}
	if p == "" {
		return
	}
	ui.flashFile = p
	ui.flashLogText = ""
	iaSet(ui.flashInput, p)
	iaFlashAction(ui, "status")
}
func iaFlashAction(ui *iaUI, action string) {
	if !ui.flashActive || ui.busy || ui.flashFile == "" {
		return
	}
	if action == "install" || action == "restore" {
		message := "Flash RA03 EXPERIMENTAL (AS1/2 y AS3). Conserva el original y crea Jugar Flash con IA.exe. Usa una COPIA cerrada. Las partidas del reproductor experimental estan separadas. ¿Instalar?"
		if action == "restore" {
			message = "Cierra el juego. Se retiraran solo nuestros archivos; memoria y partidas se conservan. ¿Restaurar?"
		}
		yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(ui.hwnd, uintptr(unsafe.Pointer(iaUTF16(message))), uintptr(unsafe.Pointer(iaUTF16("Servidor · FLASH"))), 0x124)
		if yes != 6 {
			return
		}
	}
	ui.busy = true
	iaRefreshFlash(ui)
	iaSet(ui.flashStatus, "Verificando Flash...")
	selected := ui.flashFile
	go func() {
		result := "[FLASH_INTERNAL_ERROR]"
		defer func() {
			if recover() != nil {
				result = "[FLASH_INTERNAL_ERROR]"
			}
			ui.mu.Lock()
			ui.flashResult = result
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd, iaWMFlashDone, 0, 0)
		}()
		s, e := flashCommand(action, selected, "")
		if e != nil {
			result = "[" + flashra.SafeCode(e) + "]"
		} else {
			result = s
		}
	}()
}
func iaFlashFinish(ui *iaUI) {
	ui.mu.Lock()
	s := ui.flashResult
	ui.flashResult = ""
	ui.mu.Unlock()
	ui.busy = false
	iaFlashLog(ui, s)
	iaSet(ui.flashStatus, "Consulta el resultado. Para jugar: Jugar Flash con IA.exe.")
	iaRefreshFlash(ui)
}
