//go:build windows

package main

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const unityR37EngineSample = `{"schema":"ia-unity-r10-diagnostic-v1","slot":5,"arch":"x64","backend":"mono","version":"6000.3.17f1","steam":false,"route":"owner-adapter-required","reasons":[],"owner_receipt":false,"runtime":"absent","cache_present":false,"native_certified":false,"install_enabled":false,"release_hold":"IA_UNITY_R9_NATIVE_CERTIFICATION_PENDING"}`

const unityR37FamilySample = `{"schema":"ia-unity-r35-family-v1","slot":5,"version":"6000.3.17f1","family":"6000.3","group":"modern","arch":"x64","backend":"mono","steam":false,"engine_reasons":[],"candidate_surfaces":["TextMesh","IMGUI","uGUI","TMP-if-present","UI-Toolkit-if-present"],"catalog":"binary-or-unrecognized","catalog_stringtable_locations":0,"owner_receipt_present":false,"owner_verified":false,"route":"diagnostic-only","reason":"no-verified-installation-interface","owner_sidecar_install_enabled":false,"automatic_game_patch_enabled":false,"native_render_certified":false}`

const unityR47InventorySample = `{"schema":"ia-unity-r47-diagnostic-v1","read_only":true,"game_executed":false,"game_files_modified":false,"translation_performed":false,"install_allowed":false,"native_render_certified":false,"coverage_complete":false,"inventory_complete":true,"profile_issue":null,"profile":{"version":"6000.3.17f1","family":"6000.3","group":"modern","backend":"mono","architecture":"x64","executable_name":"Game.exe","steam_detected":false},"adapter":{"schema":"ia-unity-r46-composite-adapter-catalog-v1","decision":"candidate_profile_only","route":"diagnostic_only","reason_codes":["UNITY_R46_NO_EXACT_RESOURCE_ADAPTER"],"install_allowed":false,"native_render_certified":false,"general_install_supported":false},"worker":{"embedded_binary_status":"NOT_COMPROBADO_POR_INVENTARIO","local_sidecar_status":"NO_VERIFICADO","opus_models_status":"NO_COMPROBADOS","local_protocol_status":"NO_COMPROBADO","runtime_bridge_status":"owner_native_adapter_required","native_presentation_status":"NO_CERTIFICADA"},"counts":{"files_scanned":4,"text_entries":5,"translation_units":4,"dynamic_template_units":1,"dynamic_template_occurrences":2,"custom_monobehaviours_seen":1,"custom_monobehaviours_with_text":1,"custom_collection_fields_seen":1,"custom_collection_values_seen":2,"custom_collection_values_extracted":2,"custom_collection_values_ignored":0,"structured_documents":1,"structured_documents_parsed":1,"surface_objects_observed":3,"surface_text_entries":2,"diagnostic_codes":1},"surfaces":[{"id":"surface.ui_toolkit","name":"UI Toolkit","version_candidate":true,"state":"LEIBLE","reader_status":"observed_with_text_candidates","objects_observed":2,"objects_with_text":2,"text_entries":2,"component_types":["UnityEngine.UIElements.Label"],"fields":["text"],"example_locations":["Assets/UI/Main.uxml#UXML/Label[2]@text"],"translation_state":"NO_EJECUTADA","presentation_state":"NO_CERTIFICADA","installable":false}],"format_coverage":{".uxml":{"files":1,"parsed":1,"pending":0,"failed":0,"entries":2,"schemas":["unity-ui-toolkit-uxml-v1"]}},"diagnostics":[{"code":"UNITY_R44_UXML_BINDING_EXPRESSION_PENDING","count":1,"message":"El atributo usa binding dinámico.","example_paths":["Assets/UI/Main.uxml"],"reasons":[]}],"diagnostic_codes":["UNITY_R44_UXML_BINDING_EXPRESSION_PENDING"],"interpretation":"Lectura estática solamente."}`

const unityR37PilotSample = `{"schema":"ia-unity-r36-pilot-v1","profile":"none","state":"unsupported","rows":0,"native_certified":false,"full_install":false}`

