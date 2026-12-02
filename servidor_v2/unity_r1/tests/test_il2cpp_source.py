import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Il2CppAdapterSourceTests(unittest.TestCase):
    def test_bepinex6_plugin_uses_server_session_and_unity_main_thread_runner(self):
        source = (ROOT / "adapter" / "il2cpp" / "UnityR1Il2CppBootstrap.cs").read_text(encoding="utf-8")
        self.assertIn("BepInEx.Unity.IL2CPP", source)
        self.assertIn("BasePlugin", source)
        self.assertIn("public override void Load()", source)
        self.assertIn("AddComponent<UnityR1Il2CppRunner>()", source)
        self.assertIn("public void Update()", source)
        self.assertIn("IA_UNITY_R1_PORT", source)
        self.assertIn("IA_UNITY_R1_TOKEN", source)
        self.assertIn("presenter.Pump()", source)
        self.assertNotIn("UnityWebRequest", source)

    def test_project_pins_bepinex6_and_il2cpp_reference_libraries(self):
        project = (ROOT / "adapter" / "il2cpp" / "UnityR1Il2Cpp.csproj").read_text(encoding="utf-8")
        self.assertIn("BepInEx.Unity.IL2CPP", project)
        self.assertIn("6.0.0-be.793", project)
        self.assertIn("Il2CppInterop.ReferenceLibs", project)
        self.assertIn("net6.0", project)


if __name__ == "__main__":
    unittest.main()
