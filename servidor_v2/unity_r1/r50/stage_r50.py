"""Stage R50 resource-priority reporting over the approved R49 UI."""
import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r49"))
from stage_r49 import stage as stage_r49


def once(text, old, new, name):
    if text.count(old) != 1:
        raise ValueError("R50_STAGE_MARKER:" + name)
    return text.replace(old, new, 1)


def stage(source, dest, worker):
    stage_r49(source, dest, worker)
    folder = Path(dest) / "cmd" / "servidor"
    main = folder / "ui_windows.go"
    text = main.read_text(encoding="utf8")
    text = text.replace("Servidor R47 — Unity R49", "Servidor R47 — Unity R50")
    text = text.replace("Servidor R47 · Unity R49", "Servidor R47 · Unity R50")
    main.write_text(text, encoding="utf8")

    overlay = folder / "unity_ui_windows.go"
    text = overlay.read_text(encoding="utf8")
    text = once(
        text,
        '    Interpretation string `json:"interpretation"`',
        '    ResourcePlan json.RawMessage `json:"resource_plan,omitempty"`\n    Interpretation string `json:"interpretation"`',
        "inventory resource-plan field",
    )
    text = once(
        text,
        "type unityR47AdapterSummary struct {",
        '''type unityR50ResourcePlan struct {
    Schema string `json:"schema"`
    UnityVersion string `json:"unity_version"`
    FamilyGroup string `json:"family_group"`
    Backend string `json:"backend"`
    Architecture string `json:"architecture"`
    CandidateFiles int `json:"candidate_files"`
    CatalogsSeen int `json:"catalogs_seen"`
    CatalogsRecognized int `json:"catalogs_recognized"`
    CatalogBundleReferences int `json:"catalog_bundle_references"`
    MatchedBundleFiles int `json:"matched_bundle_files"`
    PriorityCounts map[string]int `json:"priority_counts"`
    UnityPyAttemptedByPriority map[string]int `json:"unitypy_attempted_by_priority"`
    UnityPyBudgetHeldByPriority map[string]int `json:"unitypy_budget_held_by_priority"`
}

type unityR47AdapterSummary struct {''',
        "resource-plan struct",
    )
    text = once(
        text,
        "    surfaceIDs := map[string]bool{}",
        '''    if len(out.ResourcePlan) > 0 {
        var plan unityR50ResourcePlan
        if json.Unmarshal(out.ResourcePlan, &plan) != nil ||
            plan.Schema != "ia-unity-r50-resource-priority-v1" ||
            !unityOneOf(plan.FamilyGroup, "legacy", "classic", "transitional", "modern", "preview", "unclassified") ||
            !unityOneOf(plan.Backend, "", "mono", "il2cpp") ||
            !unityOneOf(plan.Architecture, "", "x86", "x64", "arm64") ||
            plan.CandidateFiles < 0 || plan.CandidateFiles > 50000 ||
            plan.CatalogsSeen < 0 || plan.CatalogsRecognized < 0 ||
            plan.CatalogBundleReferences < 0 || plan.MatchedBundleFiles < 0 ||
            len(plan.PriorityCounts) > 8 || len(plan.UnityPyAttemptedByPriority) > 8 ||
            len(plan.UnityPyBudgetHeldByPriority) > 8 {
            return out, errors.New("IA_UNITY_R50_RESOURCE_PLAN_INVALID")
        }
        allowed := map[string]bool{"catalog":true,"addressables_dependency":true,
            "localization_named":true,"streaming_text":true,"serialized_core":true,
            "generic_bundle":true,"other":true}
        for _, counts := range []map[string]int{plan.PriorityCounts, plan.UnityPyAttemptedByPriority, plan.UnityPyBudgetHeldByPriority} {
            for key, value := range counts {
                if !allowed[key] || value < 0 || value > 50000 {
                    return out, errors.New("IA_UNITY_R50_RESOURCE_PLAN_INVALID")
                }
            }
        }
    }
    surfaceIDs := map[string]bool{}''',
        "resource-plan validation",
    )
    text = once(
        text,
        '    b.WriteString(nl + "SUPERFICIES Y LECTORES" + nl)',
        '''    if len(inventory.ResourcePlan) > 0 {
        var plan unityR50ResourcePlan
        if json.Unmarshal(inventory.ResourcePlan, &plan) == nil {
            b.WriteString(nl + "PLAN DE LECTURA R50" + nl)
            fmt.Fprintf(&b, "Familia Unity: %s; versión: %s; archivos candidatos: %d"+nl,
                plan.FamilyGroup, plan.UnityVersion, plan.CandidateFiles)
            fmt.Fprintf(&b, "Catálogos Addressables reconocidos: %d de %d; referencias locales: %d; bundles coincidentes: %d"+nl,
                plan.CatalogsRecognized, plan.CatalogsSeen, plan.CatalogBundleReferences, plan.MatchedBundleFiles)
            for _, label := range []string{"catalog","addressables_dependency","localization_named","streaming_text","serialized_core","generic_bundle","other"} {
                if count := plan.UnityPyAttemptedByPriority[label]; count > 0 {
                    fmt.Fprintf(&b, "UnityPy leídos [%s]: %d"+nl, label, count)
                }
                if count := plan.UnityPyBudgetHeldByPriority[label]; count > 0 {
                    fmt.Fprintf(&b, "UnityPy pendientes por presupuesto [%s]: %d"+nl, label, count)
                }
            }
            b.WriteString("El orden prioriza candidatos; no descarta archivos ni certifica cobertura completa." + nl)
        }
    }
    b.WriteString(nl + "SUPERFICIES Y LECTORES" + nl)''',
        "resource-plan report section",
    )
    overlay.write_text(text, encoding="utf8")
    shutil.copyfile(HERE / "resource_plan_windows_test.go.txt", folder / "unity_r50_resource_plan_test.go")
    if "PLAN DE LECTURA R50" not in overlay.read_text(encoding="utf8"):
        raise ValueError("R50_REPORT_SECTION_MISSING")
    print("UNITY_R50_VERSION_AWARE_RESOURCE_PRIORITY_STAGED", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("source", "dest", "worker"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    stage(args.source, args.dest, args.worker)
