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


type unityR47Counts struct {
    FilesScanned int `json:"files_scanned"`
    TextEntries int `json:"text_entries"`
    TranslationUnits int `json:"translation_units"`
    DynamicTemplateUnits int `json:"dynamic_template_units"`
    DynamicTemplateOccurrences int `json:"dynamic_template_occurrences"`
    CustomMonoBehavioursSeen int `json:"custom_monobehaviours_seen"`
    CustomMonoBehavioursWithText int `json:"custom_monobehaviours_with_text"`
    CustomCollectionFieldsSeen int `json:"custom_collection_fields_seen"`
    CustomCollectionValuesSeen int `json:"custom_collection_values_seen"`
    CustomCollectionValuesExtracted int `json:"custom_collection_values_extracted"`
    CustomCollectionValuesIgnored int `json:"custom_collection_values_ignored"`
    StructuredDocuments int `json:"structured_documents"`
    StructuredDocumentsParsed int `json:"structured_documents_parsed"`
    SurfaceObjectsObserved int `json:"surface_objects_observed"`
    SurfaceTextEntries int `json:"surface_text_entries"`
    DiagnosticCodes int `json:"diagnostic_codes"`
}

type unityR47WorkerStatus struct {
    EmbeddedBinaryStatus string `json:"embedded_binary_status"`
    LocalSidecarStatus string `json:"local_sidecar_status"`
    OpusModelsStatus string `json:"opus_models_status"`
    LocalProtocolStatus string `json:"local_protocol_status"`
    RuntimeBridgeStatus string `json:"runtime_bridge_status"`
    NativePresentationStatus string `json:"native_presentation_status"`
}

type unityR47Surface struct {
    ID string `json:"id"`
    Name string `json:"name"`
    VersionCandidate *bool `json:"version_candidate"`
    State string `json:"state"`
    ReaderStatus string `json:"reader_status"`
    ObjectsObserved int `json:"objects_observed"`
    ObjectsWithText int `json:"objects_with_text"`
    TextEntries int `json:"text_entries"`
    ComponentTypes []string `json:"component_types"`
    Fields []string `json:"fields"`
    ExampleLocations []string `json:"example_locations"`
    TranslationState string `json:"translation_state"`
    PresentationState string `json:"presentation_state"`
    Installable bool `json:"installable"`
}

type unityR47Format struct {
    Files int `json:"files"`
    Parsed int `json:"parsed"`
    Pending int `json:"pending"`
    Failed int `json:"failed"`
    Entries int `json:"entries"`
    Schemas []string `json:"schemas"`
}

type unityR47Diagnostic struct {
    Code string `json:"code"`
    Count int `json:"count"`
    Message string `json:"message"`
    ExamplePaths []string `json:"example_paths"`
    Reasons []string `json:"reasons"`
}

type unityR47InventoryReport struct {
    Schema string `json:"schema"`
    ReadOnly bool `json:"read_only"`
    GameExecuted bool `json:"game_executed"`
    GameFilesModified bool `json:"game_files_modified"`
    TranslationPerformed bool `json:"translation_performed"`
    InstallAllowed bool `json:"install_allowed"`
    NativeRenderCertified bool `json:"native_render_certified"`
    CoverageComplete bool `json:"coverage_complete"`
    InventoryComplete bool `json:"inventory_complete"`
    InventoryError string `json:"inventory_error"`
    ProfileIssue string `json:"profile_issue"`
    Profile json.RawMessage `json:"profile"`
    Adapter json.RawMessage `json:"adapter"`
    Worker unityR47WorkerStatus `json:"worker"`
    Counts unityR47Counts `json:"counts"`
    Surfaces []unityR47Surface `json:"surfaces"`
    FormatCoverage map[string]unityR47Format `json:"format_coverage"`
    Diagnostics []unityR47Diagnostic `json:"diagnostics"`
    DiagnosticCodes []string `json:"diagnostic_codes"`
    Interpretation string `json:"interpretation"`
}

type unityR47AdapterSummary struct {
    Decision string `json:"decision"`
    Route string `json:"route"`
    ReasonCodes []string `json:"reason_codes"`
    InstallAllowed bool `json:"install_allowed"`
    NativeRenderCertified bool `json:"native_render_certified"`
    GeneralInstallSupported bool `json:"general_install_supported"`
}

