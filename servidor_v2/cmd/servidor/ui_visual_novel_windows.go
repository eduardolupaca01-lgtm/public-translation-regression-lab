//go:build windows

package main

import (
	"path/filepath"
)

func iaCreateVisualNovelControls(ui *iaUI) {
	h := ui.hwnd
	ui.visualNovelInfo = iaControl(h, "STATIC", "1. Selecciona el EXE de una copia cerrada de Visual Novel Maker:", 0, 230, 187, 780, 34, 0)
	ui.visualNovelInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.visualNovelBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdVisualNovelBrowse)
	ui.visualNovelInspect = iaControl(h, "BUTTON", "2. VERIFICAR MOTOR", 0, 230, 302, 326, 59, iaCmdVisualNovelInspect)
	ui.visualNovelLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.visualNovelStatus = iaControl(h, "STATIC", "Selecciona el EXE para verificar el perfil Visual Novel Maker.", 0, 230, 664, 773, 39, 0)
	iaVisualNovelLog(ui, "[IA_VISUAL_NOVEL_STAGE1] Perfil de motor y estructura NW.js. Esta fase solo inspecciona; no instala ni modifica el juego.")
}

func iaVisualNovelLog(ui *iaUI, line string) {
	if ui.visualNovelLogText != "" {
		ui.visualNovelLogText += "\r\n"
	}
	ui.visualNovelLogText += line
	if len(ui.visualNovelLogText) > 24000 {
		ui.visualNovelLogText = ui.visualNovelLogText[len(ui.visualNovelLogText)-24000:]
	}
	if ui.visualNovelLogs != 0 {
		iaSet(ui.visualNovelLogs, ui.visualNovelLogText)
		iaSendMessage.Call(ui.visualNovelLogs, 0x00B1, ^uintptr(0), ^uintptr(0))
		iaSendMessage.Call(ui.visualNovelLogs, 0x00B7, 0, 0)
	}
}

func iaRefreshVisualNovel(ui *iaUI) {
	active := ui.visualNovelActive && !ui.busy
	for _, handle := range []uintptr{ui.visualNovelBrowse, ui.visualNovelInspect} {
		if handle == 0 {
			continue
		}
		enabled := uintptr(0)
		if active && (handle == ui.visualNovelBrowse || ui.visualNovelFile != "") {
			enabled = 1
		}
		iaEnableWindow.Call(handle, enabled)
		iaInvalidateRect.Call(handle, 0, 1)
	}
}

func iaVisualNovelSelect(ui *iaUI) {
	if ui.busy || !ui.visualNovelActive {
		return
	}
	selected, err := iaChooseFile(ui.hwnd, iaExeFilterUTF16(), "Selecciona el EXE de una copia cerrada de Visual Novel Maker")
	if err != nil {
		iaVisualNovelLog(ui, "[IA_VISUAL_NOVEL_SELECTOR_ERROR] No se pudo abrir el selector.")
		iaSet(ui.visualNovelStatus, "No se pudo abrir el selector de archivos.")
		return
	}
	if selected == "" {
		iaVisualNovelLog(ui, "[IA_VISUAL_NOVEL_SELECTOR_CANCELADO] Se conserva la selección anterior.")
		return
	}
	ui.visualNovelFile = ""
	iaSet(ui.visualNovelInput, "")
	iaRefreshVisualNovel(ui)
	detection, err := detectVisualNovelMaker(selected)
	if err != nil {
		code := iaSafeInstallCode(err.Error())
		iaVisualNovelLog(ui, "["+code+"] El perfil no coincide; no se modificó ningún archivo.")
		iaSet(ui.visualNovelStatus, "No se reconoce un juego Visual Novel Maker compatible.")
		return
	}
	ui.visualNovelFile = selected
	iaSet(ui.visualNovelInput, selected)
	iaVisualNovelLog(ui, "[IA_VISUAL_NOVEL_DETECTADO] "+detection.Renderer+"; index.html, motor, scripts, bibliotecas y runtime nativo verificados.")
	iaSet(ui.visualNovelStatus, "Visual Novel Maker detectado. El adaptador LIVE todavía está en desarrollo; el juego permanece intacto.")
	iaRefreshVisualNovel(ui)
}

func iaVisualNovelInspect(ui *iaUI) {
	if !ui.visualNovelActive || ui.busy || ui.visualNovelFile == "" {
		return
	}
	detection, err := detectVisualNovelMaker(ui.visualNovelFile)
	if err != nil {
		code := iaSafeInstallCode(err.Error())
		iaVisualNovelLog(ui, "["+code+"] La estructura ya no coincide con el perfil.")
		iaSet(ui.visualNovelStatus, "La verificación falló. No se modificó el juego.")
		return
	}
	iaVisualNovelLog(ui, "[IA_VISUAL_NOVEL_VERIFICADO] "+filepath.Base(detection.Root)+"; diálogo y elecciones identificados en los scripts. La integración de traducción aún no está habilitada.")
	iaSet(ui.visualNovelStatus, "Motor verificado. Próxima etapa: puente de diálogos y elecciones con OPUS LIVE.")
}
