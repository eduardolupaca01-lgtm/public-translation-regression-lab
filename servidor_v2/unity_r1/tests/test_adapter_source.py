import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NativeAdapterSourceTests(unittest.TestCase):
    def test_mono_bootstrap_uses_server_session_and_main_thread_pump(self):
        source = (ROOT / "adapter" / "mono" / "UnityR1MonoBootstrap.cs").read_text(encoding="utf-8")
        self.assertIn("IA_UNITY_R1_PORT", source)
        self.assertIn("IA_UNITY_R1_TOKEN", source)
        self.assertIn("presenter.Pump()", source)
        self.assertIn('PatchTextType("UnityEngine.UI.Text")', source)
        self.assertIn('PatchTextType("TMPro.TMP_Text")', source)
        self.assertIn('PatchTextType("UnityEngine.TextMesh")', source)
        self.assertIn('PatchTextType("UILabel")', source)
        self.assertIn('PatchTextType("UnityEngine.UIElements.TextElement")', source)
        self.assertIn("PatchStringSetTextMethods", source)
        self.assertIn("PatchImGuiMethods", source)
        self.assertIn("UnityR1SurfaceFactory.Create", source)
        self.assertNotIn("using UnityEngine.UI;", source)

    def test_reflection_surface_excludes_editable_fields_and_checks_layout(self):
        source = (ROOT / "adapter" / "UnityR1ReflectionSurface.cs").read_text(encoding="utf-8")
        self.assertIn("UnityEngine.UI.InputField", source)
        self.assertIn("TMPro.TMP_InputField", source)
        self.assertIn("preferredWidth", source)
        self.assertIn("preferredHeight", source)

    def test_ui_toolkit_adapter_measures_text_and_excludes_text_fields(self):
        source = (ROOT / "adapter" / "UnityR1UiToolkitSurface.cs").read_text(encoding="utf-8")
        self.assertIn("MeasureTextSize", source)
        self.assertIn("TextInputBaseField", source)
        self.assertIn("worldBound", source)

    def test_ngui_adapter_uses_printed_size_and_excludes_uiinput(self):
        source = (ROOT / "adapter" / "UnityR1NGuISurface.cs").read_text(encoding="utf-8")
        self.assertIn("printedSize", source)
        self.assertIn("UIInput", source)
        self.assertIn("originalWidth", source)
        self.assertIn("originalHeight", source)

    def test_textmesh_adapter_preserves_existing_geometry(self):
        source = (ROOT / "adapter" / "UnityR1TextMeshSurface.cs").read_text(encoding="utf-8")
        self.assertIn("UnityEngine.Renderer", source)
        self.assertIn("originalWidth", source)
        self.assertIn("originalHeight", source)
        self.assertIn("SetText(original)", source)

    def test_imgui_hooks_only_target_display_labels_and_keep_gui_content(self):
        source = (ROOT / "adapter" / "UnityR1ImGuiHooks.cs").read_text(encoding="utf-8")
        self.assertIn("BeforeLabel", source)
        self.assertIn("UnityEngine.GUIContent", source)
        self.assertIn("CloneContent", source)
        self.assertNotIn("TextField", source)
        self.assertIn("TryResolve", source)

    def test_loopback_client_uses_prepared_only_lookup(self):
        source = (ROOT / "adapter" / "LoopbackPreparedStore.cs").read_text(encoding="utf-8")
        self.assertIn("/v1/prepared-lookup", source)
        self.assertIn("127.0.0.1", source)
        self.assertNotIn("/translate", source)
        self.assertNotIn("/v1/request", source)
        service = (ROOT / "prepared_service.py").read_text(encoding="utf-8")
        self.assertNotIn("enqueue_runtime_text", service)

    def test_native_presenter_has_async_queue_and_bounded_retry(self):
        source = (ROOT / "adapter" / "UnityR1PreparedText.cs").read_text(encoding="utf-8")
        self.assertIn("ThreadPool.QueueUserWorkItem", source)
        self.assertIn("public void Pump()", source)
        self.assertIn("pendingKeys.Count >= MaxPendingRequests", source)
        self.assertIn("MaxPerPump = 32", source)
        self.assertIn("MaxPendingRequests = 64", source)
        self.assertEqual(source.count("private const int MaxPerPump = 32;"), 1)
        self.assertIn("retryAfterFrame", source)
        self.assertIn("RetryDelayFrames = 120", source)
        self.assertIn("MaxRetryAttempts = 20", source)
        self.assertIn("ProcessDueRetries()", source)
        self.assertIn("ScheduleRetry(", source)
        self.assertNotIn("Translate(", source)


    def test_late_loaded_text_surfaces_continue_to_be_probed(self):
        mono = (Path(__file__).resolve().parents[1] / "adapter" / "mono" / "UnityR1MonoBootstrap.cs").read_text(encoding="utf-8")
        il2cpp = (Path(__file__).resolve().parents[1] / "adapter" / "il2cpp" / "UnityR1Il2CppBootstrap.cs").read_text(encoding="utf-8")
        self.assertIn("patchedTypeNames.Count < 6", mono)
        self.assertIn("patchedTypeNames.Count < 6", il2cpp)

if __name__ == "__main__": unittest.main()