func unityR47SafeDiagnosticCode(value string) bool {
	if len(value) < 8 || len(value) > 128 {
		return false
	}
	prefixes := []string{
		"UNITY_R40_", "UNITY_R41_", "UNITY_R42_", "UNITY_R43_",
		"UNITY_R44_", "UNITY_R45_", "UNITY_R46_", "UNITY_R47_",
		"IA_UNITY_R47_",
	}
	allowed := false
	for _, prefix := range prefixes {
		if strings.HasPrefix(value, prefix) {
			allowed = true
			break
		}
	}
	if !allowed {
		return false
	}
	for _, char := range value {
		if !((char >= 'A' && char <= 'Z') || (char >= '0' && char <= '9') || char == '_') {
			return false
		}
	}
	return true
}

func unityR47InventoryDecode(raw []byte) (unityR47InventoryReport, error) {
    var out unityR47InventoryReport
    if len(raw) == 0 || len(raw) > 1024*1024 {
        return out, errors.New("IA_UNITY_R47_RESPUESTA_TAMANO")
    }
    decoder := json.NewDecoder(bytes.NewReader(raw))
    decoder.DisallowUnknownFields()
    if decoder.Decode(&out) != nil || decoder.Decode(new(any)) != io.EOF {
        return out, errors.New("IA_UNITY_R47_RESPUESTA_INVALIDA")
    }
    if out.Schema != "ia-unity-r47-diagnostic-v1" || !out.ReadOnly ||
        out.GameExecuted || out.GameFilesModified || out.TranslationPerformed ||
        out.InstallAllowed || out.NativeRenderCertified || out.CoverageComplete ||
        (out.InventoryError != "" && !unityR47SafeDiagnosticCode(out.InventoryError)) ||
        len(out.Surfaces) > 12 || len(out.Diagnostics) > 256 ||
        len(out.DiagnosticCodes) > 256 || len(out.FormatCoverage) > 64 {
        return out, errors.New("IA_UNITY_R47_RESPUESTA_PERFIL")
    }
    var adapter unityR47AdapterSummary
    if len(out.Adapter) == 0 || json.Unmarshal(out.Adapter, &adapter) != nil ||
        adapter.InstallAllowed || adapter.NativeRenderCertified || adapter.GeneralInstallSupported ||
        !unityOneOf(adapter.Decision, "profile_not_supplied", "candidate_profile_only",
            "profile_held", "exact_profile_evidence_incomplete", "exact_resource_profile_ready") ||
        !unityOneOf(adapter.Route, "diagnostic_only", "r36-mono", "r32-mono-legacy", "r36-il2cpp") {
        return out, errors.New("IA_UNITY_R47_ADAPTADOR_INVALIDO")
    }
    surfaceIDs := map[string]bool{}
    for _, surface := range out.Surfaces {
        if !unityOneOf(surface.ID, "surface.guitext", "surface.textmesh", "surface.imgui",
            "surface.ugui", "surface.tmp", "surface.ui_toolkit") ||
            surfaceIDs[surface.ID] || !unityOneOf(surface.State, "LEIBLE",
                "DETECTADO_SIN_TEXTO_LEIBLE", "CANDIDATO_NO_OBSERVADO",
                "CANDIDATO_NO_OBSERVABLE_POR_LECTOR_ESTATICO", "NO_CANDIDATO_EN_FAMILIA",
                "PERFIL_NO_INDICADO", "PERFIL_INVALIDO_O_INCOMPLETO", "BLOQUEADO") ||
            surface.TranslationState != "NO_EJECUTADA" ||
            surface.PresentationState != "NO_CERTIFICADA" || surface.Installable ||
            surface.TextEntries < 0 || surface.ObjectsObserved < 0 || surface.ObjectsWithText < 0 {
            return out, errors.New("IA_UNITY_R47_SUPERFICIE_INVALIDA")
        }
        surfaceIDs[surface.ID] = true
        for _, path := range surface.ExampleLocations {
            if !unityR47SafeRelativePath(path) {
                return out, errors.New("IA_UNITY_R47_RUTA_INVALIDA")
            }
        }
    }
    for _, diagnostic := range out.Diagnostics {
        if !strings.HasPrefix(diagnostic.Code, "UNITY_") || len(diagnostic.Code) > 128 ||
            diagnostic.Count < 0 || len(diagnostic.ExamplePaths) > 5 || len(diagnostic.Reasons) > 5 {
            return out, errors.New("IA_UNITY_R47_DIAGNOSTICO_INVALIDO")
        }
        for _, path := range diagnostic.ExamplePaths {
            if !unityR47SafeRelativePath(path) {
                return out, errors.New("IA_UNITY_R47_RUTA_INVALIDA")
            }
        }
    }
    for _, count := range []int{
        out.Counts.FilesScanned, out.Counts.TextEntries, out.Counts.TranslationUnits,
        out.Counts.DynamicTemplateUnits, out.Counts.DynamicTemplateOccurrences,
        out.Counts.CustomMonoBehavioursSeen, out.Counts.CustomMonoBehavioursWithText,
        out.Counts.CustomCollectionFieldsSeen, out.Counts.CustomCollectionValuesSeen,
        out.Counts.CustomCollectionValuesExtracted, out.Counts.CustomCollectionValuesIgnored,
        out.Counts.StructuredDocuments, out.Counts.StructuredDocumentsParsed,
        out.Counts.SurfaceObjectsObserved, out.Counts.SurfaceTextEntries, out.Counts.DiagnosticCodes,
    } {
        if count < 0 || count > 10000000 {
            return out, errors.New("IA_UNITY_R47_CONTADOR_INVALIDO")
        }
    }
    return out, nil
}

