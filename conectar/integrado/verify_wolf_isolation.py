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
    "adaptadores.py": "526110ddf618db209ce9c2b6c10508795e6273b2",
    "lanzador.go": "196cfb32dcdce060e095851467d0e0690b66b9a4",
    "lectura.py": "fa072a1a7d10de3be89fb5dbf5eb4688ca8eebe8",
    "panel_windows.go": "da77cf29e7e51044c0331a60cd97f9f37bccd521",
    "integrar.py": "100b7e7a758d7898775651917d9afc0cff54f8ac",
    "verificar_test.go": "9248599f3fea0e5be2ab0ecbe5717588cac9a7e8",
}
# A limited, explicitly owned set for this release. New modules need review.
OWNED = {"wolf_text.py", "wolf_bank.py", "wolf_launch.py", "wolf_inventory.py", "test_wolf417.py", "verify_wolf_isolation.py"}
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
