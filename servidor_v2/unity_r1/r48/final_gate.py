"""R48 final build gate for the Unity diagnostic delivery."""
import argparse
import hashlib
import json
from pathlib import Path

SCHEMA = "ia-unity-r48-final-build-gate-v1"


def _sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_json(path, maximum=4 * 1024 * 1024):
    raw = Path(path).read_bytes()
    if not raw or len(raw) > maximum:
        raise ValueError("UNITY_R48_JSON_SIZE")
    return json.loads(raw.decode("utf-8-sig"))


def verify(exe, worker, staged_worker, r36_validation, r47_smoke, commit, run_id, output):
    exe = Path(exe)
    worker = Path(worker)
    staged_worker = Path(staged_worker)
    if not exe.is_file() or not worker.is_file() or not staged_worker.is_file():
        raise ValueError("UNITY_R48_BUILD_FILE_MISSING")
    if exe.stat().st_size < 1024 * 1024 or exe.read_bytes()[:2] != b"MZ":
        raise ValueError("UNITY_R48_FINAL_EXE_INVALID")
    if worker.stat().st_size < 1024 or worker.read_bytes()[:2] != b"MZ":
        raise ValueError("UNITY_R48_WORKER_INVALID")

    exe_sha = _sha(exe)
    worker_sha = _sha(worker)
    staged_sha = _sha(staged_worker)
    if worker_sha != staged_sha:
        raise ValueError("UNITY_R48_EMBEDDED_WORKER_MISMATCH")

    validation = _read_json(r36_validation)
    if validation.get("pass") is not True:
        raise ValueError("UNITY_R48_R36_DELIVERY_NOT_PASSED")
    if validation.get("exe_sha256") != exe_sha or validation.get("worker_sha256") != worker_sha:
        raise ValueError("UNITY_R48_DELIVERY_HASH_MISMATCH")
    if validation.get("commit") != commit:
        raise ValueError("UNITY_R48_COMMIT_MISMATCH")
    recorded_run = validation.get("run_id", validation.get("run"))
    if str(recorded_run) != str(run_id):
        raise ValueError("UNITY_R48_RUN_MISMATCH")
    for field in (
        "native_render_inventory_certified",
        "native_render_runtime_certified",
        "all_versions_certified",
        "arbitrary_game_install_certified",
    ):
        if validation.get(field) is not False:
            raise ValueError("UNITY_R48_UNSUPPORTED_CERTIFICATION_FLAG:" + field)

    smoke = _read_json(r47_smoke)
    if smoke.get("schema") != "ia-unity-r47-diagnostic-v1":
        raise ValueError("UNITY_R48_R47_SMOKE_SCHEMA")
    if (
        smoke.get("read_only") is not True
        or smoke.get("game_executed") is not False
        or smoke.get("game_files_modified") is not False
        or smoke.get("translation_performed") is not False
        or smoke.get("install_allowed") is not False
        or smoke.get("native_render_certified") is not False
        or smoke.get("coverage_complete") is not False
    ):
        raise ValueError("UNITY_R48_R47_SMOKE_SAFETY_FLAGS")
    if "inventory_error" not in smoke or smoke["inventory_error"] is not None:
        raise ValueError("UNITY_R48_R47_INVENTORY_FAILED")
    counts = smoke.get("counts")
    if not isinstance(counts, dict) or any(
        type(counts.get(key)) is not int or counts[key] <= 0
        for key in ("files_scanned", "text_entries")
    ):
        raise ValueError("UNITY_R48_R47_INVENTORY_EMPTY")
    adapter = smoke.get("adapter")
    if not isinstance(adapter, dict) or adapter.get("install_allowed") is not False:
        raise ValueError("UNITY_R48_R47_ADAPTER_GATE")
    if adapter.get("decision") != "exact_profile_evidence_incomplete":
        raise ValueError("UNITY_R48_R47_PROFILE_DECISION")
    if adapter.get("route") != "r36-mono":
        raise ValueError("UNITY_R48_R47_PROFILE_ROUTE")

    manifest = {
        "schema": SCHEMA,
        "status": "passed",
        "artifact_name": exe.name,
        "exe_sha256": exe_sha,
        "exe_bytes": exe.stat().st_size,
        "worker_sha256": worker_sha,
        "worker_bytes": worker.stat().st_size,
        "staged_worker_sha256": staged_sha,
        "commit": commit,
        "run_id": str(run_id),
        "r36_delivery_validation": "passed",
        "r47_frozen_worker_diagnostic": "passed",
        "exact_resource_profiles_only": True,
        "native_render_certified": False,
        "all_unity_versions_certified": False,
        "general_install_supported": False,
        "coverage_complete": False,
        "translation_performed": False,
        "game_files_modified": False,
        "release_scope": "Unity diagnostic and exact-profile resource routes only",
    }
    output = Path(output)
    output.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    output.with_name("SHA256.txt").write_text(
        exe_sha + "  " + exe.name + "\n", encoding="utf-8"
    )
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Unity R48 final EXE gate")
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--worker", type=Path, required=True)
    parser.add_argument("--staged-worker", type=Path, required=True)
    parser.add_argument("--r36-validation", type=Path, required=True)
    parser.add_argument("--r47-smoke", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = verify(
            args.exe, args.worker, args.staged_worker,
            args.r36_validation, args.r47_smoke,
            args.commit, args.run_id, args.out,
        )
    except Exception as error:
        print("UNITY_R48_FINAL_GATE_FAILED:" + str(error))
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