func unityR47SafeRelativePath(value string) bool {
	driveQualified := len(value) >= 2 && ((value[0] >= 'A' && value[0] <= 'Z') || (value[0] >= 'a' && value[0] <= 'z')) && value[1] == ':'
	if value == "" || len(value) > 1024 || filepath.IsAbs(value) || strings.HasPrefix(value, "/") || driveQualified || strings.ContainsRune(value, rune(92)) {
		return false
	}
	for _, part := range strings.Split(value, "/") {
		if part == ".." || part == "." {
			return false
		}
	}
	return true
}

type cappedUnityInventoryOutput struct { buf bytes.Buffer }

func (c *cappedUnityInventoryOutput) Write(p []byte) (int, error) {
    if c.buf.Len()+len(p) > 1024*1024 {
        return 0, errors.New("IA_UNITY_R47_RESPUESTA_TAMANO")
    }
    return c.buf.Write(p)
}

func unityR47InventoryInspect(exe string, engine unityReport) (unityR47InventoryReport, error) {
    var result unityR47InventoryReport
    if !ordinary(exe) || !strings.EqualFold(filepath.Ext(exe), ".exe") {
        return result, errors.New("IA_UNITY_EXE_INVALIDO")
    }
    exe, err := filepath.Abs(exe)
    if err != nil {
        return result, errors.New("IA_UNITY_EXE_INVALIDO")
    }
    dir, err := os.MkdirTemp("", "servidor-unity-r47-")
    if err != nil {
        return result, errors.New("IA_UNITY_TEMP")
    }
    defer os.RemoveAll(dir)
    worker := filepath.Join(dir, "UnityRuntime.exe")
    if len(unityRuntimeBytes) < 1024 || os.WriteFile(worker, unityRuntimeBytes, 0600) != nil {
        return result, errors.New("IA_UNITY_RUNTIME_NO_EMBEBIDO")
    }
    args := []string{"--r47-diagnose", "--root", filepath.Dir(exe),
        "--exe-name", filepath.Base(exe), "--timeout", "90"}
    if unityVersionRE.MatchString(engine.Version) && engine.Version != "unknown" &&
        unityOneOf(engine.Backend, "mono", "il2cpp") &&
        unityOneOf(engine.Arch, "x86", "x64", "arm64") {
        args = append(args, "--unity-version", engine.Version,
            "--backend", engine.Backend, "--arch", engine.Arch)
    }
    if engine.Steam {
        args = append(args, "--steam-detected")
    }
    ctx, cancel := context.WithTimeout(context.Background(), 150*time.Second)
    defer cancel()
    cmd := exec.CommandContext(ctx, worker, args...)
    cmd.Dir = dir
    cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true}
    var stdout, stderr cappedUnityInventoryOutput
    cmd.Stdout = &stdout
    cmd.Stderr = &stderr
    if err = cmd.Run(); err != nil {
        var failure struct {
            Schema string `json:"schema"`
            State  string `json:"state"`
            Code   string `json:"code"`
        }
        if json.Unmarshal(stderr.buf.Bytes(), &failure) == nil &&
            failure.Schema == "ia-unity-r47-diagnostic-v1" &&
            failure.State == "failed" && unityR47SafeDiagnosticCode(failure.Code) {
            return result, errors.New(failure.Code)
        }
        if ctx.Err() == context.DeadlineExceeded {
            return result, errors.New("UNITY_R47_INVENTORY_TIMEOUT")
        }
        return result, errors.New("IA_UNITY_R47_INVENTARIO_NO_VERIFICADO")
    }
    return unityR47InventoryDecode(stdout.buf.Bytes())
}

