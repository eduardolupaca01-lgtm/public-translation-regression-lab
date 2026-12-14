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
        self.assertIn("RecordSelectionSourceSeenOnce(event.text, event.length)", hook)
        self.assertIn("RecordSelectionTranslationDisplayedOnce(event.text, event.length)", hook)
        self.assertIn("g_selbtn_seen_once[index]", hook)
        self.assertIn("g_selbtn_displayed_once[index]", hook)
        self.assertIn("CaptureGlyphTextRenderer", hook)
        self.assertIn("FindGlyphTextRenderer", hook)
        self.assertIn("void* context, const void* text, int count", hook)
        self.assertIn("DWORD arg4, DWORD flags, DWORD arg6, DWORD is_wide", hook)
        self.assertIn("self, context, text, count, arg4, flags, arg6, is_wide, arg8", hook)
        self.assertIn("if (g_gdi_hook_depth != 0)", hook)
        self.assertIn("g_glyph_text_renderer_hook_installed", hook)
        self.assertIn("CaptureD3DXDrawTextW", hook)
        self.assertIn("CaptureD3DXDrawTextA", hook)
        self.assertIn("CaptureD3DXPreloadTextW", hook)
        self.assertIn("CaptureD3DXPreloadTextA", hook)
        self.assertIn("CaptureGdiText", hook)
        self.assertIn("g_live.TryGetForRender", hook)
        self.assertIn("WriteTextObjectString(string_slot, previous)", hook)

    def test_selbtn_detection_counts_addmsg_and_text_render_before_cache_fast_paths(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        add_start = hook.index("void __fastcall CaptureAddMsg(")
        add_end = hook.index("void __fastcall CaptureTextRender(", add_start)
        add_msg = hook[add_start:add_end]
        self.assertIn("RecordSelectionSourceSeenOnce(event.text, event.length);", add_msg)
        self.assertIn("RecordSelectionTranslationDisplayedOnce(event.text, event.length);", add_msg)

        render_end = hook.index("std::size_t BoundedWideLength(", add_end)
        text_render = hook[add_end:render_end]
        self.assertLess(
            text_render.index("RecordSelectionSourceSeenOnce(event.text, event.length);"),
            text_render.index("g_live.IsKnownTranslation(event.text, event.length)"),
        )

    def test_rewrite_glyph_renderer_preserves_context_and_reads_real_text_slots(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        signature = (NATIVE / "signature.h").read_text(encoding="utf-8")
        self.assertIn("GlyphTextRendererStackArgs32", signature)
        signature_compact = "".join(signature.split())
        self.assertIn("context;//[ebp+0x08]", signature_compact)
        self.assertIn("text;//[ebp+0x0c]", signature_compact)
        self.assertIn("count;//[ebp+0x10]", signature_compact)
        self.assertIn("is_wide;//[ebp+0x20]", signature_compact)
        start = hook.index("HRESULT __fastcall CaptureGlyphTextRenderer(")
        end = hook.index("void InstallUniscribeTextHooks(", start)
        renderer = hook[start:end]
        renderer_compact = "".join(renderer.split())
        self.assertIn("void*context,constvoid*text,intcount", renderer_compact)
        self.assertIn("g_glyph_text_renderer_original(self,context,text,count,arg4,flags,arg6,is_wide,arg8)", renderer_compact)
        self.assertIn("g_glyph_text_renderer_original(self,context,draw_text,draw_count,arg4,flags,arg6,is_wide,arg8)", renderer_compact)

    def test_rewrite_glyph_renderer_replaces_the_source_before_gcp_layout(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        signature = (NATIVE / "signature.h").read_text(encoding="utf-8")
        self.assertIn("FindGlyphTextRenderer", signature)
        self.assertIn("glyph_text_renderer_missing", signature)
        start = hook.index("HRESULT __fastcall CaptureGlyphTextRenderer(")
        end = hook.index("void InstallUniscribeTextHooks(", start)
        renderer = hook[start:end]
        self.assertIn("CaptureGdiText(static_cast<LPCWSTR>(text)", renderer)
        self.assertIn("CaptureGdiText(source_wide.c_str()", renderer)
        self.assertIn("draw_text = translated.c_str()", renderer)
        self.assertIn("draw_text = translated_ansi.c_str()", renderer)
        self.assertIn("g_glyph_text_renderer_original(", renderer)
        self.assertIn("kRewriteGlyphRendererMaxChars = 36", hook)
        self.assertIn("translated.size() <= kRewriteGlyphRendererMaxChars", renderer)
        self.assertIn("translated_ansi.size() <= kRewriteGlyphRendererMaxChars", renderer)
        self.assertIn("RecordGdiTextDisplayed", renderer)
        self.assertLess(
            renderer.index("CaptureGdiText"),
            renderer.rindex("g_glyph_text_renderer_original("),
        )
        self.assertIn("FindGlyphTextRenderer(ranges)", hook)
        self.assertIn("MH_EnableHook(glyph_target)", hook)

    def test_prewarmed_translation_is_counted_after_real_renderer_replacement(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("void RecordGdiTextDisplayed(")
        end = hook.index("DWORD WINAPI CaptureGetCharacterPlacementW(", start)
        record = hook[start:end]
        self.assertIn("g_live.MarkRendered(event.text, event.length);", record)
        self.assertIn("RecordSelectionTranslationDisplayedOnce(event.text, event.length);", record)
        self.assertIn("if (!newly_marked) return;", record)
        self.assertIn("g_selbtn_displayed_once[index]", hook)
        self.assertIn("RecordSelectionTranslationDisplayedOnce", hook)

    def test_get_character_placement_hooks_are_diagnostic_only(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        start = hook.index("DWORD WINAPI CaptureGetCharacterPlacementW(")
        end = hook.index("DWORD WINAPI CaptureGetCharacterPlacementA(", start)
        gcp_w = hook[start:end]
        self.assertIn("InterlockedIncrement(&g_gcp_calls)", gcp_w)
        self.assertIn("g_get_character_placement_w_original(", gcp_w)
        self.assertNotIn("CaptureGdiText", gcp_w)
        self.assertNotIn("translated", gcp_w)

        start = hook.index("DWORD WINAPI CaptureGetCharacterPlacementA(")
        end = hook.index("HRESULT __fastcall CaptureGlyphTextRenderer(", start)
        gcp_a = hook[start:end]
        self.assertIn("InterlockedIncrement(&g_gcp_calls)", gcp_a)
        self.assertIn("g_get_character_placement_a_original(", gcp_a)
        self.assertNotIn("CaptureGdiText", gcp_a)
        self.assertNotIn("translated", gcp_a)

    def test_f10_reports_gcp_and_actual_glyph_renderer_calls(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        self.assertIn("g_gcp_text_hook_installed", hook)
        self.assertIn("g_glyph_text_renderer_hook_installed", hook)
        self.assertIn("GetCharacterPlacementW", hook)
        self.assertIn("GetCharacterPlacementA", hook)
        self.assertIn("GCP: llamadas", panel)
        self.assertIn("RENDER: llamadas", panel)
        self.assertIn("Activo + UI/RENDER/GCP/USP10", panel)

    def test_d3dx_draw_hooks_replace_rendered_text_without_changing_choice_indices(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("kD3DXFontDrawTextASlot = 14", hook)
        self.assertIn("kD3DXFontDrawTextWSlot = 15", hook)
        self.assertIn("g_d3dx_draw_text_w_original(self, sprite, translated.c_str()", hook)
        self.assertIn("g_d3dx_draw_text_a_original(self, sprite, ansi.c_str()", hook)
        self.assertIn("CaptureD3DXDrawTextW", hook)
        # The native hook may mention Scene*.pck in diagnostics/comments, but
        # it must not contain a scene-patch writer or patch-manifest path.
        self.assertNotIn("siglusLivePatch", hook)
        self.assertNotIn("ScenePatchManifest", hook)
        self.assertNotIn("scene-patches", hook)

    def test_f10_reports_live_selbtn_counts_and_not_pck_patch_counts(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")
        self.assertIn("SetStatusOverlayD3DXCounters", hook)
        self.assertIn("SELBTN LIVE:", panel)
        self.assertNotIn("SELBTN PCK:", panel)
        self.assertNotIn("LoadPckPatchCounters", hook)

    def test_uniscribe_hooks_translate_full_text_before_script_shaping(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        self.assertIn("CaptureScriptStringAnalyse", hook)
        self.assertIn("CaptureScriptStringOut", hook)
        self.assertIn("CaptureScriptStringFree", hook)
        self.assertIn("InstallUniscribeTextHooks", hook)
        self.assertIn("ScriptStringAnalyse", hook)
        self.assertIn("ScriptStringOut", hook)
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


    def test_rewrite_selbtn_builder_replaces_source_before_glyph_vector_build(self):
        hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
        signature = (NATIVE / "signature.h").read_text(encoding="utf-8")
        panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")

        self.assertIn("SelbtnBuilderStackArgs32", signature)
        self.assertIn("FindSelbtnBuilder", signature)
        self.assertIn("glyph_vector_push_role_map_mismatch", signature)
        start = hook.index("std::uintptr_t __fastcall CaptureSelbtnBuilder(")
        end = hook.index("HRESULT WINAPI CaptureScriptStringAnalyse(", start)
        builder = hook[start:end]
        self.assertIn("CaptureGdiText(event.text, event.length, true, translated)", builder)
        self.assertIn("ia::siglus_live::SelbtnSourceIndex(event.text, event.length)", builder)
        self.assertIn("choice_index >= 0", builder)
        self.assertIn("WaitForLiveTranslation", builder)
        self.assertIn("kSelbtnTranslationWaitMs", builder)
        self.assertIn("std::uintptr_t __fastcall CaptureSelbtnBuilder", hook)
        self.assertEqual(builder.count("return original_result;"), 3)
        self.assertIn("g_selbtn_builder_original(self, draw_source", builder)
        self.assertIn("arg11, arg12", builder)
        self.assertIn("RecordGdiTextDisplayed(event.text, event.length)", builder)
        self.assertIn("MH_CreateHook(builder_target", hook)
        self.assertIn("MH_EnableHook(builder_target)", hook)
        self.assertIn("SetStatusOverlaySelbtnBuilderStatus", hook)
        self.assertIn("SELBTN LIVE: hook", panel)

if __name__ == "__main__":
    unittest.main()
