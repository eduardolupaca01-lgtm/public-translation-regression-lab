from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HOOK = (ROOT / "siglus_live" / "siglus_live_hook.cpp").read_text(encoding="utf-8")
SIGNATURE = (ROOT / "siglus_live" / "signature.h").read_text(encoding="utf-8")
PIPE_BRIDGE = (ROOT / "siglus_live" / "pipe_bridge.h").read_text(encoding="utf-8")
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


def test_full_utf16_glyph_run_is_scanned_before_per_character_draw():
    assert "GlyphRunScanResult" in SIGNATURE
    assert "FindGlyphRun" in SIGNATURE
    assert "0f 8e ?? ?? ?? ??" in SIGNATURE
    assert "glyph_run_missing" in SIGNATURE
    assert "ambiguous_glyph_run" in SIGNATURE
    glyph_hook = _block(HOOK, "HRESULT __fastcall CaptureGlyphRun(")
    assert "CaptureGdiText(text, static_cast<std::size_t>(length), true, translated, true)" in glyph_hook
    assert "g_glyph_run_original" in glyph_hook
    assert "RecordGdiTextDisplayed" in glyph_hook
    assert "g_gdi_hook_depth" in glyph_hook


def test_uncached_ui_text_waits_for_opus_on_the_first_draw():
    wait_helper = _block(HOOK, "bool WaitForUiTranslation(")
    assert "WaitForLiveTranslation" in wait_helper
    assert "TextRole::ui" in wait_helper
    render_hook = _block(HOOK, "void __fastcall CaptureTextRender(")
    assert "WaitForUiTranslation" in render_hook
    assert "WriteTextObjectString" in render_hook
    assert "CallTextRenderOriginal" in render_hook
    gdi_capture = _block(HOOK, "bool CaptureGdiText(")
    assert "wait_for_translation" in gdi_capture
    assert "WaitForUiTranslation" in gdi_capture


def test_dialogue_roles_keep_their_nonblocking_runtime_path():
    dialogue_check = _block(HOOK, "bool IsDialoguePending(")
    assert "TextRole::line" in dialogue_check
    assert "TextRole::name" in dialogue_check
    assert "TextRole::backlog" in dialogue_check
    add_msg = _block(HOOK, "void __fastcall CaptureAddMsg(")
    assert "g_live.Submit" in add_msg
    assert "WaitForUiTranslation" not in add_msg


def test_single_glyph_exttextout_calls_are_not_sent_to_opus():
    for marker in ("BOOL WINAPI CaptureExtTextOutA(", "BOOL WINAPI CaptureExtTextOutW("):
        assert "count <= 1" in _block(HOOK, marker)


def test_pending_role_is_retained_until_translation_finishes():
    assert "queued_role_masks_" in PIPE_BRIDGE
    assert "bool IsPendingRole(" in PIPE_BRIDGE
    assert "queued_role_masks_[key] |= role_mask" in PIPE_BRIDGE
    assert "queued_role_masks_.erase(source)" in PIPE_BRIDGE


def test_launcher_does_not_pretranslate_or_rewrite_options_before_startup():
    entry = _block(LAUNCHER, "int WINAPI wWinMain(")
    assert "RunSiglusPrelaunch(" not in entry
    assert "SIGLUS_LIVE_PCK_PATCHED_SCENES" not in entry
    assert "RestoreScenePackBackups" in entry
