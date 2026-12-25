"""CI-only review wrapper; the production preview keeps its original pin."""
from pathlib import Path
import hashlib
import os
import runpy
import subprocess
import sys
import tempfile

OLD_SHA = "371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8"
LATEST_SHA = "2b4fec123dbeac7230658b9678e1ca59abf700c8418eeca21bac96aea0a86160"
PC = Path(__file__).resolve().parents[2] / "pc"
WOLF = Path(__file__).resolve().parents[1] / "test_wolf417.py"
ROOT = Path(__file__).resolve().parents[3]
LEGACY_PIN_FILES = {
    "conectar/integrado/integrar.py",  # old builder is imported for overlay only
    "conectar/integrado/test_wolf417.py",
    "conectar/integrado/unity417/prepare_latest_test.py",
    "conectar/pc/preview.py",
    "conectar/qa/conectar_test.go",
}


def verify_server(exe, declared, expected=LATEST_SHA):
    if declared != expected:
        raise ValueError("LATEST20_DECLARED_EXE_HASH")
    with Path(exe).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("LATEST20_ACTUAL_EXE_HASH")
    return expected


def verified_pin():
    return verify_server(os.environ["CN_SERVER"], os.environ["CN_SERVER_SHA"])


def prepare_go(pin):
    p = Path("cmd/servidor/conectar_test.go")
    s = p.read_text("utf8")
    if s.count(OLD_SHA) != 1:
        raise ValueError("LATEST20_GO_TEST_ORIGINAL_PIN")
    p.write_text(s.replace(OLD_SHA, pin), encoding="utf8")


def run_opus(pin):
    # The immutable old pin in the shared PC preview is still enforced
    # outside this CI child process. Even here, the same preview function
    # hashes the exact input again; only the authorized expected hash changes.
    sys.path.insert(0, str(PC))
    try:
        import preview
        if preview.BASE_SHA != OLD_SHA:
            raise ValueError("LATEST20_OPUS_TEST_ORIGINAL_PIN")
        preview.BASE_SHA = pin
        print("LATEST20_OPUS_TEST_PIN_VERIFIED", flush=True)
        try:
            runpy.run_path(str(PC / "test_extra.py"), run_name="__main__")
        finally:
            preview.BASE_SHA = OLD_SHA
    finally:
        sys.path.remove(str(PC))


def retarget_wolf_source(source, pin):
    # Reject unexpected upstream changes. Only substitute the expected
    # hash in the exact Windows OPUS assertion, not any other validation.
    old = "assert hashlib.file_digest(source,'sha256').hexdigest()==" + repr(OLD_SHA)
    new = "assert hashlib.file_digest(source,'sha256').hexdigest()==" + repr(pin)
    start = source.index("def v30_windows_local_opus(d):")
    end = source.index("\ndef ", start + 1)
    if source.count(OLD_SHA) != 1 or source[start:end].count(old) != 1:
        raise ValueError("LATEST20_WOLF_TEST_ORIGINAL_PIN")
    result = source.replace(old, new, 1)
    compile(result, str(WOLF), "exec")
    return result


def run_wolf(pin, test_path=WOLF):
    # Same directory and Python environment as the original test, so
    # imports and UberWolfCli.exe discovery retain their normal paths.
    # Only the ephemeral test copy changes; WOLF source is never edited.
    test_path = Path(test_path)
    result = retarget_wolf_source(test_path.read_text("utf8"), pin)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8",
                                     prefix=".r17-wolf-neutral-", suffix=".py",
                                     dir=test_path.parent, delete=False) as stream:
        copy = Path(stream.name)
        stream.write(result)
    try:
        print("LATEST20_WOLF_TEST_PIN_VERIFIED", flush=True)
        subprocess.run([sys.executable, "-B", str(copy)], cwd=test_path.parent, check=True)
    finally:
        copy.unlink(missing_ok=True)


def audit_source_pins(root=ROOT):
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "conectar", "servidor_v2"], cwd=root
    ).decode("utf8").split("\0")
    found = set()
    for path in paths:
        if Path(path).suffix.lower() not in (".py", ".go", ".ps1", ".yml", ".yaml"):
            continue
        if OLD_SHA.encode("ascii") in (root / path).read_bytes():
            found.add(path)
    if found != LEGACY_PIN_FILES:
        raise ValueError("LATEST20_SOURCE_PIN_INVENTORY: " + repr(sorted(found ^ LEGACY_PIN_FILES)))
    # The workflow runs the current full test in Windows through the
    # verified wrapper; the independent Linux neutral test stays unchanged.
    workflow = (root / ".github/workflows/conectar-unity-r17.yml").read_text("utf8")
    if "python conectar/pc/test_extra.py" in workflow or "python test_wolf417.py" in workflow:
        raise ValueError("LATEST20_LEGACY_TEST_ENTRYPOINT")
    if "prepare_latest_test.py --wolf" not in workflow or "prepare_latest_test.py --opus" not in workflow:
        raise ValueError("LATEST20_MISSING_TEST_WRAPPER")
    retarget_wolf_source((root / "conectar/integrado/test_wolf417.py").read_text("utf8"), LATEST_SHA)
    print("LATEST20_ALL_BASELINE_PIN_REFERENCES_AUDITED", len(found), flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--audit"]:
        audit_source_pins()
    else:
        pin = verified_pin()
        if args == ["--opus"]:
            run_opus(pin)
        elif args == ["--wolf"]:
            run_wolf(pin)
        elif not args:
            prepare_go(pin)
        else:
            raise ValueError("LATEST20_UNKNOWN_TEST_MODE")
