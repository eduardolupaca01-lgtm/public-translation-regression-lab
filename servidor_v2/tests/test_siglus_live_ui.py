from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"
WORKER = ROOT / "worker" / "IATraductora.py"
PREPARATION = ROOT / "worker" / "siglus_live_preparation.py"


def test_prelaunch_translates_and_patches_scene_pcks_before_engine_start():
    worker = WORKER.read_text(encoding="utf-8")
    start = worker.index("def _run_siglus_live_prelaunch(")
    end = worker.index("\ndef decoding_budget(", start)
    prelaunch = worker[start:end]

    assert "prewarm_siglus_scenes(" in prelaunch
    assert "only_kinds={3}" in prelaunch
    assert "patch_scene_pcks=True" in prelaunch
    assert "patch_root=patch_root" in prelaunch
    assert "reversible_pck_patch=1" in prelaunch
    assert "cache_only=1" not in prelaunch
    assert "patched_scenes <= 0" in prelaunch
    assert "patched != translated" in prelaunch


def test_pck_patch_uses_original_scene_and_verified_reversible_backups():
    preparation = PREPARATION.read_text(encoding="utf-8")
    patch = preparation[
        preparation.index("def _patch_scene_pck("):
        preparation.index("\ndef _scene_map_complete(", preparation.index("def _patch_scene_pck("))
    ]
    restore = preparation[
        preparation.index("def restore_siglus_prelaunch("):
        preparation.index("\ndef _safe_map_relative(", preparation.index("def restore_siglus_prelaunch("))
    ]

    assert "_patch_pck_scene_data(original, partial_pck.read_bytes())" in patch
    assert '"original_sha256": scene_sha' in patch
    assert '"patched_sha256": patched_sha' in patch
    assert '"state": "applied"' in patch
    assert "_atomic_replace_bytes(scene, patched, original_mode)" in patch
    assert "patched != current_sha" not in restore
    assert "current_sha != patched_sha" in restore
    assert "_atomic_replace_bytes(scene, backup.read_bytes(), mode)" in restore


def test_launcher_patches_before_game_and_restores_after_exit():
    launcher = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
    main = launcher[launcher.index("int wmain("):]

    restore_before = main.index("RestoreScenePackBackups(worker, engine, patch_root)")
    prepare = main.index("RunSiglusPrelaunch(worker, cli, engine, cache_root, patch_root)")
    start_game = main.index("CreateProcessW(")
    wait_game = main.index("WaitForSingleObject(process_info.hProcess, INFINITE)")
    restore_after = main.index("RestoreScenePackBackups(worker, engine, patch_root)", wait_game)

    assert restore_before < prepare < start_game < wait_game < restore_after
    assert "ReadScenePatchCounters(patch_root, pck_patched_scenes, pck_patched_strings)" in main
    assert "IA_SIGLUS_LIVE_PCK_PATCHED_SCENES" in main
    assert "IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS" in main
    assert "SIGLUS_LIVE_PCK_RESTORED" in main


def test_f10_reports_the_actual_pck_option_patch_counters():
    hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
    panel = (NATIVE / "siglus_countdown.h").read_text(encoding="utf-8")

    assert "LoadPckPatchCounters();" in hook
    assert "SetStatusOverlayPckCounters" in hook
    assert "SELBTN PCK:" in panel
    assert "opciones preparadas" in panel


def test_dialogue_hook_remains_live_and_nonblocking():
    hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
    start = hook.index("void __fastcall CaptureAddMsg(")
    end = hook.index("void __fastcall CaptureTextRender(", start)
    add_msg = hook[start:end]

    assert "g_live.Submit(event.sequence, role, event.text, event.length);" in add_msg
    assert "WaitForLiveTranslation" not in add_msg
    assert "Sleep(" not in add_msg
