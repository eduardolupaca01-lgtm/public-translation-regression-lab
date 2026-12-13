from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "cmd" / "servidor" / "ui_siglus_windows.go"
INSTALL = ROOT / "cmd" / "servidor" / "siglus_live_install.go"
PREPARE = ROOT / "cmd" / "servidor" / "siglus_live_prepare.go"
SIGLUS = ROOT / "cmd" / "servidor" / "siglus.go"
NATIVE = ROOT / "siglus_live"


class SiglusLiveInstallUiTests(unittest.TestCase):
    def test_installation_writes_progress_stages_before_completion(self):
        source = UI.read_text(encoding="utf-8")
        install = INSTALL.read_text(encoding="utf-8")
        self.assertIn("siglusInstallLiveWithProgress", source)
        self.assertIn("Verificando SiglusEngine.exe", install)
        self.assertIn("Preparando runtime OPUS", install)
        self.assertIn("Copiando launcher, hook y licencia", install)
        self.assertIn("Verificando archivos instalados", install)
        for marker in (
            "[IA_SIGLUS_INSTALACION_INICIADA]",
            "[IA_SIGLUS_PAQUETE]",
            "[IA_SIGLUS_LIVE_INSTALANDO]",
            "[IA_SIGLUS_INSTALACION_LISTA]",
        ):
            self.assertIn(marker, source)

    def test_status_does_not_claim_runtime_hook_is_verified_before_launch(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn("[IA_SIGLUS_STATUS_FILES_OK]", source)
        self.assertIn("El hook y OPUS se confirman al iniciar SIGLUS IA.exe.", source)
        self.assertNotIn("[IA_SIGLUS_STATUS_OK] Instalación, launcher, hook y memoria local verificados.", source)

    def test_install_only_and_launch_time_prewarms_scene_text(self):
        source = UI.read_text(encoding="utf-8")
        start = source.index("func iaStartSiglus(")
        end = source.index("\nfunc iaSiglusFinish(", start)
        install_action = source[start:end]
        self.assertIn("siglusInstallLiveWithProgress(game, pkg", install_action)
        self.assertIn("[IA_SIGLUS_INSTALACION_LISTA]", install_action)
        self.assertNotIn("siglusWarmLiveCache(game, pkg", install_action)
        self.assertIn("Las opciones se prepararán y validarán antes de iniciar el motor al abrir SIGLUS IA.exe.", install_action)

        launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        main = launcher[launcher.index("int wmain("):]
        self.assertIn("RunSiglusPrelaunch(", main)
        self.assertLess(main.index("RunSiglusPrelaunch("), main.index("CreateProcessW("))
        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", main)

        worker = (ROOT / "worker" / "IATraductora.py").read_text(encoding="utf-8")
        runtime = (ROOT / "worker" / "siglus_live_runtime.py").read_text(encoding="utf-8")
        preparation = (ROOT / "worker" / "siglus_live_preparation.py").read_text(encoding="utf-8")
        protocol = (ROOT / "worker" / "siglus_live_protocol.py").read_text(encoding="utf-8")
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")

        self.assertIn('ui_seed_texts=tuple(_SIGLUS_FIXED_EN_UI_TRANSLATIONS)', worker)
        self.assertIn('"Use something she likes"', worker)
        self.assertIn('"Use something she dislikes"', worker)
        self.assertIn("prewarm_siglus_scenes(", runtime)
        self.assertIn("def run_siglus_prelaunch(", runtime)
        self.assertIn("only_kinds={3}", runtime)
        self.assertIn("patch_scene_pcks=True", runtime)
        self.assertIn("IA_SIGLUS_PRELAUNCH_SELBTN_SOURCE_NOT_EXTRACTED", runtime)
        self.assertIn("IA_SIGLUS_PRELAUNCH_TYPE3_TRANSLATION_INCOMPLETE", runtime)
        self.assertIn("IA_SIGLUS_PRELAUNCH_OPTIONS_NOT_PATCHED", runtime)
        self.assertIn('name="SIGLUS-Scene-Prewarm"', runtime)
        self.assertIn('["-x", str(scene), str(extract_parent)', preparation)
        self.assertIn('for profile in range(12)', preparation)
        self.assertIn('priority[item["kind"]]', preparation)
        self.assertIn('MAX_SNAPSHOT_ROWS = 200000', protocol)
        self.assertIn('MAX_SNAPSHOT_BYTES = 128 * 1024 * 1024', protocol)
        hook_source = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("D3DXCreateFontA", hook_source)
        self.assertIn("D3DXCreateFontIndirectA", hook_source)
        self.assertIn("CaptureD3DXDrawTextA", hook_source)
        self.assertIn("kD3DXFontDrawTextASlot = 14", hook_source)
        self.assertIn("vtable + kD3DXFontDrawTextASlot", hook_source)
        self.assertIn("D3DXCreateFontW", hook_source)
        self.assertIn("D3DXCreateFontIndirectW", hook_source)
        self.assertIn("CaptureD3DXDrawTextW", hook_source)
        self.assertIn("kD3DXFontDrawTextWSlot = 15", hook_source)
        self.assertIn("vtable + kD3DXFontDrawTextWSlot", hook_source)
        self.assertNotIn("ReadMemory(vtable + 12", hook_source)
        self.assertNotIn("ReadMemory(vtable + 13", hook_source)
        self.assertIn("InstallD3DXFontHooks();", hook_source)
        self.assertIn("kD3DXFontPreloadTextASlot = 12", hook_source)
        self.assertIn("kD3DXFontPreloadTextWSlot = 13", hook_source)
        self.assertIn("CaptureD3DXPreloadTextA", hook_source)
        self.assertIn("CaptureD3DXPreloadTextW", hook_source)
        self.assertIn("TryFixedChoiceTranslation", hook_source)
        self.assertIn("Usa algo que le guste", hook_source)
        self.assertIn("Usa algo que no le guste", hook_source)
        install_thread = hook_source[hook_source.index("DWORD WINAPI InstallThread"):
                                     hook_source.index("} // namespace")]
        self.assertLess(install_thread.index("MH_Initialize()"),
                        install_thread.index("InstallD3DXFontHooks();"))
        self.assertIn("SetStatusOverlayD3DXCounters", hook_source)
        self.assertIn("SetStatusOverlayScenePatchCounters", hook_source)
        self.assertIn("IA_SIGLUS_LIVE_PATCHED_SCENES", hook_source)
        self.assertIn("IA_SIGLUS_LIVE_PATCHED_STRINGS", hook_source)
        self.assertIn("last_snapshot_poll_", bridge)
        self.assertIn("snapshot_size_", bridge)
        self.assertIn("cache_.size() >= 200000", bridge)

        siglus = SIGLUS.read_text(encoding="utf-8")
        mapper = siglus[siglus.index("func siglusTranslateMaps("):
                        siglus.index("\nfunc siglusCountDatFiles(")]
        self.assertIn("case 3:", mapper)
        self.assertIn("opciones y etiquetas de interfaz", mapper)

    def test_first_and_later_dialogue_never_wait_for_opus(self):
        countdown = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        capture = hook[hook.index("void __fastcall CaptureAddMsg"):
                       hook.index("void __fastcall CaptureTextRender")]
        self.assertNotIn("WaitForFirstDialogueTranslation", hook)
        self.assertNotIn("WaitForLiveTranslation", capture)
        self.assertNotIn("IsPending(", capture)
        self.assertNotIn("Sleep(", capture)
        self.assertNotIn("minimum_visible_until", countdown)
        self.assertNotIn("started + 25000", countdown)
        self.assertNotIn("WaitForFirstDialogueTranslation", countdown)

    def test_success_and_partial_preparation_are_reported_separately(self):
        source = UI.read_text(encoding="utf-8")
        self.assertIn('if result == "IA_SIGLUS_LIVE_INSTALLED_PARTIAL" {', source)
        self.assertIn('if result == "IA_SIGLUS_LIVE_INSTALLED" {', source)
        self.assertIn("Instalación completada. La extracción, traducción OPUS y verificación de opciones se ejecutarán antes de iniciar el motor.", source)
        self.assertIn("El adaptador quedó instalado parcialmente. La preparación de opciones se ejecutará al abrir SIGLUS IA.exe", source)


if __name__ == "__main__":
    unittest.main()
