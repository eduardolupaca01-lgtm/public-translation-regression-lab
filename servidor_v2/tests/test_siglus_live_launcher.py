from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"


class SiglusLiveLauncherStartupTests(unittest.TestCase):
    def test_loader_is_resumed_before_kernel32_lookup_and_injection(self):
        source = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = source[source.index("int wmain("):]
        self.assertIn("CREATE_SUSPENDED", main)
        resume = main.index("ResumeThread(process_info.hThread)")
        inject = main.index("InjectProbeDll(", resume)
        self.assertLess(resume, inject)
        self.assertEqual(main.count("ResumeThread(process_info.hThread)"), 1)

        inject_function = source[
            source.index("bool InjectProbeDll("):
            source.index("std::wstring SelfDirectory()")
        ]
        self.assertIn("WaitForRemoteModule", inject_function)
        self.assertIn("15000, module_error", inject_function)
        self.assertIn("SIGLUS_LIVE_KERNEL32_NOT_FOUND_AFTER_WAIT", inject_function)
        self.assertIn("GetModuleHandleExW", inject_function)
        self.assertIn("remote_owner + load_library_rva", inject_function)
        self.assertNotIn('L"SIGLUS_LIVE_KERNEL32_NOT_FOUND\\n"', inject_function)

    def test_server_timeout_covers_bounded_native_startup(self):
        source = (ROOT / "cmd" / "servidor" / "siglus_live.go").read_text(encoding="utf-8")
        self.assertIn("time.NewTimer(55 * time.Second)", source)
        self.assertIn("SIGLUS_LIVE_ORIGINAL_THREAD_RESUME_FAILED", source)
        self.assertIn("SIGLUS_LIVE_LOADLIBRARY_OWNER_NOT_IN_TARGET", source)

    def test_native_module_wait_regression_is_registered(self):
        cmake = (NATIVE / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("module_wait_test.cpp", cmake)
        self.assertIn("siglus-live-module-wait-test", cmake)


if __name__ == "__main__":
    unittest.main()
