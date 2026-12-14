from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / "siglus_live"
WORKER = ROOT / "worker" / "IATraductora.py"


def test_prelaunch_worker_applies_type3_options_to_scene_pcks():
    source = WORKER.read_text(encoding="utf-8")
    start = source.index("def _run_siglus_live_prelaunch(")
    end = source.index("\ndef decoding_budget(", start)
    prelaunch = source[start:end]

    assert "patch_scene_pcks=True" in prelaunch
    assert "patch_root=patch_root" in prelaunch
    assert "only_kinds={3}" in prelaunch
    assert "reversible_pck_patch=1" in prelaunch
    assert "cache_only=1" not in prelaunch


def test_cached_translations_are_reapplied_when_no_new_model_request_is_needed():
    source = WORKER.read_text(encoding="utf-8")
    start = source.index("def _run_siglus_live_prelaunch(")
    end = source.index("\ndef decoding_budget(", start)
    prelaunch = source[start:end]

    assert "translated <= 0" in prelaunch
    assert "patched != translated" in prelaunch
    assert "pending <= 0" not in prelaunch
    assert "patched_scenes <= 0" in prelaunch


def test_launcher_prepares_pcks_before_starting_the_original_engine():
    source = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
    main = source[source.index("int wmain("):]

    restore = main.index("RestoreScenePackBackups(worker, engine, patch_root)")
    prepare = main.index("RunSiglusPrelaunch(worker, cli, engine, cache_root, patch_root)")
    create = main.index("CreateProcessW(")

    assert restore < prepare < create
    assert "ReadScenePatchCounters(patch_root, pck_patched_scenes, pck_patched_strings)" in main
    assert "IA_SIGLUS_LIVE_PCK_PATCHED_SCENES" in main
    assert "IA_SIGLUS_LIVE_PCK_PATCHED_STRINGS" in main


def test_launcher_restores_original_pcks_after_game_exit_and_on_startup_failure():
    source = (NATIVE / "siglus_live_launcher.cpp").read_text(encoding="utf-8")
    main = source[source.index("int wmain("):]

    assert "RestoreScenePackBackups(worker, engine, patch_root)" in main
    wait = main.index("WaitForSingleObject(process_info.hProcess, INFINITE)")
    restored = main.index("RestoreScenePackBackups(worker, engine, patch_root)", wait)
    assert restored > wait
    assert "SIGLUS_LIVE_PCK_RESTORED" in main


def test_dialogue_addmsg_hook_remains_asynchronous():
    hook = (NATIVE / "siglus_live_hook.cpp").read_text(encoding="utf-8")
    start = hook.index("void __fastcall CaptureAddMsg(")
    end = hook.index("void __fastcall CaptureTextRender(", start)
    add_msg = hook[start:end]

    assert "g_live.Submit(event.sequence, role, event.text, event.length);" in add_msg
    assert "WaitForLiveTranslation" not in add_msg
    assert "Sleep(" not in add_msg
