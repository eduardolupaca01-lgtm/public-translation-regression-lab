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
    "adaptadores.py": "293cad3f3a82568a6ba85f2a4e05dcb5dbe941ae",
    "lanzador.go": "2aec05a5a16abe857a3ffea989557804a4ebe727",
    "lectura.py": "eba5e95c86d5aad6e6b907c919580853e24fc641",
    "panel_windows.go": "de89bd90b773264a8aa11bc7a41615373a23e4e5",
    "integrar.py": "100b7e7a758d7898775651917d9afc0cff54f8ac",
    "verificar_test.go": "9248599f3fea0e5be2ab0ecbe5717588cac9a7e8",
}
# A limited, explicitly owned set for this release. New modules need review.
OWNED = {"wolf_text.py", "test_wolf417.py", "verify_wolf_isolation.py"}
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
