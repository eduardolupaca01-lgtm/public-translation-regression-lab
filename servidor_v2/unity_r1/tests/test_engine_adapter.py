import tempfile
import unittest
from pathlib import Path

from unity_r1.engine_adapter import UnityR1EngineAdapter
from unity_r1.tests.test_probe import make_pe
from unity_r1.server_adapter import SharedOpusAdapter


class LocalOpus:
    engine_id = "opus-local"
    is_local = True
    model_id = "r1-test-model"
    def translate(self, language, text): return text + " translated"
    def validate_translation(self, language, source, translated): return translated != source


class EngineAdapterTests(unittest.TestCase):
    def test_adapter_identifies_as_unity_r1_and_detects_game(self):
        adapter = UnityR1EngineAdapter()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Demo.exe"
            make_pe(exe)
            data = root / "Demo_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            report = adapter.detect(exe)
        self.assertEqual(adapter.engine_id, "unity")
        self.assertEqual(adapter.adapter_generation, "R1")
        self.assertEqual(report["unity_version"], "2022.3.17f1")

    def test_adapter_requires_server_local_opus_contract(self):
        adapter = UnityR1EngineAdapter()
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "SERVER_LOCAL_OPUS"):
                adapter.create_session(Path(td)/"missing.exe", Path(td)/"cache.sqlite3", object(), "m")

    def test_adapter_selects_native_plugin_by_runtime_and_architecture(self):
        adapter = UnityR1EngineAdapter()
        self.assertEqual(adapter.plugin_variant({"platform": "windows", "backend": "mono", "architecture": "x86", "loaders": []}), "mono")
        self.assertEqual(adapter.plugin_filename({"platform": "windows", "backend": "mono", "architecture": "x64", "loaders": []}), "UnityR1.Mono.dll")
        self.assertEqual(adapter.plugin_variant({"platform": "linux", "backend": "il2cpp", "architecture": "x64", "loaders": [{"id": "bepinex", "version": "6.0.0-be.793"}]}), "il2cpp")
        self.assertEqual(adapter.plugin_filename({"platform": "windows", "backend": "il2cpp", "architecture": "x64", "loaders": [{"id": "bepinex", "version": "6.0.0-be.793"}]}), "UnityR1.IL2CPP.dll")
        self.assertIsNone(adapter.plugin_variant({"platform": "macos", "backend": "il2cpp", "architecture": "x64", "loaders": [{"id": "bepinex", "version": "6.0.0-be.793"}]}))
        self.assertIsNone(adapter.plugin_variant({"platform": "windows", "backend": "il2cpp", "architecture": "x64", "loaders": []}))

    def test_adapter_can_diagnose_pre_session_error(self):
        adapter = UnityR1EngineAdapter()
        value = adapter.diagnose(ValueError("UNITY_R1_PLUGIN_HASH_MISMATCH"), phase="installation")
        self.assertEqual(value["code"], "UNITY_R1_PLUGIN_HASH_MISMATCH")
        self.assertEqual(value["phase"], "instalación")

    def test_adapter_returns_compatibility_report_without_session(self):
        adapter = UnityR1EngineAdapter()
        report = {
            "platform": "windows", "unity_version": "2022.3.17f1", "version_confidence": "exact",
            "backend": "mono", "architecture": "x64", "loaders": [], "executable_sha256": "a" * 64,
        }
        value = adapter.compatibility_report(report)
        self.assertEqual(value["schema"], "unity-r1-compatibility-report-v1")
        self.assertEqual(value["selected_plugin"]["filename"], "UnityR1.Mono.dll")

    def test_diagnostics_are_scoped_to_unity_r1(self):
        adapter = UnityR1EngineAdapter()
        self.assertEqual(adapter.protocol_version, "1")


    def test_adapter_creates_session_with_the_worker_copy_confirmation_contract(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "Demo.exe"
            make_pe(exe)
            data = root / "Demo_Data"
            (data / "Managed").mkdir(parents=True)
            (data / "Managed" / "UnityEngine.dll").write_bytes(b"mono")
            adapter = UnityR1EngineAdapter()
            session = adapter.create_session(
                exe,
                root / "cache.sqlite3",
                SharedOpusAdapter(LocalOpus()),
                "r1-test-model",
                selected_copy_confirmed=True,
            )
            try:
                self.assertTrue(session.selected_copy_confirmed)
                self.assertEqual(session.report["backend"], "mono")
            finally:
                session.close()

if __name__ == "__main__":
    unittest.main()
