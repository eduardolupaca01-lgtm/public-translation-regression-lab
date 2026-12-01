"""Stage R51 typed Addressables StringTable evidence over the approved R50 UI."""
import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r50"))
from stage_r50 import stage as stage_r50


def once(text, old, new, name):
    if text.count(old) != 1:
        raise ValueError("R51_STAGE_MARKER:" + name)
    return text.replace(old, new, 1)


def stage(source, dest, worker):
    stage_r50(source, dest, worker)
    folder = Path(dest) / "cmd" / "servidor"
    main = folder / "ui_windows.go"
    text = main.read_text(encoding="utf8")
    text = text.replace("Servidor R47 — Unity R50", "Servidor R47 — Unity R51")
    text = text.replace("Servidor R47 · Unity R50", "Servidor R47 · Unity R51")
    main.write_text(text, encoding="utf8")

    overlay = folder / "unity_ui_windows.go"
    text = overlay.read_text(encoding="utf8")
    text = text.replace("unityR50ResourcePlan", "unityR51ResourcePlan")
    text = text.replace("ia-unity-r50-resource-priority-v1", "ia-unity-r51-resource-priority-v1")
    text = text.replace("IA_UNITY_R50_RESOURCE_PLAN_INVALID", "IA_UNITY_R51_RESOURCE_PLAN_INVALID")
    text = text.replace("PLAN DE LECTURA R50", "PLAN DE LECTURA R51")

    text = once(
        text,
        '    MatchedBundleFiles int `json:"matched_bundle_files"`',
        '''    CatalogStatus string `json:"catalog_status"`
    CatalogFormat string `json:"catalog_format"`
    CatalogsUnrecognized int `json:"catalogs_unrecognized"`
    CatalogProbeCount int `json:"catalog_probe_count"`
    CatalogProbeLimited bool `json:"catalog_probe_limited"`
    RemoteCatalogConfigured bool `json:"remote_catalog_configured"`
    MatchedBundleFiles int `json:"matched_bundle_files"`
    StringTableGraphCatalogsRecognized int `json:"stringtable_graph_catalogs_recognized"`
    StringTableGraphCatalogsLimited int `json:"stringtable_graph_catalogs_limited"`
    StringTableAddresses int `json:"stringtable_addresses"`
    StringTableBundleReferences int `json:"stringtable_bundle_references"`
    MatchedStringTableBundleFiles int `json:"matched_stringtable_bundle_files"`''',
        "typed graph fields",
    )
    text = once(
        text,
        '            plan.CatalogBundleReferences < 0 || plan.MatchedBundleFiles < 0 ||',
        '''            !unityOneOf(plan.CatalogStatus, "", "recognized-stringtables", "recognized-no-stringtables", "remote-catalog-configured", "not-found-probe-limited", "not-found", "unrecognized") ||
            !unityOneOf(plan.CatalogFormat, "", "json", "binary", "embedded-json", "embedded-binary", "mixed") ||
            plan.CatalogsUnrecognized < 0 || plan.CatalogsUnrecognized > 50000 ||
            plan.CatalogProbeCount < 0 || plan.CatalogProbeCount > 50000 ||
            plan.CatalogBundleReferences < 0 || plan.MatchedBundleFiles < 0 ||
            plan.StringTableGraphCatalogsRecognized < 0 || plan.StringTableGraphCatalogsRecognized > 50000 ||
            plan.StringTableGraphCatalogsLimited < 0 || plan.StringTableGraphCatalogsLimited > 50000 ||
            plan.StringTableAddresses < 0 || plan.StringTableAddresses > 50000 ||
            plan.StringTableBundleReferences < 0 || plan.StringTableBundleReferences > 50000 ||
            plan.MatchedStringTableBundleFiles < 0 || plan.MatchedStringTableBundleFiles > 50000 ||''',
        "typed graph count validation",
    )
    text = once(
        text,
        '        allowed := map[string]bool{"catalog":true,"addressables_dependency":true,',
        '        allowed := map[string]bool{"catalog":true,"addressables_stringtable_dependency":true,"addressables_dependency":true,',
        "typed graph priority allowlist",
    )
    text = once(
        text,
        '''            fmt.Fprintf(&b, "Catálogos Addressables reconocidos: %d de %d; referencias locales: %d; bundles coincidentes: %d"+nl,
                plan.CatalogsRecognized, plan.CatalogsSeen, plan.CatalogBundleReferences, plan.MatchedBundleFiles)''',
        '''            fmt.Fprintf(&b, "Catálogos Addressables reconocidos: %d de %d; referencias locales: %d; bundles coincidentes: %d"+nl,
                plan.CatalogsRecognized, plan.CatalogsSeen, plan.CatalogBundleReferences, plan.MatchedBundleFiles)
            fmt.Fprintf(&b, "Dependencias StringTable Addressables: catálogos %d; limitados %d; direcciones tipadas %d; referencias locales %d; bundles coincidentes %d"+nl,
                plan.StringTableGraphCatalogsRecognized, plan.StringTableGraphCatalogsLimited,
                plan.StringTableAddresses, plan.StringTableBundleReferences, plan.MatchedStringTableBundleFiles)''',
        "typed graph report",
    )
    text = text.replace(
        '[]string{"catalog","addressables_dependency","localization_named","streaming_text","serialized_core","generic_bundle","other"}',
        '[]string{"catalog","addressables_stringtable_dependency","addressables_dependency","localization_named","streaming_text","serialized_core","generic_bundle","other"}',
    )
    bt = chr(96)
    old_maps = '    UnityPyAttemptedByPriority map[string]int §json:"unitypy_attempted_by_priority"§'.replace("§", bt)
    new_maps = '''    UnityPyAttemptedByPriority map[string]int §json:"unitypy_attempted_by_priority"§
    UnityPyParsedByPriority map[string]int §json:"unitypy_parsed_by_priority"§
    UnityPyFailedByPriority map[string]int §json:"unitypy_failed_by_priority"§'''.replace("§", bt)
    text = once(text, old_maps, new_maps, "UnityPy outcome fields")
    text = text.replace(
        "len(plan.UnityPyAttemptedByPriority) > 8 ||",
        "len(plan.UnityPyAttemptedByPriority) > 8 || len(plan.UnityPyParsedByPriority) > 8 || len(plan.UnityPyFailedByPriority) > 8 ||",
        1,
    )
    old_count_maps = "[]map[string]int{plan.PriorityCounts, plan.UnityPyAttemptedByPriority, plan.UnityPyBudgetHeldByPriority}"
    new_count_maps = "[]map[string]int{plan.PriorityCounts, plan.UnityPyAttemptedByPriority, plan.UnityPyParsedByPriority, plan.UnityPyFailedByPriority, plan.UnityPyBudgetHeldByPriority}"
    text = once(text, old_count_maps, new_count_maps, "UnityPy outcome map validation")
    report_start = text.index("func unityR47Report(")
    report_end = text.index("\nfunc unityR37Report(", report_start)
    compact_report = r'''func unityR51Total(values map[string]int) int {
    total := 0
    for _, value := range values {
        if value > 0 { total += value }
    }
    return total
}

func unityR51DiagnosticCount(inventory unityR47InventoryReport, code string) int {
    for _, diagnostic := range inventory.Diagnostics {
        if diagnostic.Code == code { return diagnostic.Count }
    }
    return 0
}

func unityR47Report(engine unityReport, engineErr error, family r36FamilyReport, familyErr error,
    pilot pilotReport, pilotErr error, inventory unityR47InventoryReport, inventoryErr error) string {
    var b strings.Builder
    nl := string([]byte{13, 10})
    b.WriteString("[IA_UNITY_R47] INFORME UNIFICADO DE IA TRADUCTORA" + nl)
    b.WriteString("Diagnóstico de solo lectura. No se modificó el juego." + nl)
    if engineErr == nil {
        fmt.Fprintf(&b, "Juego: Unity %s; runtime %s; arquitectura %s"+nl,
            engine.Version, engine.Backend, engine.Arch)
    } else {
        b.WriteString("Juego: identificación del motor no verificada." + nl)
    }

    b.WriteString(nl + "ESTADO DE INSTALACIÓN" + nl)
    var adapter unityR47AdapterSummary
    adapterOK := json.Unmarshal(inventory.Adapter, &adapter) == nil
    if adapterOK {
        fmt.Fprintf(&b, "Decisión: %s; ruta: %s"+nl, adapter.Decision, adapter.Route)
        exactMissing := false
        for _, reason := range adapter.ReasonCodes {
            if reason == "UNITY_R46_NO_EXACT_RESOURCE_ADAPTER" { exactMissing = true; break }
        }
        if exactMissing {
            b.WriteString("Bloqueo principal: no existe un adaptador aprobado para esta combinación exacta de versión, runtime y arquitectura." + nl)
        } else if adapter.Decision == "exact_profile_evidence_incomplete" {
            b.WriteString("Bloqueo principal: el perfil exacto necesita completar la evidencia y autorización de instalación." + nl)
        } else if adapter.Route == "diagnostic_only" {
            b.WriteString("Bloqueo principal: el selector no dispone de evidencia suficiente para permitir la instalación." + nl)
        }
    } else {
        b.WriteString("Decisión: no verificada; ruta: diagnostic_only" + nl)
        b.WriteString("Bloqueo principal: no se recibió una respuesta verificable del adaptador." + nl)
    }

    if familyErr == nil && family.Reason != "" {
        fmt.Fprintf(&b, "Motivo del perfil: %s"+nl, family.Reason)
    } else if familyErr != nil {
        fmt.Fprintf(&b, "Motivo del perfil: no verificado (%s)"+nl, familyErr.Error())
    }

    b.WriteString(nl + "PLAN DE LECTURA R51" + nl)
    var plan unityR51ResourcePlan
    planOK := len(inventory.ResourcePlan) > 0 &&
        json.Unmarshal(inventory.ResourcePlan, &plan) == nil &&
        plan.Schema == "ia-unity-r51-resource-priority-v1"
    if planOK {
        fmt.Fprintf(&b, "Familia Unity: %s; versión: %s"+nl, plan.FamilyGroup, plan.UnityVersion)
        switch plan.CatalogStatus {
        case "recognized-stringtables":
            fmt.Fprintf(&b, "Catálogo reconocido: %s; StringTables tipadas: %d."+nl,
                plan.CatalogFormat, plan.StringTableAddresses)
        case "recognized-no-stringtables":
            fmt.Fprintf(&b, "Catálogo reconocido (%s), pero no se detectaron entradas StringTable tipadas."+nl,
                plan.CatalogFormat)
        case "remote-catalog-configured":
            b.WriteString("No hay catálogo local verificado; settings.json indica una referencia remota que este diagnóstico no descarga." + nl)
        case "unrecognized":
            b.WriteString("Se encontraron candidatos a catálogo, pero su formato no pudo validarse." + nl)
        case "not-found-probe-limited":
            fmt.Fprintf(&b, "No se encontró catálogo legible en los archivos comprobados; se inspeccionaron %d bundles y quedaron candidatos sin revisar."+nl,
                plan.CatalogProbeCount)
        default:
            b.WriteString("No se detectó catálogo Addressables local JSON o binario en los recursos examinados." + nl)
        }
        if plan.CatalogProbeLimited && plan.CatalogStatus != "not-found-probe-limited" {
            b.WriteString("La búsqueda de catálogos embebidos quedó limitada por el presupuesto de lectura." + nl)
        }
        fmt.Fprintf(&b, "Dependencias StringTable Addressables: catálogos %d; direcciones tipadas %d; referencias locales %d; bundles coincidentes %d"+nl,
            plan.StringTableGraphCatalogsRecognized, plan.StringTableAddresses,
            plan.StringTableBundleReferences, plan.MatchedStringTableBundleFiles)
        fmt.Fprintf(&b, "Bundles UnityPy: leídos %d; fallidos %d; pendientes por presupuesto %d."+nl,
            unityR51Total(plan.UnityPyParsedByPriority),
            unityR51Total(plan.UnityPyFailedByPriority),
            unityR51Total(plan.UnityPyBudgetHeldByPriority))
    } else {
        b.WriteString("Plan de lectura: no verificado." + nl)
    }

    b.WriteString(nl + "INVENTARIO DETALLADO Y COBERTURA R47" + nl)
    inventoryFailed := inventoryErr != nil || inventory.InventoryError != ""
    if inventoryFailed {
        code := inventory.InventoryError
        if inventoryErr != nil { code = inventoryErr.Error() }
        if !unityR47SafeDiagnosticCode(code) { code = "IA_UNITY_R47_INVENTARIO_NO_VERIFICADO" }
        b.WriteString("[IA_UNITY_R47_INVENTARIO_NO_VERIFICADO]" + nl)
        fmt.Fprintf(&b, "Motivo técnico: %s"+nl, code)
        b.WriteString("El inventario no pudo completarse de forma verificable." + nl)
    }
    completeness := "parcial"
    inventoryComplete := inventory.InventoryComplete && !inventoryFailed
    if inventoryComplete { completeness = "completo" }
    fmt.Fprintf(&b, "Archivos examinados: %d; textos candidatos: %d; inventario: %s."+nl,
        inventory.Counts.FilesScanned, inventory.Counts.TextEntries, completeness)
    if failures := unityR51DiagnosticCount(inventory, "UNITY_R40_OBJECT_TYPETREE_FAILED"); failures > 0 {
        fmt.Fprintf(&b, "Objetos cuyos campos no se pudieron leer: %d."+nl, failures)
    }
    structuredPending := inventory.Counts.StructuredDocuments - inventory.Counts.StructuredDocumentsParsed
    if structuredPending > 0 {
        fmt.Fprintf(&b, "Documentos estructurados pendientes: %d."+nl, structuredPending)
    }
    b.WriteString("Traducción OPUS ejecutada durante el diagnóstico: no." + nl)
    b.WriteString("La instalación no comenzó y el juego permanece intacto." + nl)
    b.WriteString(nl + "ADAPTADOR COMPUESTO R46" + nl)
    if adapterOK {
        fmt.Fprintf(&b, "Decisión: %s; ruta: %s"+nl, adapter.Decision, adapter.Route)
        if len(adapter.ReasonCodes) > 0 {
            fmt.Fprintf(&b, "Código principal: %s"+nl, adapter.ReasonCodes[0])
        }
    } else {
        b.WriteString("Decisión: no verificada; ruta: diagnostic_only" + nl)
        if engineErr == nil {
            fmt.Fprintf(&b, "Perfil detectado: Unity %s; runtime %s; arquitectura %s"+nl,
                engine.Version, engine.Backend, engine.Arch)
        }
    }
    b.WriteString("Instalación desde este diagnóstico: bloqueada." + nl)
    b.WriteString("Copia este resumen para compartir los bloqueos principales." + nl)
    return b.String()
}
'''
    text = text[:report_start] + compact_report + text[report_end:]

    overlay.write_text(text, encoding="utf8")

    ui_tests = folder / "unity_ui_windows_test.go"
    ui_test_text = ui_tests.read_text(encoding="utf8")
    ui_test_text = once(
        ui_test_text,
        "\tfor _, expected := range []string{\n\t\t\"INFORME UNIFICADO DE IA TRADUCTORA\",\n\t\t\"Plantillas dinámicas: 1 (2 apariciones)\",\n\t\t\"UI Toolkit [LEIBLE]\",\n\t\t\"UNITY_R44_UXML_BINDING_EXPRESSION_PENDING\",\n\t\t\"Assets/UI/Main.uxml\",\n\t\t\"Decisión: candidate_profile_only; ruta: diagnostic_only\",\n\t\t\"Instalación desde este diagnóstico: bloqueada\",\n\t\t\"Traducción ejecutada: no. Presentación nativa certificada: no.\",\n\t} {",
        "\tfor _, expected := range []string{\n\t\t\"INFORME UNIFICADO DE IA TRADUCTORA\",\n\t\t\"Juego: Unity 6000.3.17f1; runtime mono; arquitectura x64\",\n\t\t\"Motivo del perfil: no-verified-installation-interface\",\n\t\t\"Decisión: candidate_profile_only; ruta: diagnostic_only\",\n\t\t\"PLAN DE LECTURA R51\",\n\t\t\"Plan de lectura: no verificado.\",\n\t\t\"INVENTARIO DETALLADO Y COBERTURA R47\",\n\t\t\"Archivos examinados: 4; textos candidatos: 5; inventario: completo.\",\n\t\t\"Traducción OPUS ejecutada durante el diagnóstico: no.\",\n\t\t\"ADAPTADOR COMPUESTO R46\",\n\t\t\"Instalación desde este diagnóstico: bloqueada.\",\n\t} {",
        "compact R51 UI report assertions",
    )
    ui_test_text = once(
        ui_test_text,
        "\t\t\"Instalación desde este diagnóstico: bloqueada\",\n\t} {\n\t\tif !strings.Contains(report, expected) {\n\t\t\tt.Fatalf(\"R47 failure report missing %q:\\\\n%s\", expected, report)\n\t\t}\n\t}",
        "\t\t\"Instalación desde este diagnóstico: bloqueada.\",\n\t\t\"Archivos examinados: 4; textos candidatos: 5; inventario: parcial.\",\n\t} {\n\t\tif !strings.Contains(report, expected) {\n\t\t\tt.Fatalf(\"R47 failure report missing %q:\\\\n%s\", expected, report)\n\t\t}\n\t}",
        "R51 incomplete-inventory assertion",
    )
    ui_tests.write_text(ui_test_text, encoding="utf8")

    old_test = folder / "unity_r50_resource_plan_test.go"
    if old_test.exists():
        old_test.unlink()
    shutil.copyfile(HERE / "resource_plan_windows_test.go.txt", folder / "unity_r51_resource_plan_test.go")
    if "PLAN DE LECTURA R51" not in overlay.read_text(encoding="utf8") or "Dependencias StringTable Addressables:" not in overlay.read_text(encoding="utf8"):
        raise ValueError("R51_REPORT_SECTION_MISSING")
    print("UNITY_R51_TYPED_ADDRESSABLES_STRINGTABLE_STAGED", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("source", "dest", "worker"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    stage(args.source, args.dest, args.worker)
