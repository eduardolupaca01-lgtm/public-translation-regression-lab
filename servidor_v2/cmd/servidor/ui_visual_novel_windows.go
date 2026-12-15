//go:build windows

package main

import (
	"encoding/json"
	"fmt"
	"path/filepath"
	"os"
	"os/exec"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

func iaCreateVisualNovelControls(ui *iaUI) {
	h := ui.hwnd
	ui.visualNovelInfo = iaControl(h, "STATIC", "1. Selecciona el EXE de una copia cerrada de Visual Novel Maker:", 0, 230, 187, 780, 34, 0)
	ui.visualNovelInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.visualNovelBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdVisualNovelBrowse)
	ui.visualNovelInstall = iaControl(h, "BUTTON", "2. INSTALAR TRADUCTOR", 0, 230, 302, 326, 59, iaCmdVisualNovelInstall)
	ui.visualNovelCheck = iaControl(h, "BUTTON", "Estado IA Traductora", 0, 566, 302, 446, 59, iaCmdVisualNovelStatus)
	ui.visualNovelLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.visualNovelStatus = iaControl(h, "STATIC", "Selecciona un juego Visual Novel Maker.", 0, 230, 664, 773, 39, 0)
	iaVisualNovelLog(ui, "[IA_VISUAL_NOVEL] Adaptador Visual Novel integrado en el Servidor. Selecciona el EXE para instalar o consultar el estado de la IA Traductora.")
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
	for _, handle := range []uintptr{ui.visualNovelBrowse, ui.visualNovelInstall, ui.visualNovelCheck} {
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
	if ui.siglusRestore != 0 {
		enabled := uintptr(0)
		if active && ui.visualNovelFile != "" { enabled = 1 }
		iaEnableWindow.Call(ui.siglusRestore, enabled)
		iaInvalidateRect.Call(ui.siglusRestore, 0, 1)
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


func iaVisualNovelStatus(ui *iaUI) {
	if ui.visualNovelFile == "" { return }
	report, err := visualNovelInspectInstall(filepath.Dir(ui.visualNovelFile))
	if err != nil {
		code := iaSafeInstallCode(err.Error())
		iaVisualNovelLog(ui, "["+code+"] No se pudo consultar el estado.")
		iaSet(ui.visualNovelStatus, "No se pudo verificar el estado de instalación.")
		return
	}
	iaVisualNovelLog(ui, "["+report.Code+"]")
	switch report.Code {
	case "IA_VISUAL_NOVEL_NO_INSTALADA":
		iaSet(ui.visualNovelStatus, "La IA Traductora todavía no está instalada.")
	case "IA_VISUAL_NOVEL_WORKER_NO_INSTALADO":
		iaSet(ui.visualNovelStatus, "Adaptador detectado; falta el trabajador OPUS.")
	case "IA_VISUAL_NOVEL_MODELOS_INCOMPLETOS":
		iaSet(ui.visualNovelStatus, "Trabajador detectado; faltan modelos OPUS.")
	case "IA_VISUAL_NOVEL_WORKER_SIN_SESION":
		iaSet(ui.visualNovelStatus, "Trabajador instalado; todavía no publicó su sesión.")
	case "IA_VISUAL_NOVEL_SESION_PUBLICADA":
		iaSet(ui.visualNovelStatus, "Sesión OPUS publicada. El motor puede conectarse.")
	default:
		iaSet(ui.visualNovelStatus, "Estado: "+report.Code)
	}
}

func iaVisualNovelRestore(ui *iaUI) {
	if !ui.visualNovelActive || ui.busy || ui.visualNovelFile == "" { return }
	yes, _, _ := iaUser32.NewProc("MessageBoxW").Call(
		ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16("Se restaurará únicamente el index.html respaldado por Visual Novel. Si el archivo fue modificado después de la instalación, la restauración se rechazará. Cierra el juego. ¿Continuar?"))),
		uintptr(unsafe.Pointer(iaUTF16("IA Traductora · Restaurar Visual Novel"))),
		0x24|0x100,
	)
	if yes != 6 { return }
	ui.busy = true
	iaRefreshVisualNovel(ui)
	root := filepath.Dir(ui.visualNovelFile)
	go func() {
		result := "IA_VISUAL_NOVEL_RESTORE_FAILED"
		if err := visualNovelRestoreSidecar(root); err != nil {
			result = iaSafeInstallCode(err.Error())
		} else {
			result = "IA_VISUAL_NOVEL_RESTORED"
		}
		ui.mu.Lock()
		ui.visualNovelLogText += "\r\n[" + result + "]"
		ui.mu.Unlock()
		iaPostMessage.Call(ui.hwnd, iaWMVisualNovelDone, 0, 0)
	}()
}


func iaVisualNovelInstall(ui *iaUI) {
	if !ui.visualNovelActive || ui.busy || ui.visualNovelFile=="" { return }
	yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(
		ui.hwnd,
		uintptr(unsafe.Pointer(iaUTF16("Instalará el adaptador Visual Novel y los modelos OPUS en la copia seleccionada. Cierra completamente el juego antes de continuar. Se guardará una copia de index.html para poder restaurarlo. ¿Continuar?"))),
		uintptr(unsafe.Pointer(iaUTF16("IA Traductora · Visual Novel"))),
		0x24|0x100,
	)
	if yes!=6{return}
	ui.busy=true
	iaRefreshVisualNovel(ui)
	iaVisualNovelLog(ui,"[IA_VISUAL_NOVEL_INSTALL_STARTED] Verificando paquete y modelos OPUS...")
	gameExe:=ui.visualNovelFile
	go func(){
		result:="IA_VISUAL_NOVEL_INSTALL_FAILED"
		defer func(){
			ui.mu.Lock()
			ui.visualNovelLogText += "\r\n["+result+"]"
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd,iaWMVisualNovelDone,0,0)
		}()
		serverExe,err:=os.Executable()
		if err!=nil{result="IA_VISUAL_NOVEL_SERVER_EXE_UNAVAILABLE";return}
		pkg,err:=readPackage(serverExe)
		if err!=nil{result=iaSafeInstallCode(err.Error());return}
		defer pkg.Close()
		detection,err:=detectVisualNovelMaker(gameExe)
		if err!=nil{result=iaSafeInstallCode(err.Error());return}
		if err=visualNovelInstallPackage(detection.Root,pkg);err!=nil{result=iaSafeInstallCode(err.Error());return}
		engine:=filepath.Join(detection.Root,"IA Traductora",".local","VisualNovel","engine")
		worker:=filepath.Join(engine,"IATraductora.exe")
		diag:=filepath.Join(engine,"worker.status")
		logPath:=filepath.Join(engine,"worker.log")
		_ = os.Remove(diag)
		logFile,openErr:=os.OpenFile(logPath,os.O_CREATE|os.O_APPEND|os.O_WRONLY,0600)
		if openErr!=nil{result="IA_VISUAL_NOVEL_WORKER_LOG_OPEN_FAILED";return}
		defer logFile.Close()
		cmd:=exec.Command(worker,"--visual-novel-root",detection.Root,"--parent-pid",fmt.Sprint(os.Getpid()),"--diagnostic-file",diag)
		cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true}
		cmd.Stdout=logFile
		cmd.Stderr=logFile
		if startErr:=cmd.Start();startErr!=nil{result="IA_VISUAL_NOVEL_WORKER_START_FAILED";return}
		done:=make(chan error,1)
		go func(){ done<-cmd.Wait() }()
		deadline:=time.Now().Add(180*time.Second)
		for time.Now().Before(deadline){
			select {
			case <-done:
				result="IA_VISUAL_NOVEL_WORKER_EXITED_EARLY"
				return
			default:
			}
			if raw,readErr:=os.ReadFile(diag);readErr==nil{
				var startup map[string]string
				if json.Unmarshal(raw,&startup)==nil && startup["schema"]=="ia-traductora-startup-v1"{
					switch startup["code"]{
					case "IA_VISUAL_NOVEL_SESSION_READY":
						report,inspectErr:=visualNovelInspectInstall(detection.Root)
						if inspectErr==nil && report.SessionReady{
							result="IA_VISUAL_NOVEL_SESSION_READY"
							return
						}
						result="IA_VISUAL_NOVEL_SESION_INVALIDA"
						_ = cmd.Process.Kill()
						return
					case "IA_VISUAL_NOVEL_WORKER_VALIDADO":
					default:
						if strings.HasPrefix(startup["code"],"IA_"){
							result=iaSafeInstallCode(startup["code"])
							_ = cmd.Process.Kill()
							return
						}
					}
				}
			}
			time.Sleep(250*time.Millisecond)
		}
		_ = cmd.Process.Kill()
		result="IA_VISUAL_NOVEL_WORKER_START_TIMEOUT"
	}()
}
