"""Reject tracked source changes to any approved engine in the recovery branch."""
from __future__ import annotations
import argparse
import subprocess
from pathlib import Path
BASE = "e06a8a5401cfb2c29f06a1775ffebdb6e73a20dd"
ALLOWED = {
    ".github/workflows/servidor-integrado.yml",
    ".github/workflows/servidor-engine-isolation.yml",
    "servidor_v2/worker/engine_compatibility.py",
    "servidor_v2/tools/apply_engine_compatibility.py",
    "servidor_v2/tools/verify_engine_isolation.py",
    "servidor_v2/tests/test_engine_compatibility.py",
    # Exact Motor 17 files only. All other individual sources stay pinned.
    "servidor_v2/cmd/nexas-launcher/main_windows.go",
    "servidor_v2/cmd/nexas-launcher/overlay_windows.go",
    "servidor_v2/cmd/nexas-launcher/native.go",
    "servidor_v2/cmd/nexas-launcher/native_windows.go",
    "servidor_v2/cmd/nexas-launcher/native_test.go",
    "servidor_v2/cmd/nexas-launcher/native_windows_test.go",
    "servidor_v2/worker/nexas_live.py",
    "servidor_v2/tests/test_nexas_live.py",
}
def changes(base, head):
    root = Path(__file__).resolve().parents[2]
    raw = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"],
        cwd=root)
    return set(raw.decode("utf8").split("\0")) - {""}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=BASE)
    p.add_argument("--head", default="HEAD")
    args = p.parse_args()
    changed = changes(args.base, args.head)
    unexpected = changed - ALLOWED
    if unexpected:
        raise SystemExit("IA_ENGINE_ISOLATION_SCOPE: " + ", ".join(sorted(unexpected)))
    print("IA_ENGINE_ISOLATION_PASS: only pinned recovery policy and exact NEXAS 17 additions")

if __name__ == "__main__":
    main()
