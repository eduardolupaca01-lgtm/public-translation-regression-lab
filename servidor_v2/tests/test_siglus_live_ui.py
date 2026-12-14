from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"


class SiglusLiveUiTests(unittest.TestCase):
    def test_selbtn_options_are_captured_and_replaced_in_the_original_draw_path(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        filter_header = (NATIVE / "text_filter.h").read_text(encoding="utf-8")
        self.assertIn('L"use something she likes"', filter_header)
        self.assertIn('L"use something she dislikes"', filter_header)
        self.assertIn("SelbtnSourceIndex", hook)
        self.assertIn("RecordSelectionSourceSeen(event.text, event.length)", hook)
        self.assertIn("RecordSelectionTranslationDisplayed(event.text, event.length)", hook)
        self.assertIn("CaptureD3DXDrawTextW", hook)
        self.assertIn("CaptureD3DXDrawTextA", hook)
        self.assertIn("CaptureD3DXPreloadTextW", hook)
        self.assertIn("CaptureD3DXPreloadTextA", hook)
        self.assertIn("CaptureGdiText", hook)
        self.assertIn("CaptureScriptStringAnalyse", hook)
        self.assertIn("CaptureScriptStringOut", hook)
        self.assertIn("CaptureScriptStringFree", hook)
        self.assertIn("InstallUniscribeTextHooks", hook)
        self.assertIn("ScriptStringAnalyse", hook)
        self.assertIn("ScriptStringOut", hook)
        self.assertIn("g_live.TryGetForRender", hook)
        self.assertIn("g_live.Submit(event.sequence, ia::siglus_live::TextRole::ui", hook)
        self.assertIn("WriteTextObjectString(string_slot, previous)", hook)

    def test_selbtn_detection_counts_addmsg_and_text_render_before_cache_fast_paths(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        add_start = hook.index("void __fastcall CaptureAddMsg(")
        add_end = hook.index("void __fastcall CaptureTextRender(", add_start)
        add_msg = hook[add_start:add_end]
        self.assertIn("RecordSelectionSourceSeen(event.text, event.length);", add_msg)
        self.assertIn("RecordSelectionTranslationDisplayed(event.text, event.length);", add_msg)

        render_end = hook.index("std::size_t BoundedWideLength(", add_end)
        text_render = hook[add_end:render_end]
        self.assertLess(
            text_render.index("RecordSelectionSourceSeen(event.text, event.length);"),
            text_render.index("g_live.IsKnownTranslation(event.text, event.length)"),
        )

    def test_d3dx_draw_hooks_replace_rendered_text_without_changing_choice_indices(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("kD3DXFontDrawTextASlot = 14", hook)
        self.assertIn("kD3DXFontDrawTextWSlot = 15", hook)
        self.assertIn("g_d3dx_draw_text_w_original(self, sprite, translated.c_str()", hook)
        self.assertIn("g_d3dx_draw_text_a_original(self, sprite, ansi.c_str()", hook)
        self.assertIn("CaptureD3DXDrawTextW", hook)
        self.assertNotIn("Scene*.pck", hook)

    def test_f10_reports_live_selbtn_counts_and_not_pck_patch_counts(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        self.assertIn("SetStatusOverlayD3DXCounters", hook)
        self.assertIn("SELBTN LIVE:", panel)
        self.assertNotIn("SELBTN PCK:", panel)
        self.assertNotIn("LoadPckPatchCounters", hook)

    def test_get_character_placement_hooks_capture_full_strings_before_glyph_rendering(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("GetCharacterPlacementWFunction", hook)
        self.assertIn("GetCharacterPlacementAFunction", hook)
        self.assertIn("CaptureGetCharacterPlacementW", hook)
        self.assertIn("CaptureGetCharacterPlacementA", hook)
        self.assertIn('InstallGdiExport(gdi, "GetCharacterPlacementW"', hook)
        self.assertIn('InstallGdiExport(gdi, "GetCharacterPlacementA"', hook)
        self.assertIn("CaptureGdiText(text, length, true, translated)", hook)
        self.assertIn("translated.size() <= length", hook)
        self.assertIn("GcpWideBuffersFit(results, translated.size())", hook)
        self.assertIn("GcpAnsiBuffersFit(results, ansi.size())", hook)
        self.assertIn("snapshot.nGlyphs", hook)
        self.assertIn("AnsiToWideText(text, static_cast<std::size_t>(count), wide)", hook)
        self.assertIn("WideToAnsiText(translated, ansi)", hook)
        self.assertIn("RecordGdiTextDisplayed(text, length)", hook)
        self.assertIn("g_gcp_calls", hook)

    def test_f10_reports_gcp_hook_state_and_call_count(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        self.assertIn("g_gcp_text_hook_installed", hook)
        self.assertIn("GetCharacterPlacementW", hook)
        self.assertIn("GetCharacterPlacementA", hook)
        self.assertIn("GCP: llamadas", panel)
        self.assertIn("Activo + UI/GCP/USP10", panel)

    def test_uniscribe_hooks_translate_full_text_before_script_shaping(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("HRESULT WINAPI CaptureScriptStringAnalyse(")
        end = hook.index("HRESULT WINAPI CaptureScriptStringOut(", start)
        analyse = hook[start:end]
        self.assertIn("CaptureGdiText(text, length, true, translated)", analyse)
        self.assertIn("g_script_string_analyse_original(", analyse)
        self.assertIn("translated.c_str()", analyse)
        self.assertIn("g_uniscribe_events.insert_or_assign(key", analyse)

        start = hook.index("HRESULT WINAPI CaptureScriptStringOut(")
        end = hook.index("HRESULT WINAPI CaptureScriptStringFree(", start)
        draw = hook[start:end]
        self.assertIn("g_script_string_out_original(", draw)
        self.assertIn("RecordGdiTextDisplayed(source.c_str(), source.size())", draw)

    def test_dialogue_hook_remains_live_and_nonblocking(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("void __fastcall CaptureAddMsg(")
        end = hook.index("void __fastcall CaptureTextRender(", start)
        add_msg = hook[start:end]
        self.assertIn("g_live.Submit(event.sequence, role, event.text, event.length);", add_msg)
        self.assertNotIn("WaitForLiveTranslation", add_msg)
        self.assertNotIn("Sleep(", add_msg)


if __name__ == "__main__":
    unittest.main()
