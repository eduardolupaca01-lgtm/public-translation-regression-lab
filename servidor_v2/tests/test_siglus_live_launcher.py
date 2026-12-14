from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HOOK = (ROOT / "siglus_live" / "siglus_live_hook.cpp").read_text(encoding="utf-8")
LAUNCHER = (ROOT / "siglus_live" / "siglus_live_launcher.cpp").read_text(encoding="utf-8")


def _block(source: str, marker: str) -> str:
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    raise AssertionError(f"unterminated block: {marker}")


def test_dialogue_addmsg_hook_remains_asynchronous():
    add_msg = _block(HOOK, "void __fastcall CaptureAddMsg(")
    assert "g_live.Submit" in add_msg
    assert "WaitForLiveTranslation" not in add_msg
    assert "g_live.MarkRendered" not in add_msg


def test_text_object_renderer_uses_ui_wait_and_restores_original_string():
    render = _block(HOOK, "void __fastcall CaptureTextRender(")
    assert "WaitForUiTranslation" in render
    assert "IsDialoguePending" in render
    assert "WriteTextObjectString(string_slot, replacement.value)" in render
    assert "WriteTextObjectString(string_slot, previous)" in render
    assert "CallTextRenderOriginal" in render


def test_full_glyph_run_replacement_preserves_engine_advance_buffer():
    glyph = _block(HOOK, "HRESULT __fastcall CaptureGlyphRun(")
    assert "translated_advances.assign(translated.size(), 0)" in glyph
    assert "tail_width" in glyph
    assert "advances[original_count - 1]" in glyph
    assert "RecordGdiTextDisplayed" in glyph


def test_native_hook_is_installed_for_the_supported_engine():
    assert "FindGlyphRun(executable_ranges)" in HOOK
    assert "MH_CreateHook(" in HOOK
    assert "&CaptureGlyphRun" in HOOK
    assert "glyph_run_hook_installed" in HOOK
    assert "full_utf16_run_captured_before_exttextout_character_loop" in HOOK


def test_launcher_uses_live_runtime_without_scene_prelaunch():
    entry = _block(LAUNCHER, "int WINAPI wWinMain(")
    assert "RunSiglusPrelaunch(" not in entry
    assert "Do not pre-translate or rewrite SceneEN.pck before launch." in entry
    assert "RestoreScenePackBackups" in entry
