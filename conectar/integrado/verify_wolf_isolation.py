"""Fail closed if the WOLF branch changes other engine source or unreviewed shared code.
Run from the repository root on the checked-out WOLF commit.
A change to shared code requires a new review before updating its pinned blob.
"""
import subprocess
from pathlib import Path

BASE = "ddac3d7a05b7a1d72019aad36a39d90c8b3d14df"
PREFIX = "conectar/integrado/"
# Reviewed WOLF-only changes in shared host code; exact Git blob hashes
# make any future unreviewed change to these files fail the build.
SHARED = {
    "adaptadores.py": "f5f7ee2f5fd64d29920691f66856901436c49b2d",
    "lanzador.go": "ef9b1bb5d48d13577d2eb3b3e187d43b9619c7f8",
    "lectura.py": "a88c28b27722584b8820486359c73443869360fc",
    "panel_windows.go": "116ef1becd3f364d9fb10ba764bd964efdc95797",
    "integrar.py": "100b7e7a758d7898775651917d9afc0cff54f8ac",
    "verificar_test.go": "6328e10fedcbff8a36eaa4c7704c35a9e311477a",
}
# A limited, explicitly owned set for this release. New modules need review.
OWNED = {"wolf_diagnostics.py", "wolf_legacy_native_lab.py", "wolf_legacy_visual_lab.py", "wolf_legacy_runtime_plan.py", "WOLF_2X_V34_NATIVE_LAB.md", "wolf_fast_start.py", "wolf_storage.py", "wolf_runtime.py", "wolf_preparation.py", "wolf_memory.py", "wolf_export_runtime.py", "wolf_native_startup.py", "WOLF_3396_NATIVE_CSV_LAB.md", "wolf_translatorpp.py", "wolf_translation_list.py", "wolf_text.py", "wolf_bank.py", "wolf_launch.py", "wolf_inventory.py", "wolf_catalog.py", "wolf_archive.py", "wolf_dx8.py", "test_wolf_dx8.py", "test_wolf417.py", "verify_wolf_isolation.py"}
WORKFLOW = ".github/workflows/conectar-piloto.yml"


def git(*args):
    return subprocess.check_output(("git", *args))


def check():
    subprocess.check_call(("git", "merge-base", "--is-ancestor", BASE, "HEAD"))
    changed = set(x.decode("utf8") for x in git("diff", "--name-only", "-z", BASE, "HEAD").split(b"\0") if x)
    allowed = {PREFIX + p for p in set(SHARED) | OWNED} | {WORKFLOW}
    unexpected = sorted(changed - allowed)
    if unexpected:
        raise SystemExit("WOLF_ISOLATION_FORBIDDEN: " + ", ".join(unexpected))
    for path, expected in SHARED.items():
        filename = PREFIX + path
        actual = git("rev-parse", "HEAD:" + filename).decode().strip()
        if actual != expected:
            raise SystemExit("WOLF_ISOLATION_SHARED_UNREVIEWED: " + filename)
    print("WOLF_ISOLATION_OK: only reviewed WOLF changes; other engine source unchanged", flush=True)


if __name__ == "__main__":
    check()

