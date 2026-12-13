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

    def test_hook_falls_back_to_dialogue_without_waiting_for_opus(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("role == ia::siglus_live::TextRole::unknown", hook)
        self.assertIn("unclassified_add_msg_callsite_treated_as_dialogue", hook)
        self.assertIn("g_live.Submit(event.sequence, role, event.text, event.length);", hook)
        self.assertNotIn("WaitForFirstDialogueTranslation", hook)
        self.assertNotIn("first_dialogue_wait_started", hook)
        capture = hook[hook.index("void __fastcall CaptureAddMsg"):
                       hook.index("void __fastcall CaptureTextRender")]
        self.assertNotIn("Sleep(", capture)
        self.assertIn("capture_string_unreadable", hook)

    def test_f10_expands_a_live_diagnostics_panel_without_hiding_indicator(self):
        countdown = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        self.assertIn("EnumWindows", countdown)
        self.assertIn("bounds.right", countdown)
        self.assertIn("VK_F10", countdown)
        self.assertIn("ToggleStatusOverlayPanel()", countdown)
        self.assertIn("FormatStatusOverlayText", countdown)
        self.assertIn("Capturados:", countdown)
        self.assertIn("Mostrados:", countdown)
        self.assertIn("Pendientes:", countdown)
        self.assertIn("Errores:", countdown)
        self.assertIn("Otros:", countdown)
        self.assertIn("std::uint32_t unclassified", countdown)
        self.assertIn("g_unknown_role_count", (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8"))
        self.assertIn("WS_EX_NOACTIVATE", countdown)
        self.assertIn("IA Traductora | F10", countdown)
        self.assertNotIn("IA Traductora: %lu s | F10", countdown)
        self.assertNotIn("state.visible = !state.visible", countdown)

    def test_high_level_ui_text_renderer_hook_is_registered(self):
        signature = (NATIVE / "signature.h").read_text(encoding="utf-8")
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        layout = (NATIVE / "text_object_layout.h").read_text(encoding="utf-8")
        self.assertIn("FindTextRender", signature)
        self.assertIn("8b 5f 28", signature)
        self.assertIn("render-context object whose +0x44", signature)
        self.assertIn("kTextRenderContextStringPointerOffset = 0x44", layout)
        self.assertIn("TextRenderStringSlot(context)", hook)
        self.assertIn("ReadTextObjectString(context", hook)
        self.assertIn("WriteTextObjectString(string_slot", hook)
        self.assertNotIn("ReadTextObjectString(self", hook)
        self.assertIn("CaptureTextRender", hook)
        self.assertIn("void(__thiscall*)", hook)
        self.assertIn("TextRole::ui", hook)
        self.assertIn("if (TailMatches(range, call_offset, backlog)) return TextRole::backlog;", signature)
        self.assertIn("InterlockedIncrement(&rejected_)", bridge)
        self.assertIn('case TextRole::ui: return "ui";', signature)
        self.assertIn("TryGetForRender", hook)
        self.assertIn("IsKnownTranslation", hook)
        self.assertIn("ReadTextObjectString", hook)
        self.assertIn("WriteTextObjectString", hook)
        self.assertIn("g_text_render_hook_installed", hook)
        self.assertIn("CaptureTextOutW", hook)
        self.assertIn("CaptureTextOutA", hook)
        self.assertIn("CaptureExtTextOutW", hook)
        self.assertIn("CaptureExtTextOutA", hook)
        self.assertIn("CaptureDrawTextW", hook)
        self.assertIn("CaptureDrawTextA", hook)
        self.assertIn("CaptureDrawTextExW", hook)
        self.assertIn("CaptureDrawTextExA", hook)
        self.assertIn("CaptureTabbedTextOutW", hook)
        self.assertIn("CaptureTabbedTextOutA", hook)
        self.assertIn("InstallGdiTextHooks();", hook)
        self.assertIn('GetProcAddress(module, name)', hook)
        self.assertIn('InstallGdiExport(user, "DrawTextW"', hook)
        self.assertIn('InstallGdiExport(user, "DrawTextExW"', hook)
        self.assertIn('InstallGdiExport(gdi, "TextOutW"', hook)
        self.assertIn('InstallGdiExport(gdi, "ExtTextOutW"', hook)
        self.assertIn("g_gdi_text_hook_installed", hook)
        self.assertIn("ETO_GLYPH_INDEX", hook)
        self.assertIn("ETO_PDY", hook)
        self.assertIn("GetTextExtentExPointW", hook)
        self.assertIn("advances[index] = cumulative[index] - previous", hook)
        self.assertIn("RecordGdiTextDisplayed", hook)
        self.assertIn("g_ui_api_calls", hook)
        self.assertIn("llamadas:", panel)
        self.assertIn("gdi_text_hook_installed", hook)
        self.assertIn("this+0x28 field is glyph stride", hook)
        self.assertNotIn("reinterpret_cast<std::uint8_t*>(object) + 0x28", hook)
        self.assertIn("bool TryGetForRender", bridge)
        self.assertIn("bool MarkRendered", bridge)
        self.assertIn("translated_values_", bridge)
        self.assertIn("Activo + UI", panel)
        self.assertIn("SetStatusOverlayUiCounters", panel)
        self.assertIn("UI: ", panel)
        self.assertIn("g_ui_captured", hook)
        self.assertIn("g_ui_displayed", hook)
        self.assertIn("QueueCapture(event)", hook)
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")
        self.assertIn("kLiveQueueCapacity = 2048", bridge)
        self.assertIn("queue_.push_back({static_cast<DWORD>(sequence), key});", bridge)
        self.assertNotIn("priority", bridge.lower())
        self.assertIn("RecordSelectionSourceSeen", hook)
        self.assertIn("RecordSelectionTranslationDisplayed", hook)
        self.assertNotIn("TryFixedChoiceTranslation", hook)

    def test_punctuation_and_control_only_messages_bypass_opus_wait(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        bridge = (NATIVE / "pipe_bridge.h").read_text(encoding="utf-8")
        countdown = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        text_filter = (NATIVE / "text_filter.h").read_text(encoding="utf-8")
        self.assertIn("HasTranslatableText(event.text, event.length)", hook)
        self.assertIn("if (translatable && !translated_ready)", hook)
        self.assertIn("bool IsPending(", bridge)
        self.assertIn("if (!is_pending(event.text, event.length)) return false;", countdown)
        self.assertNotIn("WaitForFirstDialogueTranslation", countdown)
        self.assertNotIn("WaitForFirstDialogueTranslation", hook)
        self.assertIn("IsTranslatableCodepoint", text_filter)

    def test_uncached_messages_never_block_the_game_thread(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        capture = hook[hook.index("void __fastcall CaptureAddMsg"):
                       hook.index("void __fastcall CaptureTextRender")]
        self.assertIn("if (translatable && !translated_ready)", capture)
        self.assertIn("g_live.Submit(event.sequence, role, event.text, event.length);", capture)
        self.assertNotIn("WaitForLiveTranslation", capture)
        self.assertNotIn("WaitForFirstDialogueTranslation", capture)
        self.assertNotIn("Sleep(", capture)

    def test_quoted_prose_is_not_filtered_as_punctuation(self):
        test = (NATIVE / "text_filter_test.cpp").read_text(encoding="utf-8")
        self.assertIn('HasTranslatableText(L"\\"texto\\"", 7)', test)
        self.assertIn("quoted_prose_remains_translatable", test)
        self.assertIn("Use something she likes", test)
        self.assertIn("Use something she dislikes", test)
        self.assertIn("worker_rejection_does_not_hold_game_thread", (NATIVE / "panel_test.cpp").read_text(encoding="utf-8"))
        self.assertIn("pending_translation_is_still_used", (NATIVE / "panel_test.cpp").read_text(encoding="utf-8"))

    def test_game_font_is_loaded_privately_before_worker_start(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("AddFontResourceExW", hook)
        self.assertIn("dat\\\\KosugiMaru-Regular-RSP.ttf", hook)
        self.assertLess(hook.index("RegisterPrivateGameFont();"), hook.index("g_live.Start()"))

    def test_native_module_wait_and_panel_regressions_are_registered(self):
        cmake = (NATIVE / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("module_wait_test.cpp", cmake)
        self.assertIn("siglus-live-module-wait-test", cmake)
        self.assertIn("panel_test.cpp", cmake)
        self.assertIn("siglus-live-panel-test", cmake)
        self.assertIn("text_filter_test.cpp", cmake)
        self.assertIn("siglus-live-text-filter-test", cmake)
        self.assertIn("translation_wait_test.cpp", cmake)
        self.assertIn("siglus-live-translation-wait-test", cmake)
        self.assertIn("text_object_layout_test.cpp", cmake)
        self.assertIn("siglus-live-text-object-layout-test", cmake)


if __name__ == "__main__":
    unittest.main()
