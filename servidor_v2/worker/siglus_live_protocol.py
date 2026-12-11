"""Length-prefixed UTF-8 protocol for the SIGLUS native live bridge."""
from __future__ import annotations
import ctypes
import os
import struct
import time

REQUEST_HEADER = struct.Struct("<II")
RESPONSE_HEADER = struct.Struct("<III")
MAX_FRAME_BYTES = 16 * 1024
ERROR_PIPE_BUSY = 231
ERROR_FILE_NOT_FOUND = 2
OPEN_EXISTING = 3
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_ATTRIBUTE_NORMAL = 0x00000080


def encode_request(sequence: int, source: str) -> bytes:
    if type(sequence) is not int or not 0 <= sequence <= 0xFFFFFFFF:
        raise ValueError("SIGLUS_LIVE_SEQUENCE_INVALID")
    if not isinstance(source, str) or not source:
        raise ValueError("SIGLUS_LIVE_TEXT_INVALID")
    payload = source.encode("utf-8", "strict")
    if len(payload) > MAX_FRAME_BYTES:
        raise ValueError("SIGLUS_LIVE_FRAME_TOO_LARGE")
    return REQUEST_HEADER.pack(sequence, len(payload)) + payload


def encode_response(sequence: int, status: int, translated: str = "") -> bytes:
    if type(sequence) is not int or not 0 <= sequence <= 0xFFFFFFFF:
        raise ValueError("SIGLUS_LIVE_SEQUENCE_INVALID")
    if status not in (0, 1):
        raise ValueError("SIGLUS_LIVE_STATUS_INVALID")
    payload = translated.encode("utf-8", "strict") if status == 0 else b""
    if len(payload) > MAX_FRAME_BYTES:
        raise ValueError("SIGLUS_LIVE_FRAME_TOO_LARGE")
    return RESPONSE_HEADER.pack(sequence, status, len(payload)) + payload


def decode_request(frame: bytes) -> tuple[int, str]:
    if not isinstance(frame, bytes) or len(frame) < REQUEST_HEADER.size:
        raise ValueError("SIGLUS_LIVE_REQUEST_TRUNCATED")
    sequence, size = REQUEST_HEADER.unpack_from(frame)
    if size == 0 or size > MAX_FRAME_BYTES or len(frame) != REQUEST_HEADER.size + size:
        raise ValueError("SIGLUS_LIVE_REQUEST_SIZE_INVALID")
    return sequence, frame[REQUEST_HEADER.size:].decode("utf-8", "strict")


def decode_response(frame: bytes) -> tuple[int, int, str]:
    if not isinstance(frame, bytes) or len(frame) < RESPONSE_HEADER.size:
        raise ValueError("SIGLUS_LIVE_RESPONSE_TRUNCATED")
    sequence, status, size = RESPONSE_HEADER.unpack_from(frame)
    if status not in (0, 1) or size > MAX_FRAME_BYTES or len(frame) != RESPONSE_HEADER.size + size:
        raise ValueError("SIGLUS_LIVE_RESPONSE_SIZE_INVALID")
    if status == 0 and size == 0:
        raise ValueError("SIGLUS_LIVE_RESPONSE_EMPTY")
    text = frame[RESPONSE_HEADER.size:].decode("utf-8", "strict") if size else ""
    return sequence, status, text


def _read_exact(kernel32, handle, size: int) -> bytes:
    from ctypes import byref, create_string_buffer, wintypes
    result = bytearray()
    while len(result) < size:
        buffer = create_string_buffer(size - len(result))
        received = wintypes.DWORD(0)
        ok = kernel32.ReadFile(handle, buffer, len(buffer), byref(received), None)
        if not ok or received.value == 0:
            raise EOFError("SIGLUS_LIVE_PIPE_CLOSED")
        result.extend(buffer.raw[:received.value])
    return bytes(result)


def _write_all(kernel32, handle, payload: bytes) -> None:
    from ctypes import byref, create_string_buffer, wintypes
    offset = 0
    while offset < len(payload):
        part = payload[offset:]
        buffer = create_string_buffer(part)
        written = wintypes.DWORD(0)
        ok = kernel32.WriteFile(handle, buffer, len(part), byref(written), None)
        if not ok or written.value == 0:
            raise EOFError("SIGLUS_LIVE_PIPE_CLOSED")
        offset += written.value


def _connect_pipe(pipe_name: str, timeout_seconds: float):
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE
    )
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.ReadFile.argtypes = (
        wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID
    )
    kernel32.ReadFile.restype = wintypes.BOOL
    kernel32.WriteFile.argtypes = (
        wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID
    )
    kernel32.WriteFile.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.WaitNamedPipeW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD)
    kernel32.WaitNamedPipeW.restype = wintypes.BOOL
    invalid_handle = ctypes.c_void_p(-1).value
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        handle = kernel32.CreateFileW(
            pipe_name, GENERIC_READ | GENERIC_WRITE, 0, None,
            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None
        )
        if handle not in (None, invalid_handle):
            return kernel32, handle
        error = ctypes.get_last_error()
        if error not in (ERROR_PIPE_BUSY, ERROR_FILE_NOT_FOUND):
            raise OSError(error, "SIGLUS_LIVE_PIPE_CONNECT_FAILED")
        kernel32.WaitNamedPipeW(pipe_name, 250)
        time.sleep(0.05)
    raise TimeoutError("SIGLUS_LIVE_PIPE_CONNECT_TIMEOUT")


def run_named_pipe_client(pipe_name: str, translate, connect_timeout: float = 30.0):
    if os.name != "nt" or not isinstance(pipe_name, str) or not pipe_name.startswith("\\\\.\\pipe\\"):
        raise ValueError("SIGLUS_LIVE_PIPE_INVALID")
    kernel32, handle = _connect_pipe(pipe_name, connect_timeout)
    try:
        while True:
            header = _read_exact(kernel32, handle, REQUEST_HEADER.size)
            sequence, size = REQUEST_HEADER.unpack(header)
            if size == 0 or size > MAX_FRAME_BYTES:
                raise ValueError("SIGLUS_LIVE_REQUEST_SIZE_INVALID")
            source = _read_exact(kernel32, handle, size).decode("utf-8", "strict")
            try:
                translated = translate(source)
                response = (
                    encode_response(sequence, 0, translated)
                    if isinstance(translated, str) and translated
                    else encode_response(sequence, 1)
                )
            except Exception:
                response = encode_response(sequence, 1)
            _write_all(kernel32, handle, response)
    except EOFError:
        return
    finally:
        kernel32.CloseHandle(handle)
