from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-f]{64}$")
PASS = {"passed", "pass", "success", "successful"}


def validate_report(r48_report: dict, import_check: str) -> dict:
    if not isinstance(r48_report, dict):
        raise ValueError("UNITY_R52_R48_REPORT_INVALID")
    status = next(
        (r48_report.get(key) for key in ("status", "state", "result", "outcome", "conclusion")
         if isinstance(r48_report.get(key), str)),
        "",
    )
    if status.casefold() not in PASS:
        raise ValueError("UNITY_R52_R48_GATE_NOT_PASSED")
    if import_check.strip() != "UNITY_R52_PREPARATION_IMPORT_PASS":
        raise ValueError("UNITY_R52_WORKER_IMPORT_NOT_PASSED")
    exe_sha = r48_report.get("exe_sha256") or r48_report.get("executable_sha256")
    worker_sha = r48_report.get("worker_sha256") or r48_report.get("runtime_sha256")
    commit = r48_report.get("commit")
    run_id = r48_report.get("run_id", r48_report.get("run"))
    if not isinstance(exe_sha, str) or not SHA256.fullmatch(exe_sha):
        raise ValueError("UNITY_R52_EXE_SHA_MISSING")
    if not isinstance(worker_sha, str) or not SHA256.fullmatch(worker_sha):
        raise ValueError("UNITY_R52_WORKER_SHA_MISSING")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("UNITY_R52_COMMIT_MISSING")
    if not isinstance(run_id, (str, int)) or not str(run_id).isdigit():
        raise ValueError("UNITY_R52_RUN_ID_MISSING")
    return {
        "schema": "ia-unity-r52-final-delivery-v1",
        "status": "passed",
        "exe_sha256": exe_sha,
        "worker_sha256": worker_sha,
        # Preserve provenance from R48: the encryption gate must bind this
        # exact executable and report to the commit and workflow run that built it.
        "commit": commit,
        "run_id": str(run_id),
        "r48_validation_status": status,
        "r52_preparation_import": "passed",
        "native_render_certified": bool(r48_report.get("native_render_certified", False)),
        "all_unity_versions_certified": bool(r48_report.get("all_unity_versions_certified", False)),
        "manual_game_test_required": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--r48-validation", required=True, type=Path)
    parser.add_argument("--import-check", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = json.loads(args.r48_validation.read_text(encoding="utf-8"))
    import_check = args.import_check.read_text(encoding="utf-8")
    result = validate_report(report, import_check)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("UNITY_R52_FINAL_DELIVERY_PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
