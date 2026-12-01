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
        '''    MatchedBundleFiles int `json:"matched_bundle_files"`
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
        '''            plan.CatalogBundleReferences < 0 || plan.MatchedBundleFiles < 0 ||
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
    overlay.write_text(text, encoding="utf8")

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