func unityR37Samples(t *testing.T) (unityReport, r36FamilyReport, pilotReport) {
	t.Helper()
	engine, err := unityDecode([]byte(unityR37EngineSample))
	if err != nil {
		t.Fatal(err)
	}
	family, err := r36FamilyDecode([]byte(unityR37FamilySample))
	if err != nil {
		t.Fatal(err)
	}
	pilot, err := pilotDecode([]byte(unityR37PilotSample))
	if err != nil {
		t.Fatal(err)
	}
	return engine, family, pilot
}

func unityR47Samples(t *testing.T) unityR47InventoryReport {
	t.Helper()
	report, err := unityR47InventoryDecode([]byte(unityR47InventorySample))
	if err != nil {
		t.Fatal(err)
	}
	return report
}

func TestUnityR37ReportExplainsUnsupportedUnity6Mono(t *testing.T) {
	engine, family, pilot := unityR37Samples(t)
	report := unityR37Report(engine, nil, family, nil, pilot, nil)
	for _, expected := range []string{
		"6000.3.17f1",
		"Runtime: mono",
		"Arquitectura: x64",
		"Binario del trabajador embebido: presente (firma MZ); ejecución no comprobada",
		"Paquete lateral del trabajador R8: ausente (normal antes de instalar)",
		"binary-or-unrecognized",
		"no-verified-installation-interface",
		"Perfil R36: none; estado: unsupported",
		"Inferencia OPUS nueva para este videojuego: no ejecutada",
		"Presentación nativa dentro del juego: no certificada",
		"No existe un perfil R36 aprobado",
	} {
		if !strings.Contains(report, expected) {
			t.Fatalf("report missing %q:\n%s", expected, report)
		}
	}
	if strings.Contains(report, "trabajador integrado en Servidor.exe: disponible") || !strings.Contains(report, "Modelos OPUS y respuesta del protocolo local: no comprobados") {
		t.Fatal("report overstates worker readiness or omits the OPUS/protocol check")
	}
}

func TestUnityR37InstallAndRestoreGates(t *testing.T) {
	for _, state := range []string{"available", "pending", "restored"} {
		if !pilotAllowed(state, "install") {
			t.Fatalf("install should be allowed for bounded approved state %q", state)
		}
	}
	for _, state := range []string{"unsupported", "conflict", "installed", "legacy"} {
		if pilotAllowed(state, "install") {
			t.Fatalf("install must stay blocked for state %q", state)
		}
	}
	for _, state := range []string{"installed", "pending", "legacy"} {
		if !pilotAllowed(state, "restore") {
			t.Fatalf("restore should be available for owned state %q", state)
		}
	}
	for _, state := range []string{"unsupported", "available", "restored", "conflict"} {
		if pilotAllowed(state, "restore") {
			t.Fatalf("restore must stay blocked for state %q", state)
		}
	}
}

func waitUnityR37Result(t *testing.T, ui *iaUI) {
	t.Helper()
	deadline := time.Now().Add(3 * time.Second)
	for {
		ui.mu.Lock()
		ready := ui.unityResult != ""
		ui.mu.Unlock()
		if ready {
			return
		}
		if time.Now().After(deadline) {
			t.Fatal("Unity R37 asynchronous report timed out")
		}
		time.Sleep(10 * time.Millisecond)
	}
}

