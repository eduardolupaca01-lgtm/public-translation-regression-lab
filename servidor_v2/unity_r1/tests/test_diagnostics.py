import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unity_r1.diagnostics import ERRORS, build_compatibility_report, build_session_diagnostics, diagnose_error
import subprocess
import re
from unity_r1.profiles import evaluate_profile


def report(platform="windows",backend="mono",architecture="x64",loaders=None,root=None):
    return {"platform":platform,"unity_version":"2022.3.17f1","version_confidence":"exact","backend":backend,"architecture":architecture,"loaders":[] if loaders is None else loaders,"executable_sha256":"a"*64,"game_root":None if root is None else str(root)}


class DiagnosticsTests(unittest.TestCase):
    def test_specific_error_is_explained(self):
        value=diagnose_error(ValueError("UNITY_R1_IL2CPP_CORE_ASSEMBLY_MISSING"),report=report(backend="il2cpp"),phase="installation")
        self.assertEqual(value["code"],"UNITY_R1_IL2CPP_CORE_ASSEMBLY_MISSING")
        self.assertIn("BepInEx.Core.dll",value["title"])
        self.assertEqual(value["phase"],"instalación")

    def test_only_safe_relative_target_is_reported(self):
        value=diagnose_error(ValueError("UNITY_R1_INSTALL_TARGET_EXISTS:BepInEx/plugins/R1.dll"))
        self.assertEqual(value["affected_path"],"BepInEx/plugins/R1.dll")
        unsafe=diagnose_error(ValueError("UNITY_R1_INSTALL_TARGET_EXISTS:../../outside.dll"))
        self.assertNotIn("affected_path",unsafe)

    def test_unknown_error_does_not_leak_exception_text(self):
        value=diagnose_error(RuntimeError("secret-token-abc123"))
        self.assertEqual(value["code"],"UNITY_R1_UNCLASSIFIED_ERROR")
        self.assertNotIn("secret-token-abc123",str(value))

    def test_mono_report_shows_plugin_loader_strategy_and_ui_coverage(self):
        detected=report()
        value=build_compatibility_report(detected,evaluate_profile(detected,set()))
        self.assertEqual(value["state"],"pilot-eligible")
        self.assertEqual(value["selected_plugin"]["filename"],"UnityR1.Mono.dll")
        self.assertEqual(value["loader_preflight"]["status"],"installer-will-provide")
        self.assertFalse(value["certification"]["certified"])
        self.assertEqual(len(value["ui_surfaces"]),6)
        self.assertTrue(all(x["real_game_validation"]=="pending-user-test" for x in value["ui_surfaces"]))

    def test_il2cpp_preflight_checks_existing_loader(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); core=root/"BepInEx"/"core"; core.mkdir(parents=True)
            (core/"BepInEx.Unity.IL2CPP.dll").write_bytes(b"runtime")
            (core/"BepInEx.Core.dll").write_bytes(b"core")
            (root/"BepInEx"/"LogOutput.log").write_text("BepInEx 6.0.0-be.793",encoding="utf-8")
            (root/"winhttp.dll").write_bytes(b"doorstop")
            detected=report(backend="il2cpp",loaders=[{"id":"bepinex","version":"6.0.0-be.793"}],root=root)
            value=build_compatibility_report(detected,evaluate_profile(detected,set()))
            self.assertEqual(value["loader_preflight"]["status"],"verified")
            self.assertEqual(value["selected_plugin"]["filename"],"UnityR1.IL2CPP.dll")

    def test_missing_il2cpp_core_blocks_installation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); core=root/"BepInEx"/"core"; core.mkdir(parents=True)
            (core/"BepInEx.Unity.IL2CPP.dll").write_bytes(b"runtime")
            (root/"BepInEx"/"LogOutput.log").write_text("BepInEx 6.0.0-be.793",encoding="utf-8")
            (root/"winhttp.dll").write_bytes(b"doorstop")
            detected=report(backend="il2cpp",loaders=[{"id":"bepinex","version":"6.0.0-be.793"}],root=root)
            value=build_compatibility_report(detected,evaluate_profile(detected,set()))
            self.assertEqual(value["state"],"installation-blocked")
            self.assertIn("BepInEx/core/BepInEx.Core.dll",value["loader_preflight"]["missing_files"])

    def test_unsupported_combination_is_not_installable(self):
        detected=report(platform="macos",backend="il2cpp",architecture="arm64")
        value=build_compatibility_report(detected,evaluate_profile(detected,set()))
        self.assertEqual(value["state"],"detected-not-supported")
        self.assertIsNone(value["selected_plugin"]["filename"])


    def test_error_catalog_covers_all_failure_codes_emitted_by_engine_modules(self):
        root=Path(__file__).resolve().parents[1]
        emitted=set()
        for source in root.glob("*.py"):
            if source.name == "diagnostics.py":
                continue
            emitted.update(re.findall(r"(UNITY_R1_[A-Z0-9_]+)",source.read_text(encoding="utf-8")))
        # These are environment-variable names, not diagnostic error codes.
        emitted.discard("UNITY_R1_PORT")
        emitted.discard("UNITY_R1_TOKEN")
        self.assertGreaterEqual(len(emitted),85)
        self.assertEqual(emitted-set(ERRORS),set())
        for code in sorted(emitted):
            value=diagnose_error(ValueError(code))
            self.assertEqual(value["code"],code)
            self.assertNotEqual(value["title"],"Se produjo un error que necesita revisión")

    def test_subprocess_timeout_is_retryable_and_does_not_leak_command(self):
        value=diagnose_error(subprocess.TimeoutExpired("secret-command",1),phase="launch")
        self.assertEqual(value["code"],"UNITY_R1_OPERATION_TIMEOUT")
        self.assertTrue(value["retryable"])
        self.assertNotIn("secret-command",str(value))

    def test_compatibility_report_explains_unlisted_combinations_and_version_policy(self):
        detected=report(platform="macos",backend="il2cpp",architecture="arm64")
        value=build_compatibility_report(detected,evaluate_profile(detected,set()))
        self.assertEqual(value["state"],"detected-not-supported")
        self.assertEqual(value["unity_version_policy"]["detection"],"all-identifiable-versions")
        self.assertIsNone(value["unity_version_policy"]["version_whitelist"])
        self.assertTrue(value["unsupported_policy"]["rule"].startswith("Cualquier combinación"))
        self.assertTrue(any(x["id"]=="windows-mono-x64" for x in value["support_matrix"]))
        self.assertTrue(all(x["certified"] is False for x in value["support_matrix"]))

    def test_session_report_combines_error_and_compatibility(self):
        detected=report(); profile=evaluate_profile(detected,set())
        session=SimpleNamespace(report=detected,profile=profile,inventory_report=None,installation_report=None,preparation=None,service=None,closed=False,pilot_confirmed=False,pilot_copy_confirmed=False,last_diagnostic=diagnose_error(ValueError("UNITY_R1_PLUGIN_HASH_MISMATCH"),phase="installation"))
        value=build_session_diagnostics(session)
        self.assertEqual(value["status"],"attention-required")
        self.assertEqual(value["diagnostic"]["code"],"UNITY_R1_PLUGIN_HASH_MISMATCH")
        self.assertEqual(value["compatibility"]["selected_plugin"]["filename"],"UnityR1.Mono.dll")
        self.assertNotIn("token",value["service"])


    def test_session_diagnostics_uses_selected_copy_confirmation_contract(self):
        detected = report()
        profile = evaluate_profile(detected, set())
        session = SimpleNamespace(
            report=detected,
            profile=profile,
            inventory_report=None,
            installation_report=None,
            preparation=None,
            service=None,
            closed=False,
            selected_copy_confirmed=True,
            last_diagnostic=None,
            last_restore_report=None,
        )
        value = build_session_diagnostics(session)
        self.assertEqual(value["status"], "ready-to-install")

if __name__ == "__main__":
    unittest.main()
