"""Strict real-game acceptance receipts; detection and synthetic tests never certify."""
from __future__ import annotations
import json
import re
from pathlib import Path
from .profiles import SUPPORTED_IL2CPP_LOADER_VERSION, SUPPORTED_MONO_LOADER_VERSION, profile_key

REQUIRED_CHECKS = (
    "probe_exact_version", "runtime_and_architecture_match", "loader_loaded",
    "server_session_connected", "real_opus_inference", "semantic_validation_passed",
    "inventory_scan_complete", "initial_priority_batch_settled", "play_now_gate",
    "prepared_text_rendered", "runtime_cache_miss_enqueued", "runtime_translation_completed",
    "runtime_same_surface_replaced", "runtime_request_deduplicated", "original_preserved_on_failure",
    "no_model_call_on_unity_thread", "runtime_adapter_initialized", "unity_main_thread_pump",
    "game_closed_cleanly", "restore_verified",
)
REQUIRED_UI_SURFACES = ("ugui", "textmeshpro", "textmesh", "ngui", "ui_toolkit", "imgui")


def validate_acceptance_receipt(receipt: dict) -> dict:
    if not isinstance(receipt, dict) or receipt.get("schema") != "unity-r1-real-game-acceptance-v3":
        return {"valid": False, "reason": "RECEIPT_SCHEMA_INVALID"}
    report = receipt.get("game_profile")
    if not isinstance(report, dict) or not isinstance(report.get("loaders"), list):
        return {"valid": False, "reason": "GAME_PROFILE_MISSING"}
    try:
        expected_key = profile_key(report)
    except Exception:
        return {"valid": False, "reason": "GAME_PROFILE_INVALID"}
    if receipt.get("profile_key") != expected_key:
        return {"valid": False, "reason": "PROFILE_KEY_MISMATCH"}
    platform, backend, architecture = report.get("platform"), report.get("backend"), report.get("architecture")
    if backend == "mono":
        scope = platform == "windows" and architecture in {"x86", "x64"}
        loader, adapter, runtime_checks = SUPPORTED_MONO_LOADER_VERSION, "unity-r1-mono", ("mono_plugin_loaded", "mono_update_pumped")
    elif backend == "il2cpp":
        scope = platform in {"windows", "linux"} and architecture == "x64"
        loader, adapter, runtime_checks = SUPPORTED_IL2CPP_LOADER_VERSION, "unity-r1-il2cpp", ("il2cpp_interop_initialized", "il2cpp_runner_pumped")
    else:
        scope, loader, adapter, runtime_checks = False, "", "", ()
    if not scope:
        return {"valid": False, "reason": "PROFILE_NOT_IN_NATIVE_SCOPE"}
    if not isinstance(report.get("unity_version"), str) or not report["unity_version"] or report.get("version_confidence") != "exact":
        return {"valid": False, "reason": "UNITY_VERSION_MISSING_OR_AMBIGUOUS"}
    if not any(x.get("id") == "bepinex" and x.get("version") == loader for x in report["loaders"]):
        return {"valid": False, "reason": "LOADER_PROFILE_MISMATCH"}
    if receipt.get("adapter_id") != adapter:
        return {"valid": False, "reason": "ADAPTER_ID_MISMATCH"}
    game_hash, plugin_hash = receipt.get("game_build_sha256"), receipt.get("plugin_sha256")
    if not isinstance(game_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", game_hash):
        return {"valid": False, "reason": "GAME_BUILD_HASH_INVALID"}
    if not isinstance(plugin_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", plugin_hash):
        return {"valid": False, "reason": "PLUGIN_HASH_INVALID"}
    if report.get("executable_sha256") != game_hash:
        return {"valid": False, "reason": "GAME_HASH_PROFILE_MISMATCH"}
    if not isinstance(receipt.get("opus_model_id"), str) or not receipt["opus_model_id"]:
        return {"valid": False, "reason": "OPUS_MODEL_ID_MISSING"}
    if not isinstance(receipt.get("server_commit"), str) or not re.fullmatch(r"[0-9a-f]{40}", receipt["server_commit"]):
        return {"valid": False, "reason": "SERVER_COMMIT_INVALID"}
    surfaces = receipt.get("ui_surface_results")
    if not isinstance(surfaces, dict):
        return {"valid": False, "reason": "UI_SURFACE_EVIDENCE_MISSING"}
    missing_surfaces = [name for name in REQUIRED_UI_SURFACES if surfaces.get(name) not in {"passed", "not-present"}]
    if missing_surfaces:
        return {"valid": False, "reason": "UI_SURFACE_EVIDENCE_INCOMPLETE", "missing": missing_surfaces}
    if not any(surfaces.get(name) == "passed" for name in REQUIRED_UI_SURFACES):
        return {"valid": False, "reason": "NO_UI_SURFACE_WAS_EXERCISED"}
    checks = receipt.get("checks")
    if not isinstance(checks, dict):
        return {"valid": False, "reason": "CHECKS_MISSING"}
    missing = [name for name in REQUIRED_CHECKS + runtime_checks if checks.get(name) is not True]
    if missing:
        return {"valid": False, "reason": "ACCEPTANCE_CHECKS_INCOMPLETE", "missing": missing}
    evidence = receipt.get("evidence")
    if not isinstance(evidence, dict) or not evidence.get("test_run_url") or not evidence.get("operator"):
        return {"valid": False, "reason": "EVIDENCE_MISSING"}
    return {"valid": True, "profile_key": expected_key, "reason": "REAL_GAME_ACCEPTANCE_COMPLETE"}


def load_certified_profiles(registry_path: str | Path) -> set[str]:
    path = Path(registry_path)
    if not path.is_file():
        return set()
    try:
        registry = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    if not isinstance(registry, dict) or registry.get("schema") != "unity-r1-compatibility-registry-v1":
        return set()
    receipts = registry.get("acceptance_receipts", [])
    if not isinstance(receipts, list):
        return set()
    result = set()
    for receipt in receipts:
        try:
            validation = validate_acceptance_receipt(receipt)
        except Exception:
            continue
        if validation["valid"]:
            result.add(validation["profile_key"])
    return result
