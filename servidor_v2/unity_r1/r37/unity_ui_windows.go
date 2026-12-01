//go:build windows

package main

import (
	"bytes"
	"context"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
	"time"
)

const (
	iaCmdUnityBrowse  = 119
	iaCmdUnityInspect = 120
	iaCmdUnityInstall = 121
	iaWMUnityDone     = 0x8007
)

const unityHold = "IA_UNITY_R9_NATIVE_CERTIFICATION_PENDING"

//go:embed unity_r10_runtime.exe
var unityRuntimeBytes []byte

type unityReport struct {
	Schema          string
	Slot            int
	Arch            string
	Backend         string
	Version         string
	Steam           bool
	Route           string
	Reasons         []string
	OwnerReceipt    bool
	Runtime         string
	CachePresent    bool
	NativeCertified bool
	InstallEnabled  bool
	ReleaseHold     string
}

var unityVersionRE = regexp.MustCompile("^(unknown|[0-9]{1,4}\\.[0-9]{1,2}\\.[0-9]{1,4}[abfp][0-9]+(c[0-9]+)?)$")

func unityOneOf(s string, values ...string) bool {
	for _, v := range values {
		if s == v {
			return true
		}
	}
	return false
}

func unityDecode(raw []byte) (unityReport, error) {
	var out unityReport
	var wire struct {
		Schema          string   `json:"schema"`
		Slot            int      `json:"slot"`
		Arch            string   `json:"arch"`
		Backend         string   `json:"backend"`
		Version         string   `json:"version"`
		Steam           *bool    `json:"steam"`
		Route           string   `json:"route"`
		Reasons         []string `json:"reasons"`
		OwnerReceipt    *bool    `json:"owner_receipt"`
		Runtime         string   `json:"runtime"`
		CachePresent    *bool    `json:"cache_present"`
		NativeCertified *bool    `json:"native_certified"`
		InstallEnabled  *bool    `json:"install_enabled"`
		ReleaseHold     string   `json:"release_hold"`
	}
	if len(raw) == 0 || len(raw) > 16384 {
		return out, errors.New("IA_UNITY_RESPUESTA_TAMANO")
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.DisallowUnknownFields()
	if d.Decode(&wire) != nil || d.Decode(new(any)) != io.EOF {
		return out, errors.New("IA_UNITY_RESPUESTA_INVALIDA")
	}
	if wire.Schema != "ia-unity-r10-diagnostic-v1" || wire.Slot != 5 || wire.ReleaseHold != unityHold ||
		wire.NativeCertified == nil || *wire.NativeCertified || wire.InstallEnabled == nil || *wire.InstallEnabled ||
		wire.Steam == nil || wire.OwnerReceipt == nil || wire.CachePresent == nil ||
		!unityOneOf(wire.Arch, "x86", "x64", "arm64") ||
		!unityOneOf(wire.Backend, "mono", "il2cpp", "mono-candidate", "ambiguous", "unknown", "not-confirmed") ||
		!unityVersionRE.MatchString(wire.Version) || len(wire.Version) > 50 ||
		!unityOneOf(wire.Route, "hold", "owner-adapter-required", "store-native-owner-adapter-required") ||
		!unityOneOf(wire.Runtime, "absent", "present-unverified", "verified", "verification-failed") || len(wire.Reasons) > 8 {
		return out, errors.New("IA_UNITY_RESPUESTA_PERFIL")
	}
	for _, v := range wire.Reasons {
		if !unityOneOf(v, "no-player-data", "unrecognized-or-mixed-il2cpp-metadata", "mono-runtime-unverified",
			"no-unity-resource-marker", "version-conflict", "version-unverified", "protected-launch-indicator",
			"architecture-not-targeted") {
			return out, errors.New("IA_UNITY_RESPUESTA_MOTIVO")
		}
	}
	out = unityReport{
		Schema: wire.Schema, Slot: wire.Slot, Arch: wire.Arch, Backend: wire.Backend,
		Version: wire.Version, Steam: *wire.Steam, Route: wire.Route, Reasons: wire.Reasons,
		OwnerReceipt: *wire.OwnerReceipt, Runtime: wire.Runtime, CachePresent: *wire.CachePresent,
		NativeCertified: *wire.NativeCertified, InstallEnabled: *wire.InstallEnabled, ReleaseHold: wire.ReleaseHold,
	}
	return out, nil
}

func unityInspect(exe string) (unityReport, error) {
	var result unityReport
	if !ordinary(exe) || !strings.EqualFold(filepath.Ext(exe), ".exe") {
		return result, errors.New("IA_UNITY_EXE_INVALIDO")
	}
	exe, err := filepath.Abs(exe)
	if err != nil {
		return result, errors.New("IA_UNITY_EXE_INVALIDO")
	}
	dir, err := os.MkdirTemp("", "servidor-unity-r10-")
	if err != nil {
		return result, errors.New("IA_UNITY_TEMP")
	}
	defer os.RemoveAll(dir)
	worker := filepath.Join(dir, "UnityRuntime.exe")
	if len(unityRuntimeBytes) < 1024 || os.WriteFile(worker, unityRuntimeBytes, 0600) != nil {
		return result, errors.New("IA_UNITY_RUNTIME_NO_EMBEBIDO")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 90*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, worker, "--r10-inspect", "--exe", exe)
	cmd.Dir = dir
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
	var stdout cappedUnityOutput
	cmd.Stdout = &stdout
	if err = cmd.Run(); err != nil {
		return result, errors.New("IA_UNITY_DIAGNOSTICO_NO_VERIFICADO")
	}
	return unityDecode(stdout.buf.Bytes())
}

type cappedUnityOutput struct {
	buf bytes.Buffer
}

func (c *cappedUnityOutput) Write(p []byte) (int, error) {
	if c.buf.Len()+len(p) > 16384 {
		return 0, errors.New("IA_UNITY_RESPUESTA_TAMANO")
	}
	return c.buf.Write(p)
}

var iaSelectUnityFile = iaChooseEXE
var iaUnityInspectAction = unityInspect

func unityFamilyInspect(game string) (r36FamilyReport, error) {
	var report r36FamilyReport
	raw, err := r36Worker([]string{"--r36-owner", "diagnose", "--exe", game}, 90*time.Second)
	if err != nil {
		return report, err
	}
	return r36FamilyDecode(raw)
}

var iaUnityFamilyAction = unityFamilyInspect

func unityR37Report(engine unityReport, engineErr error, family r36FamilyReport, familyErr error,
	pilot pilotReport, pilotErr error) string {
	var b strings.Builder
	b.WriteString("[IA_UNITY_R37] INFORME UNIFICADO DE IA TRADUCTORA\r\n")
	b.WriteString("El análisis es de solo lectura. No se modificó el juego.\r\n\r\n")
	b.WriteString("1. IDENTIFICACIÓN DEL MOTOR\r\n")
	if engineErr != nil {
		fmt.Fprintf(&b, "Diagnóstico R10: no verificado (%s)\r\n", engineErr.Error())
	} else {
		fmt.Fprintf(&b, "Motor: Unity %s\r\nRuntime: %s\r\nArquitectura: %s\r\n", engine.Version, engine.Backend, engine.Arch)
		fmt.Fprintf(&b, "Ruta de ejecución: %s\r\nDistribución Steam: %t\r\n", engine.Route, engine.Steam)
		if len(engine.Reasons) == 0 {
			b.WriteString("Indicadores de bloqueo del ejecutable: ninguno detectado\r\n")
		} else {
			fmt.Fprintf(&b, "Indicadores del ejecutable: %s\r\n", strings.Join(engine.Reasons, ", "))
		}
	}

	b.WriteString("\r\n2. RECONOCIMIENTO DE LA FAMILIA Y LOS RECURSOS\r\n")
	if familyErr != nil {
		fmt.Fprintf(&b, "Diagnóstico R35: no verificado (%s)\r\n", familyErr.Error())
	} else {
		fmt.Fprintf(&b, "Generación: %s; familia de versión: %s\r\n", family.Group, family.Family)
		fmt.Fprintf(&b, "Superficies candidatas (no equivalen a lectura comprobada): %s\r\n", strings.Join(family.Surfaces, ", "))
		fmt.Fprintf(&b, "Catálogo: %s; ubicaciones StringTable: %d\r\n", family.Catalog, family.Locations)
		fmt.Fprintf(&b, "Ruta: %s; motivo: %s\r\n", family.Route, family.Reason)
		fmt.Fprintf(&b, "Recibo del propietario: %t; autorización verificada: %t\r\n", family.OwnerReceipt, family.OwnerVerified)
	}

	b.WriteString("\r\n3. TRABAJADOR Y MEMORIA\r\n")
	if len(unityRuntimeBytes) >= 1024 && string(unityRuntimeBytes[:2]) == "MZ" {
		b.WriteString("Binario del trabajador embebido: presente (firma MZ); ejecución no comprobada\r\n")
	} else {
		b.WriteString("Binario del trabajador embebido: no verificado\r\n")
	}
	b.WriteString("Modelos OPUS y respuesta del protocolo local: no comprobados en este diagnóstico\r\n")
	if engineErr == nil {
		switch engine.Runtime {
		case "absent":
			b.WriteString("Paquete lateral del trabajador R8: ausente (normal antes de instalar)\r\n")
		case "present-unverified":
			b.WriteString("Paquete lateral del trabajador R8: presente, todavía no verificado\r\n")
		case "verified":
			b.WriteString("Paquete lateral del trabajador R8: verificado por recibo y manifiesto\r\n")
		case "verification-failed":
			b.WriteString("Paquete lateral del trabajador R8: verificación fallida\r\n")
		}
		if engine.CachePresent {
			b.WriteString("SQLite histórica R2: detectada; no representa por sí sola la memoria R36\r\n")
		} else {
			b.WriteString("SQLite histórica R2: no detectada; no significa que falte el trabajador integrado\r\n")
		}
	}
	if pilotErr != nil {
		fmt.Fprintf(&b, "Estado del perfil R36: no verificado (%s)\r\n", pilotErr.Error())
	} else {
		fmt.Fprintf(&b, "Perfil R36: %s; estado: %s; unidades aprobadas del perfil: %d\r\n",
			pilot.Profile, pilot.State, pilot.Rows)
	}

	b.WriteString("\r\n4. TRADUCCIÓN Y PRESENTACIÓN\r\n")
	b.WriteString("Inferencia OPUS nueva para este videojuego: no ejecutada durante el diagnóstico\r\n")
	b.WriteString("Lectura completa de diálogos y menús: no demostrada por el reconocimiento del EXE\r\n")
	b.WriteString("Presentación nativa dentro del juego: no certificada para este perfil\r\n")
	b.WriteString("Compatibilidad universal: no certificada\r\n")

	b.WriteString("\r\n5. RESULTADO DE INSTALACIÓN\r\n")
	if pilotErr != nil {
		b.WriteString("Instalación: bloqueada hasta completar el diagnóstico del perfil\r\n")
	} else if pilotAllowed(pilot.State, "install") && pilot.Profile != "none" {
		b.WriteString("Instalación: disponible únicamente para el perfil acotado reconocido\r\n")
	} else if pilot.State == "installed" {
		b.WriteString("Instalación: ya existe un perfil instalado; restauración disponible si el recibo coincide\r\n")
	} else if pilot.State == "conflict" {
		b.WriteString("Instalación: bloqueada por conflicto; no se sobrescribirán archivos ajenos\r\n")
	} else {
		b.WriteString("Instalación: solo diagnóstico; no existe un perfil de instalación aprobado para este juego\r\n")
	}

	b.WriteString("\r\n6. QUÉ FALTA O POR QUÉ NO SE PUEDE INSTALAR\r\n")
	if familyErr == nil {
		switch family.Reason {
		case "no-verified-installation-interface":
			b.WriteString("- Falta un adaptador de instalación verificado para esta combinación de versión, runtime y recursos.\r\n")
		case "typed-preflight-and-native-approval-required":
			b.WriteString("- Hay un catálogo candidato; falta validar su lectura tipada y la presentación nativa autorizada.\r\n")
		case "independent-owner-approval-required":
			if family.OwnerReceipt {
				b.WriteString("- Existe un recibo, pero falta verificar su autorización y sus hashes independientes.\r\n")
			} else {
				b.WriteString("- Falta un recibo de autorización independiente del propietario para este perfil.\r\n")
			}
		case "protected-store-or-unknown-profile":
			b.WriteString("- El perfil está protegido, es ambiguo o no tiene una ruta de instalación admitida.\r\n")
		}
		switch family.Catalog {
		case "binary-or-unrecognized":
			b.WriteString("- El catálogo de recursos no se reconoce como un catálogo JSON de StringTables.\r\n")
		case "not-found":
			b.WriteString("- No se encontró el catálogo Addressables esperado; deben inspeccionarse otras fuentes de texto admitidas.\r\n")
		case "catalog-unverified":
			b.WriteString("- El catálogo existe, pero su estructura no se pudo verificar de forma segura.\r\n")
		}
	}
	if pilotErr == nil && pilot.State == "unsupported" {
		b.WriteString("- No existe un perfil R36 aprobado para esta combinación exacta de Unity, Mono/IL2CPP y arquitectura.\r\n")
	}
	if pilotErr == nil && pilot.State == "conflict" {
		b.WriteString("- Hay archivos o un estado de instalación que no coinciden con el recibo esperado; se requiere revisión antes de restaurar.\r\n")
	}
	if engineErr == nil && engine.Steam {
		b.WriteString("- La distribución Steam requiere su ruta nativa autorizada; no se modificará el lanzador.\r\n")
	}
	if !familyErrIsNativeCertified(family, familyErr) {
		b.WriteString("- Falta una prueba en el juego real que confirme diálogos, opciones, menús, textos dinámicos y restauración.\r\n")
	}
	b.WriteString("No se habilitará la instalación universal por el mero hecho de reconocer la versión.\r\n")
	return b.String()
}

func familyErrIsNativeCertified(family r36FamilyReport, err error) bool {
	return err == nil && family.Native != nil && *family.Native
}

func unityR37Status(state string) string {
	switch state {
	case "available", "restored":
		return "Perfil Unity reconocido para instalación acotada; no equivale a compatibilidad universal."
	case "installed":
		return "Perfil instalado. La presentación dentro del juego debe comprobarse."
	case "pending":
		return "Existe una operación pendiente. Revisa el informe antes de continuar."
	case "legacy":
		return "Se detectó una instalación anterior; utiliza únicamente su restauración verificada."
	case "conflict":
		return "Conflicto detectado. La instalación y restauración quedan bloqueadas."
	default:
		return "Solo diagnóstico: todavía no existe un perfil de instalación verificado."
	}
}

func iaCreateUnityControls(ui *iaUI) {
	h := ui.hwnd
	ui.unityInfo = iaControl(h, "STATIC", "1. Selecciona el EXE original de una copia cerrada de Unity:", 0, 230, 187, 780, 34, 0)
	ui.unityInput = iaControl(h, "EDIT", "", iaWSBorder|iaESReadOnly, 230, 227, 597, 44, 0)
	ui.unityBrowse = iaControl(h, "BUTTON", "EXE", 0, 843, 226, 169, 46, iaCmdUnityBrowse)
	ui.unityPilot = iaControl(h, "BUTTON", "INSTALAR IA TRADUCTORA", 0, 230, 302, 782, 59, iaCmdUnityPilot)
	ui.unityCheck = iaControl(h, "STATIC", "Estado de IA Traductora", 0, 230, 379, 760, 31, 0)
	ui.unityLogs = iaControl(h, "EDIT", "", iaWSBorder|iaWSVScroll|iaESMultiline|iaESReadOnly|iaESAutoVScroll, 230, 414, 782, 236, 0)
	ui.unityStatus = iaControl(h, "STATIC", "Selecciona un videojuego Unity para analizarlo.", 0, 230, 664, 773, 39, 0)
	ui.unityRestore = iaControl(h, "BUTTON", "Restaurar Unity", iaWSDisabled, 501, 710, 274, 36, iaCmdUnityPilotRestore)
	iaUnityLog(ui, "[IA_UNITY_R37] Informe detallado preparado. El diagnóstico se ejecuta al seleccionar el EXE.")
}

func iaUnityLog(ui *iaUI, s string) {
	if ui.unityLogText != "" {
		ui.unityLogText += "\r\n"
	}
	ui.unityLogText += s
	if len(ui.unityLogText) > 24000 {
		ui.unityLogText = s
	}
	if ui.unityLogs != 0 {
		iaSet(ui.unityLogs, ui.unityLogText)
		iaSendMessage.Call(ui.unityLogs, 0x00B1, ^uintptr(0), ^uintptr(0))
		iaSendMessage.Call(ui.unityLogs, 0x00B7, 0, 0)
	}
}

func iaRefreshUnity(ui *iaUI) {
	controls := []uintptr{
		ui.unityInfo, ui.unityInput, ui.unityBrowse, ui.unityPilot,
		ui.unityCheck, ui.unityLogs, ui.unityStatus, ui.unityRestore,
	}
	for _, h := range controls {
		if h == 0 {
			continue
		}
		show := uintptr(0)
		if ui.unityActive {
			show = 5
		}
		iaShowWindow.Call(h, show)
	}
	actions := []struct {
		h       uintptr
		enabled bool
	}{
		{ui.unityBrowse, ui.unityActive && !ui.busy},
		{ui.unityPilot, ui.unityActive && !ui.busy && pilotAllowed(ui.unityPilotState, "install")},
		{ui.unityRestore, ui.unityActive && !ui.busy && pilotAllowed(ui.unityPilotState, "restore")},
	}
	for _, action := range actions {
		if action.h == 0 {
			continue
		}
		enabled := uintptr(0)
		if action.enabled {
			enabled = 1
		}
		iaEnableWindow.Call(action.h, enabled)
		iaInvalidateRect.Call(action.h, 0, 1)
	}
}

func iaUnitySelect(ui *iaUI) {
	if !ui.unityActive || ui.busy {
		return
	}
	path, err := iaSelectUnityFile(ui.hwnd)
	if err != nil {
		iaUnityLog(ui, "[IA_UNITY_SELECTOR_ERROR]")
		return
	}
	if path == "" {
		return
	}
	ui.unityFile = ""
	ui.unityPilotState = ""
	ui.unityLogText = ""
	iaSet(ui.unityInput, "")
	iaSet(ui.unityLogs, "")
	if !ordinary(path) || !strings.EqualFold(filepath.Ext(path), ".exe") {
		iaUnityLog(ui, "[IA_UNITY_EXE_INVALIDO]")
		iaSet(ui.unityStatus, "El archivo seleccionado no es un EXE válido.")
		iaRefreshUnity(ui)
		return
	}
	ui.unityFile = path
	iaSet(ui.unityInput, path)
	iaSet(ui.unityStatus, "Analizando versión, runtime, recursos y perfil de instalación...")
	iaRefreshUnity(ui)
	iaUnityStart(ui)
}

func iaUnityStart(ui *iaUI) {
	if !ui.unityActive || ui.busy || ui.unityFile == "" {
		return
	}
	ui.busy = true
	iaRefreshUnity(ui)
	iaSet(ui.unityStatus, "Analizando Unity en modo de solo lectura. No se modifica el juego.")
	selected := ui.unityFile
	operationNote := ""
	if ui.unityLogText != "" {
		lines := strings.Split(strings.TrimSpace(ui.unityLogText), "\r\n")
		last := strings.TrimSpace(lines[len(lines)-1])
		if strings.HasPrefix(last, "[IA_UNITY") || strings.HasPrefix(last, "UNITY_") || strings.Contains(last, "Cierra el juego") {
			operationNote = last
		}
	}
	go func() {
		report := "[IA_UNITY_R37] No se pudo completar el informe."
		state := ""
		defer func() {
			if recover() != nil {
				report = "[IA_UNITY_R37_DIAGNOSTICO_NO_VERIFICADO]"
				state = ""
			}
			ui.mu.Lock()
			ui.unityResult = report
			ui.unityPendingPilot = state
			ui.mu.Unlock()
			iaPostMessage.Call(ui.hwnd, iaWMUnityDone, 0, 0)
		}()

		engine, engineErr := iaUnityInspectAction(selected)
		family, familyErr := iaUnityFamilyAction(selected)
		pilot, pilotErr := iaUnityPilotAction("status", selected, "")
		if pilotErr == nil {
			state = pilot.State
		}
		report = unityR37Report(engine, engineErr, family, familyErr, pilot, pilotErr)
		if operationNote != "" {
			report += "\r\nÚLTIMA OPERACIÓN\r\n" + operationNote + "\r\n"
		}
	}()
}

func iaUnityFinish(ui *iaUI) {
	ui.mu.Lock()
	result := ui.unityResult
	state := ui.unityPendingPilot
	ui.unityResult = ""
	ui.unityPendingPilot = ""
	ui.mu.Unlock()
	if !ui.unityActive || !ui.busy || result == "" {
		return
	}
	ui.busy = false
	ui.unityPilotState = state
	ui.unityLogText = result
	iaSet(ui.unityLogs, result)
	iaSet(ui.unityStatus, unityR37Status(state))
	iaRefreshUnity(ui)
}
