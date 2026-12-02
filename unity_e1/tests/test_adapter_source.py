import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NativeAdapterSourceTests(unittest.TestCase):
    def test_mono_bootstrap_uses_server_session_and_main_thread_pump(self):
        source = (ROOT / "adapter" / "mono" / "UnityE1MonoBootstrap.cs").read_text(encoding="utf-8")
        self.assertIn("IA_UNITY_E1_PORT", source)
        self.assertIn("IA_UNITY_E1_TOKEN", source)
        self.assertIn("presenter.Pump()", source)
        self.assertIn("GetComponentInParent<InputField>()", source)

    def test_loopback_client_uses_only_prepared_lookup(self):
        source = (ROOT / "adapter" / "LoopbackPreparedStore.cs").read_text(encoding="utf-8")
        self.assertIn("/v1/prepared-lookup", source)
        self.assertIn("127.0.0.1", source)
        self.assertNotIn("/translate", source)
        self.assertNotIn("/v1/request", source)

    def test_native_presenter_has_async_queue_and_no_inference_api(self):
        source = (ROOT / "adapter" / "UnityE1PreparedText.cs").read_text(encoding="utf-8")
        self.assertIn("ThreadPool.QueueUserWorkItem", source)
        self.assertIn("public void Pump()", source)
        self.assertNotIn("Translate(", source)


if __name__ == "__main__": unittest.main()