func TestUnityR37AsyncReportDoesNotTouchOtherEngines(t *testing.T) {
	oldInspect, oldFamily, oldPilot, oldInventory := iaUnityInspectAction, iaUnityFamilyAction, iaUnityPilotAction, iaUnityInventoryAction
	defer func() {
		iaUnityInspectAction = oldInspect
		iaUnityFamilyAction = oldFamily
		iaUnityPilotAction = oldPilot
		iaUnityInventoryAction = oldInventory
	}()
	engine, family, pilot := unityR37Samples(t)
	iaUnityInspectAction = func(string) (unityReport, error) { return engine, nil }
	iaUnityFamilyAction = func(string) (r36FamilyReport, error) { return family, nil }
	iaUnityPilotAction = func(action, game, source string) (pilotReport, error) {
		if action != "status" || game != "fixture.exe" || source != "" {
			t.Fatalf("unexpected pilot status request: %s %s %s", action, game, source)
		}
		return pilot, nil
	}
	inventory := unityR47Samples(t)
	iaUnityInventoryAction = func(game string, got unityReport) (unityR47InventoryReport, error) {
		if game != "fixture.exe" || got.Version != engine.Version {
			t.Fatalf("unexpected R47 inventory request: %s %s", game, got.Version)
		}
		return inventory, nil
	}
	ui := &iaUI{
		hwnd: 0, unityActive: true, unityFile: "fixture.exe",
		gameFile: "RPG.exe", webFile: "WEB.exe", renpyFile: "RenPy.exe",
		godotFile: "Godot.exe", logText: "RPG log", godotLogText: "Godot log",
	}
	iaUnityStart(ui)
	waitUnityR37Result(t, ui)
	iaUnityFinish(ui)
	if ui.busy || ui.unityPilotState != "unsupported" {
		t.Fatalf("unexpected final Unity state: busy=%t state=%q", ui.busy, ui.unityPilotState)
	}
	if !strings.Contains(ui.unityLogText, "no-verified-installation-interface") {
		t.Fatal("unified report did not reach the Unity diagnostic area")
	}
	if ui.gameFile != "RPG.exe" || ui.webFile != "WEB.exe" || ui.renpyFile != "RenPy.exe" ||
		ui.godotFile != "Godot.exe" || ui.logText != "RPG log" || ui.godotLogText != "Godot log" {
		t.Fatal("Unity report modified another engine's state")
	}
}

func TestUnityR37SelectionAutomaticallyRunsReadOnlyReport(t *testing.T) {
	oldSelect, oldInspect, oldFamily, oldPilot, oldInventory := iaSelectUnityFile, iaUnityInspectAction, iaUnityFamilyAction, iaUnityPilotAction, iaUnityInventoryAction
	defer func() {
		iaSelectUnityFile = oldSelect
		iaUnityInspectAction = oldInspect
		iaUnityFamilyAction = oldFamily
		iaUnityPilotAction = oldPilot
		iaUnityInventoryAction = oldInventory
	}()
	engine, family, pilot := unityR37Samples(t)
	path := filepath.Join(t.TempDir(), "Game.exe")
	if err := os.WriteFile(path, []byte("synthetic selection fixture"), 0600); err != nil {
		t.Fatal(err)
	}
	iaSelectUnityFile = func(uintptr) (string, error) { return path, nil }
	iaUnityInspectAction = func(string) (unityReport, error) { return engine, nil }
	iaUnityFamilyAction = func(string) (r36FamilyReport, error) { return family, nil }
	iaUnityPilotAction = func(action, game, source string) (pilotReport, error) { return pilot, nil }
	inventory := unityR47Samples(t)
	iaUnityInventoryAction = func(game string, got unityReport) (unityR47InventoryReport, error) {
		if game != path || got.Version != engine.Version {
			t.Fatalf("unexpected R47 inventory request: %s %s", game, got.Version)
		}
		return inventory, nil
	}
	ui := &iaUI{unityActive: true, unityStatus: 0}
	iaUnitySelect(ui)
	waitUnityR37Result(t, ui)
	iaUnityFinish(ui)
	if ui.unityFile != path || ui.unityPilotState != "unsupported" {
		t.Fatalf("selection/report state mismatch: %q %q", ui.unityFile, ui.unityPilotState)
	}
	if !strings.Contains(ui.unityLogText, "Unity 6000.3.17f1") {
		t.Fatal("selection did not populate the detailed report")
	}
}

func TestUnityR47InventoryDecodeAndFailClosedFlags(t *testing.T) {
	report := unityR47Samples(t)
	if report.Schema != "ia-unity-r47-diagnostic-v1" || report.Counts.TextEntries != 5 ||
		len(report.Surfaces) != 1 || report.Surfaces[0].State != "LEIBLE" {
		t.Fatalf("unexpected R47 report: %+v", report)
	}
	if _, err := unityR47InventoryDecode([]byte(strings.Replace(unityR47InventorySample,
		"\"install_allowed\":false", "\"install_allowed\":true", 1))); err == nil {
		t.Fatal("R47 report must never authorize installation")
	}
	if _, err := unityR47InventoryDecode([]byte(strings.Replace(unityR47InventorySample,
		"Assets/UI/Main.uxml", "C:/private/Game/Main.uxml", 1))); err == nil {
		t.Fatal("R47 report must reject absolute game paths")
	}
}

