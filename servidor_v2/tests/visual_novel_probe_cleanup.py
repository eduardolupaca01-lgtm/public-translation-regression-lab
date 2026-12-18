"""Bounded, strict cleanup of the files owned by Windows test fixtures."""
from contextlib import contextmanager
from pathlib import Path
import os
import shutil
import tempfile
import time

# Windows sharing/lock violations, including a still-mapped executable.
_LOCK_ERRORS = frozenset((5, 32, 33))


def _try_exclusive_open(path):
    """Verify a file is no longer mapped or held; do not write to it."""
    if os.name != "nt":
        path.stat()
        return True
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                       wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                       wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL

    # GENERIC_READ | GENERIC_WRITE | DELETE; no sharing; OPEN_EXISTING.
    # Write access also detects an image section still mapped by PyInstaller.
    handle = create(str(path), 0xC0010000, 0, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        code = ctypes.get_last_error()
        if code in _LOCK_ERRORS:
            return False
        raise ctypes.WinError(code)
    if not close(handle):
        raise ctypes.WinError(ctypes.get_last_error())
    return True


def wait_for_file_release(paths, timeout=25, interval=.1):
    """Fail if the actual executables/logs remain in use after the deadline."""
    paths = tuple(Path(p) for p in paths)
    deadline = time.monotonic() + timeout
    while True:
        pending = [p for p in paths if not _try_exclusive_open(p)]
        if not pending:
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("IA_VISUAL_NOVEL_FILES_STILL_IN_USE:"
                               + ",".join(p.name for p in pending))
        time.sleep(min(interval, remaining))


def remove_fixture(root, timeout=25, interval=.1):
    """Retry only transient Windows sharing errors on our own temp tree.

    A permanently locked file is still an error: never ignore cleanup failures.
    """
    deadline = time.monotonic() + timeout
    while True:
        try:
            shutil.rmtree(root)
            return
        except FileNotFoundError:
            if not root.exists():
                return
            raise
        except OSError as exc:
            remaining = deadline - time.monotonic()
            if getattr(exc, "winerror", None) not in _LOCK_ERRORS or remaining <= 0:
                raise
            time.sleep(min(interval, remaining))


@contextmanager
def owned_fixture(prefix):
    root = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield root
    finally:
        remove_fixture(root)
