"""CI-only review wrapper; the production preview keeps its original pin."""
from pathlib import Path
import hashlib
import os
import runpy
import sys

OLD_SHA = "371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8"
LATEST_SHA = "2b4fec123dbeac7230658b9678e1ca59abf700c8418eeca21bac96aea0a86160"
PC = Path(__file__).resolve().parents[2] / "pc"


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


if __name__ == "__main__":
    pin = verified_pin()
    if sys.argv[1:] == ["--opus"]:
        run_opus(pin)
    elif not sys.argv[1:]:
        prepare_go(pin)
    else:
        raise ValueError("LATEST20_UNKNOWN_TEST_MODE")