func TestUnityR47ReportIncludesCountsSurfaceAndExactDiagnostic(t *testing.T) {
	engine, family, pilot := unityR37Samples(t)
	inventory := unityR47Samples(t)
	report := unityR47Report(engine, nil, family, nil, pilot, nil, inventory, nil)
	for _, expected := range []string{
		"INFORME UNIFICADO DE IA TRADUCTORA",
		"Plantillas dinámicas: 1 (2 apariciones)",
		"UI Toolkit [LEIBLE]",
		"UNITY_R44_UXML_BINDING_EXPRESSION_PENDING",
		"Assets/UI/Main.uxml",
		"Decisión: candidate_profile_only; ruta: diagnostic_only",
		"Instalación desde este diagnóstico: bloqueada",
		"Traducción ejecutada: no. Presentación nativa certificada: no.",
	} {
		if !strings.Contains(report, expected) {
			t.Fatalf("R47 report missing %q:\n%s", expected, report)
		}
	}
}

func TestUnityR37CancelPreservesCurrentSelection(t *testing.T) {
	oldSelect := iaSelectUnityFile
	defer func() { iaSelectUnityFile = oldSelect }()
	iaSelectUnityFile = func(uintptr) (string, error) { return "", nil }
	ui := &iaUI{unityActive: true, unityFile: "previous.exe"}
	iaUnitySelect(ui)
	if ui.unityFile != "previous.exe" {
		t.Fatal("cancelled selection discarded the previous game")
	}
}

func TestUnityR37InvalidSelectionDisarmsPreviousGame(t *testing.T) {
	oldSelect := iaSelectUnityFile
	defer func() { iaSelectUnityFile = oldSelect }()
	iaSelectUnityFile = func(uintptr) (string, error) { return "not-a-game.txt", nil }
	ui := &iaUI{unityActive: true, unityFile: "previous.exe"}
	iaUnitySelect(ui)
	if ui.unityFile != "" {
		t.Fatal("invalid selection left an old game armed")
	}
}

func TestUnityR47ReportPreservesAdapterWhenInventoryFails(t *testing.T) {
	engine, family, pilot := unityR37Samples(t)
	inventory := unityR47Samples(t)
	inventory.InventoryError = "UNITY_R40_ROOT_UNAVAILABLE"
	report := unityR47Report(engine, nil, family, nil, pilot, nil, inventory, nil)
	for _, expected := range []string{
		"INVENTARIO DETALLADO Y COBERTURA R47",
		"IA_UNITY_R47_INVENTARIO_NO_VERIFICADO",
		"Motivo técnico: UNITY_R40_ROOT_UNAVAILABLE",
		"ADAPTADOR COMPUESTO R46",
		"Decisión: candidate_profile_only; ruta: diagnostic_only",
		"Instalación desde este diagnóstico: bloqueada",
	} {
		if !strings.Contains(report, expected) {
			t.Fatalf("R47 failure report missing %q:\n%s", expected, report)
		}
	}

	report = unityR47Report(engine, nil, family, nil, pilot, nil,
		unityR47InventoryReport{}, errors.New("UNITY_R47_DIAGNOSTIC_IMPORT_FAILED"))
	for _, expected := range []string{
		"Motivo técnico: UNITY_R47_DIAGNOSTIC_IMPORT_FAILED",
		"ADAPTADOR COMPUESTO R46",
		"Decisión: no verificada; ruta: diagnostic_only",
		"Perfil detectado: Unity 6000.3.17f1; runtime mono; arquitectura x64",
	} {
		if !strings.Contains(report, expected) {
			t.Fatalf("R47 fallback report missing %q:\n%s", expected, report)
		}
	}
}