var iaUnityInventoryAction = unityR47InventoryInspect

func unityR47Report(engine unityReport, engineErr error, family r36FamilyReport, familyErr error,
	pilot pilotReport, pilotErr error, inventory unityR47InventoryReport, inventoryErr error) string {
	var b strings.Builder
	nl := string([]byte{13, 10})
	b.WriteString(unityR37Report(engine, engineErr, family, familyErr, pilot, pilotErr))
	b.WriteString(nl + "7. INVENTARIO DETALLADO Y COBERTURA R47" + nl)
	if inventoryErr != nil || inventory.InventoryError != "" {
		code := inventory.InventoryError
		if inventoryErr != nil {
			code = inventoryErr.Error()
		}
		if !unityR47SafeDiagnosticCode(code) {
			code = "IA_UNITY_R47_INVENTARIO_NO_VERIFICADO"
		}
		b.WriteString("[IA_UNITY_R47_INVENTARIO_NO_VERIFICADO]" + nl)
		fmt.Fprintf(&b, "Motivo técnico: %s"+nl, code)
		b.WriteString("No se pudo completar el inventario estático. No se afirma que el juego carezca de textos; el lector no entregó un resultado verificable." + nl)
	}
	fmt.Fprintf(&b, "Archivos examinados: %d; entradas de texto: %d; unidades contextuales: %d"+nl,
		inventory.Counts.FilesScanned, inventory.Counts.TextEntries, inventory.Counts.TranslationUnits)
	fmt.Fprintf(&b, "Plantillas dinámicas: %d (%d apariciones)"+nl,
		inventory.Counts.DynamicTemplateUnits, inventory.Counts.DynamicTemplateOccurrences)
	fmt.Fprintf(&b, "Componentes personalizados: %d vistos; %d con candidatos"+nl,
		inventory.Counts.CustomMonoBehavioursSeen, inventory.Counts.CustomMonoBehavioursWithText)
	fmt.Fprintf(&b, "Colecciones personalizadas: %d campos; %d valores vistos; %d extraídos; %d ignorados"+nl,
		inventory.Counts.CustomCollectionFieldsSeen, inventory.Counts.CustomCollectionValuesSeen,
		inventory.Counts.CustomCollectionValuesExtracted, inventory.Counts.CustomCollectionValuesIgnored)
	fmt.Fprintf(&b, "Documentos estructurados: %d; leídos: %d; inventario completo: %t"+nl,
		inventory.Counts.StructuredDocuments, inventory.Counts.StructuredDocumentsParsed, inventory.InventoryComplete)

	b.WriteString(nl + "SUPERFICIES Y LECTORES" + nl)
	for _, surface := range inventory.Surfaces {
		fmt.Fprintf(&b, "- %s [%s]: objetos %d; objetos con texto %d; entradas %d"+nl,
			surface.Name, surface.State, surface.ObjectsObserved, surface.ObjectsWithText, surface.TextEntries)
		if len(surface.ExampleLocations) > 0 {
			fmt.Fprintf(&b, "  Ejemplo: %s"+nl, surface.ExampleLocations[0])
		}
	}

	b.WriteString(nl + "FORMATOS" + nl)
	for extension, format := range inventory.FormatCoverage {
		fmt.Fprintf(&b, "- %s: %d archivos; %d leídos; %d pendientes; %d fallidos; %d entradas"+nl,
			extension, format.Files, format.Parsed, format.Pending, format.Failed, format.Entries)
	}

	b.WriteString(nl + "DIAGNÓSTICOS Y MOTIVOS" + nl)
	if len(inventory.Diagnostics) == 0 {
		b.WriteString("- No se registraron códigos de error en los lectores ejecutados." + nl)
	}
	for index, diagnostic := range inventory.Diagnostics {
		if index >= 15 {
			break
		}
		fmt.Fprintf(&b, "- %s (%d): %s"+nl, diagnostic.Code, diagnostic.Count, diagnostic.Message)
		for _, path := range diagnostic.ExamplePaths {
			fmt.Fprintf(&b, "  Ruta: %s"+nl, path)
		}
		for _, reason := range diagnostic.Reasons {
			fmt.Fprintf(&b, "  Motivo: %s"+nl, reason)
		}
	}

	b.WriteString(nl + "ADAPTADOR COMPUESTO R46" + nl)
	var adapter unityR47AdapterSummary
	if json.Unmarshal(inventory.Adapter, &adapter) == nil {
		fmt.Fprintf(&b, "Decisión: %s; ruta: %s"+nl, adapter.Decision, adapter.Route)
		if len(adapter.ReasonCodes) == 0 {
			b.WriteString("Motivos: ninguno adicional en el selector R46" + nl)
		} else {
			fmt.Fprintf(&b, "Motivos: %s"+nl, strings.Join(adapter.ReasonCodes, ", "))
		}
	} else {
		b.WriteString("Decisión: no verificada; ruta: diagnostic_only" + nl)
		if engineErr == nil {
			fmt.Fprintf(&b, "Perfil detectado: Unity %s; runtime %s; arquitectura %s"+nl, engine.Version, engine.Backend, engine.Arch)
		}
		b.WriteString("Motivo: no se recibió una respuesta verificable del selector R46." + nl)
	}
	b.WriteString("Instalación desde este diagnóstico: bloqueada; requiere el recibo y el router transaccional aprobado." + nl)
	b.WriteString("Traducción ejecutada: no. Presentación nativa certificada: no." + nl)
	if inventory.Worker.EmbeddedBinaryStatus == "" && inventory.Worker.OpusModelsStatus == "" && inventory.Worker.LocalProtocolStatus == "" {
		b.WriteString("Trabajador: no verificado; modelos OPUS: no comprobados; protocolo local: no comprobado." + nl)
	} else {
		fmt.Fprintf(&b, "Trabajador: %s; modelos OPUS: %s; protocolo local: %s"+nl,
			inventory.Worker.EmbeddedBinaryStatus, inventory.Worker.OpusModelsStatus,
			inventory.Worker.LocalProtocolStatus)
	}
	b.WriteString("Copia este informe completo para revisar los códigos y las rutas que quedaron pendientes." + nl)
	return b.String()
}

func unityR37Report(engine unityReport, engineErr error, family r36FamilyReport, familyErr error,
	pilot pilotReport, pilotErr error) string {
	var b strings.Builder
	b.WriteString("[IA_UNITY_R47] INFORME UNIFICADO DE IA TRADUCTORA\r\n")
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
	if ui.copyBtn != 0 {
		iaSet(ui.copyBtn, "Copiar diagnóstico")
	}
	iaUnityLog(ui, "[IA_UNITY_R47] Informe detallado preparado. El inventario se ejecuta al seleccionar el EXE.")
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
		ui.unityCheck, ui.unityLogs, ui.unityStatus, ui.copyBtn, ui.unityRestore,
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
		{ui.copyBtn, ui.unityActive && !ui.busy && ui.unityLogText != ""},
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
		report := "[IA_UNITY_R47] No se pudo completar el informe."
		state := ""
		defer func() {
			if recover() != nil {
				report = "[IA_UNITY_R47_DIAGNOSTICO_NO_VERIFICADO]"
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
		inventory, inventoryErr := iaUnityInventoryAction(selected, engine)
        report = unityR47Report(engine, engineErr, family, familyErr, pilot, pilotErr, inventory, inventoryErr)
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
