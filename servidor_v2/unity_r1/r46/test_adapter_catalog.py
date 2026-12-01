import json
import unittest

from adapter_catalog import (
    EXACT_RESOURCE_PROFILES,
    SCHEMA,
    catalog_sha256,
    resolve_adapter,
    validate_catalog,
)


class R46CompositeAdapterCatalogTests(unittest.TestCase):
    def resolve(self, version="2019.4.40f1", backend="mono", arch="x64",
                exe="DaggerfallUnity.exe", **kwargs):
        return resolve_adapter(version, backend, arch, exe, **kwargs)

    def test_catalog_contains_only_three_exact_resource_routes(self):
        self.assertTrue(validate_catalog())
        self.assertEqual(
            {row["id"] for row in EXACT_RESOURCE_PROFILES},
            {
                "dfu-2019.4.40f1-cve2025-x64-mono",
                "dfu-2019.4.40f1-cve2025-x86-legacy",
                "chopchop-2020.3.12f1-08alpha-x64-il2cpp",
            },
        )
        self.assertEqual(len(catalog_sha256()), 64)

    def test_exact_mono_profile_is_not_installable_without_all_evidence(self):
        report = self.resolve()
        self.assertEqual(report["decision"], "exact_profile_evidence_incomplete")
        self.assertEqual(report["route"], "r36-mono")
        self.assertIn("UNITY_R46_OWNER_RECEIPT_REQUIRED", report["reason_codes"])
        self.assertIn("UNITY_R46_RESOURCE_INVENTORY_REQUIRED", report["reason_codes"])
        self.assertIn("UNITY_R46_APPROVED_PAYLOAD_NOT_VERIFIED", report["reason_codes"])
        self.assertFalse(report["install_allowed"])
        self.assertFalse(report["native_render_certified"])

    def test_exact_mono_profile_requires_all_explicit_gates(self):
        report = self.resolve(
            owner_receipt_verified=True,
            resource_inventory_verified=True,
            adapter_payload_verified=True,
        )
        self.assertEqual(report["decision"], "exact_resource_profile_ready")
        self.assertTrue(report["install_allowed"])
        self.assertEqual(report["exact_adapter"]["approved_units"], 45)
        self.assertFalse(report["native_render_certified"])
        self.assertFalse(report["runtime_adapter"]["runtime_hook_installed"])

    def test_exact_legacy_x86_mono_route_is_separate(self):
        report = self.resolve(arch="x86")
        self.assertEqual(report["route"], "r32-mono-legacy")
        self.assertEqual(report["exact_adapter"]["approved_units"], 42)
        self.assertEqual(report["exact_adapter"]["adapter_kind"], "legacy-pinned-resource-transaction")
        self.assertFalse(report["install_allowed"])

    def test_exact_il2cpp_profile_uses_only_its_pinned_route(self):
        report = self.resolve(
            version="2020.3.12f1", backend="il2cpp", arch="x64", exe="Chop Chop.exe",
            owner_receipt_verified=True, resource_inventory_verified=True,
            adapter_payload_verified=True,
        )
        self.assertEqual(report["route"], "r36-il2cpp")
        self.assertEqual(report["exact_adapter"]["approved_units"], 30)
        self.assertTrue(report["install_allowed"])
        self.assertEqual(report["runtime_adapter"]["id"], "runtime.il2cpp")
        self.assertFalse(report["runtime_adapter"]["runtime_hook_installed"])

    def test_neighbor_versions_never_inherit_an_exact_adapter(self):
        for version in ("2019.4.41f1", "2020.3.13f1", "2022.3.62f1", "6000.3.17f1"):
            with self.subTest(version=version):
                report = self.resolve(
                    version=version, backend="mono", arch="x64", exe="DaggerfallUnity.exe",
                    owner_receipt_verified=True, resource_inventory_verified=True,
                    adapter_payload_verified=True,
                )
                self.assertIsNone(report["exact_adapter"])
                self.assertEqual(report["route"], "diagnostic_only")
                self.assertFalse(report["install_allowed"])
                self.assertIn("UNITY_R46_NO_EXACT_RESOURCE_ADAPTER", report["reason_codes"])

    def test_wrong_backend_arch_executable_and_store_route_are_held(self):
        cases = (
            ("2019.4.40f1", "il2cpp", "x64", "DaggerfallUnity.exe", False),
            ("2019.4.40f1", "mono", "x64", "OtherGame.exe", False),
            ("2020.3.12f1", "il2cpp", "x86", "Chop Chop.exe", False),
            ("2020.3.12f1", "il2cpp", "x64", "Chop Chop.exe", True),
        )
        for version, backend, arch, exe, steam in cases:
            with self.subTest(version=version, backend=backend, arch=arch, exe=exe, steam=steam):
                report = self.resolve(
                    version, backend, arch, exe, steam_detected=steam,
                    owner_receipt_verified=True, resource_inventory_verified=True,
                    adapter_payload_verified=True,
                )
                self.assertFalse(report["install_allowed"])
                self.assertEqual(report["route"], "diagnostic_only" if steam or not report["exact_adapter"] else report["route"])

    def test_preview_unclassified_and_arm64_are_never_installable(self):
        for version, arch in (("7000.0.0a1", "x64"), ("2024.1.0f1", "x64"),
                              ("6000.3.17f1", "arm64")):
            with self.subTest(version=version, arch=arch):
                backend = "mono"
                report = self.resolve(
                    version=version, backend=backend, arch=arch, exe="Game.exe",
                    owner_receipt_verified=True, resource_inventory_verified=True,
                    adapter_payload_verified=True,
                )
                self.assertFalse(report["install_allowed"])
                self.assertFalse(report["native_render_certified"])
        self.assertIn("UNITY_R46_ARCHITECTURE_NOT_SUPPORTED",
                      self.resolve(version="6000.3.17f1", arch="arm64", exe="Game.exe")["reason_codes"])

    def test_surface_package_and_control_evidence_are_separate(self):
        report = self.resolve(
            version="6000.3.17f1", exe="Game.exe",
            package_presence={"surface.tmp": True, "surface.ui_toolkit": False},
            control_presence={"surface.tmp": True, "surface.ui_toolkit": False},
        )
        rows = {row["id"]: row for row in report["surface_adapters"]}
        self.assertEqual(rows["surface.tmp"]["state"], "control_observed")
        self.assertEqual(rows["surface.ui_toolkit"]["state"], "package_not_present")
        self.assertFalse(rows["surface.tmp"]["installable_surface_adapter"])
        self.assertFalse(report["install_allowed"])

    def test_store_conflict_and_missing_owner_gates_are_not_overridden(self):
        common = dict(
            unity_version="2019.4.40f1", backend="mono", architecture="x64",
            executable_name="DaggerfallUnity.exe",
            owner_receipt_verified=True, resource_inventory_verified=True,
            adapter_payload_verified=True,
        )
        store = resolve_adapter(**common, steam_detected=True)
        conflict = resolve_adapter(**common, installation_conflict=True)
        self.assertFalse(store["install_allowed"])
        self.assertFalse(conflict["install_allowed"])
        self.assertIn("UNITY_R46_INSTALLATION_CONFLICT", conflict["reason_codes"])

    def test_boolean_inputs_are_strict(self):
        with self.assertRaises(ValueError):
            self.resolve(owner_receipt_verified="true")

    def test_report_is_deterministic_and_json_serializable(self):
        kwargs = dict(
            unity_version="2020.3.12f1", backend="il2cpp", architecture="x64",
            executable_name="Chop Chop.exe",
            owner_receipt_verified=True, resource_inventory_verified=True,
            adapter_payload_verified=True,
        )
        first = resolve_adapter(**kwargs)
        second = resolve_adapter(**kwargs)
        self.assertEqual(first, second)
        self.assertEqual(first["schema"], SCHEMA)
        self.assertEqual(json.loads(json.dumps(first, ensure_ascii=False)), first)

    def test_catalog_does_not_claim_universal_or_native_certification(self):
        report = self.resolve()
        self.assertFalse(report["general_install_supported"])
        self.assertFalse(report["automatic_game_patch_enabled"])
        self.assertFalse(report["native_render_certified"])
        self.assertEqual(report["compile_evidence"]["il2cpp_general_compile_certified"], False)


if __name__ == "__main__":
    unittest.main()
