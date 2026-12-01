import json
import unittest

from adapter_registry import (
    API_COMPILE_VERSIONS,
    CONTENT_ROLES,
    RESOURCE_READERS,
    SCHEMA,
    resolve,
)

class CapabilityRegistryTests(unittest.TestCase):
    def test_recognized_version_families_keep_exact_version(self):
        cases = (
            ("1.0.0f1", "legacy"),
            ("4.6.0f1", "classic"),
            ("2019.4.40f1", "transitional"),
            ("2022.3.62f1", "modern"),
            ("6000.3.17f1", "modern"),
        )
        for version, group in cases:
            with self.subTest(version=version):
                report = resolve(version, "mono", "x64")
                self.assertEqual(report["profile"]["version"], version)
                self.assertEqual(report["profile"]["group"], group)

    def test_surface_candidates_follow_upstream_version_profile(self):
        legacy = resolve("3.5.7f1", "mono", "x86")
        modern = resolve("2022.3.62f1", "mono", "x64")
        by_id = {row["id"]: row for row in legacy["surface_adapters"]}
        self.assertTrue(by_id["surface.guitext"]["version_candidate"])
        self.assertFalse(by_id["surface.ugui"]["version_candidate"])
        self.assertFalse(by_id["surface.tmp"]["version_candidate"])
        modern_by_id = {row["id"]: row for row in modern["surface_adapters"]}
        self.assertFalse(modern_by_id["surface.guitext"]["version_candidate"])
        self.assertTrue(modern_by_id["surface.ugui"]["version_candidate"])
        self.assertEqual(modern_by_id["surface.tmp"]["state"], "candidate_if_package_and_control_present")
        self.assertEqual(modern_by_id["surface.ui_toolkit"]["state"], "candidate_if_package_and_control_present")

    def test_candidate_is_never_reported_as_detected_or_installed(self):
        report = resolve("6000.3.17f1", "mono", "x64")
        for row in report["surface_adapters"]:
            self.assertEqual(row["control_presence"], "not_scanned")
            self.assertFalse(row["installable"])
            self.assertFalse(row["automatic_discovery"])
        self.assertFalse(report["install_allowed"])
        self.assertFalse(report["automatic_game_patch_enabled"])
        self.assertFalse(report["native_render_certified"])

    def test_preview_and_prerelease_profiles_are_held(self):
        for version in ("7000.0.0a1", "6000.3.17b1"):
            with self.subTest(version=version):
                report = resolve(version, "mono", "x64")
                self.assertEqual(report["decision"], "profile_held")
                self.assertIn("UNITY_PREVIEW_OR_PRERELEASE_HELD", report["reason_codes"])
                self.assertFalse(report["install_allowed"])

    def test_unclassified_future_version_has_no_surface_candidates(self):
        report = resolve("2024.1.0f1", "mono", "x64")
        self.assertEqual(report["decision"], "profile_held")
        self.assertIn("UNITY_VERSION_FAMILY_UNCLASSIFIED", report["reason_codes"])
        self.assertTrue(all(not row["version_candidate"] for row in report["surface_adapters"]))

    def test_unknown_backend_and_unsupported_architecture_are_held(self):
        unknown_backend = resolve("2022.3.62f1", "ambiguous", "x64")
        arm64 = resolve("2022.3.62f1", "il2cpp", "arm64")
        self.assertIn("UNITY_BACKEND_UNKNOWN_OR_UNSUPPORTED", unknown_backend["reason_codes"])
        self.assertIn("UNITY_ARCHITECTURE_NOT_IN_INSTALL_MATRIX", arm64["reason_codes"])
        self.assertFalse(unknown_backend["install_allowed"])
        self.assertFalse(arm64["install_allowed"])

    def test_mono_and_il2cpp_select_distinct_non_universal_routes(self):
        mono = resolve("2022.3.62f1", "mono", "x64")
        il2cpp = resolve("2022.3.62f1", "il2cpp", "x64")
        self.assertEqual(mono["runtime_adapter"]["id"], "runtime.mono")
        self.assertEqual(il2cpp["runtime_adapter"]["id"], "runtime.il2cpp")
        self.assertNotEqual(mono["runtime_adapter"]["state"], il2cpp["runtime_adapter"]["state"])
        self.assertFalse(mono["runtime_adapter"]["general_install_supported"])
        self.assertFalse(il2cpp["runtime_adapter"]["general_install_supported"])

    def test_store_route_requires_separate_review(self):
        report = resolve("2022.3.62f1", "mono", "x64", steam_detected=True)
        self.assertEqual(report["decision"], "profile_held")
        self.assertIn("UNITY_STORE_ROUTE_REQUIRES_SEPARATE_REVIEW", report["reason_codes"])
        self.assertEqual(report["route"], "diagnostic_only")

    def test_resource_reader_scope_does_not_claim_universal_extraction(self):
        readers = {row["id"]: row for row in RESOURCE_READERS}
        self.assertEqual(readers["reader.addressables_stringtable"]["state"], "bounded_typed_candidate")
        self.assertEqual(readers["reader.assetbundle_header"]["state"], "bounded_unitypy_inventory")
        self.assertEqual(readers["reader.resources_textasset"]["state"], "read_only_structured_textasset_r42")
        self.assertEqual(readers["reader.generic_streamingassets"]["state"], "bounded_read_only_inventory_with_r42_schemas")
        self.assertEqual(readers["reader.scene_prefab_component_text"]["state"], "known_fields_plus_r45_semantic_named_collections")
        self.assertEqual(readers["reader.custom_component_string_collections"]["state"], "r45_semantic_named_string_collection_allowlist")
        self.assertEqual(readers["reader.streamingassets_structured_formats"]["state"], "explicit_json_csv_xml_tsv_yaml_gettext_po_schemas")
        self.assertEqual(readers["reader.contextual_translation_units"]["state"], "context_safe_dedup")
        self.assertEqual(readers["reader.dynamic_template_static_analysis"]["state"], "static_template_evidence_only")
        self.assertEqual(readers["reader.surface_coverage_matrix"]["state"], "version_candidate_vs_inventory_evidence")
        self.assertEqual(readers["reader.surface_specific_component_fields"]["state"], "r44_per_surface_field_allowlists")
        self.assertEqual(readers["reader.ui_toolkit_uxml"]["state"], "bounded_uxml_attribute_reader")
        self.assertEqual(readers["reader.composite_adapter_catalog"]["state"], "r46_exact_profile_manifest_selector")
        self.assertEqual(readers["reader.visual_ocr"]["state"], "qa_only")

    def test_dialogue_choice_notification_and_tooltip_scopes_are_explicit(self):
        roles = {row["id"]: row for row in CONTENT_ROLES}
        self.assertEqual(roles["content.dialogue"]["state"], "owner_authored_pagination_only")
        self.assertEqual(roles["content.dynamic_values"]["state"], "static_template_candidate_analysis")
        self.assertEqual(roles["content.notifications"]["state"], "fixed_game_catalog_only")
        self.assertEqual(roles["content.options"]["state"], "fixed_game_catalog_only")
        self.assertEqual(roles["content.choices"]["state"], "qa_visual_and_fixed_rows_only")
        self.assertEqual(roles["content.tooltips"]["state"], "semantic_custom_field_candidates_only")
        self.assertEqual(roles["content.subtitles"]["state"], "semantic_custom_field_candidates_only")
        self.assertEqual(roles["content.custom_components"]["state"], "semantic_string_field_allowlist_only")

    def test_compile_matrix_is_scoped_to_mono_x64_and_declared_versions(self):
        report = resolve("6000.3.17f1", "mono", "x64")
        evidence = report["evidence_scope"]["mono_api_compile_matrix"]
        self.assertEqual(evidence["backend"], "mono")
        self.assertEqual(evidence["architecture"], "x64")
        self.assertEqual(tuple(evidence["versions"]), API_COMPILE_VERSIONS)
        self.assertEqual(evidence["surface_count"], 6)
        self.assertNotIn("6000.3.17f1", evidence["versions"])

    def test_store_flag_must_be_boolean(self):
        with self.assertRaises(ValueError):
            resolve("2022.3.62f1", "mono", "x64", steam_detected="false")

    def test_malformed_inputs_fail_closed(self):
        for version, backend, arch in (
            ("../6000.3.17f1", "mono", "x64"),
            ("6000.3.17", "mono", "x64"),
            ("2022.3.62f1", "", "x64"),
            ("2022.3.62f1", "mono", ""),
        ):
            with self.subTest(version=version, backend=backend, arch=arch):
                with self.assertRaises(ValueError):
                    resolve(version, backend, arch)

    def test_report_is_deterministic_and_json_serializable(self):
        first = resolve("6000.3.17f1", "il2cpp", "x64")
        second = resolve("6000.3.17f1", "il2cpp", "x64")
        self.assertEqual(first, second)
        self.assertEqual(first["schema"], SCHEMA)
        self.assertEqual(json.loads(json.dumps(first, ensure_ascii=False)), first)

if __name__ == "__main__":
    unittest.main()
