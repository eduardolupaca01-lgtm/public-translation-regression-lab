"""Background SIGLUS scene extraction and translation for an active game session."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import time
from pathlib import Path, PurePosixPath
from threading import Event
from typing import Callable


_MAP_HEADER = ["index", "kind", "original", "replacement"]
_SELBTN_PROFILE_ANCHORS = frozenset({
    "Use something she likes",
    "Use something she dislikes",
})

_PCK_HEADER_FIELDS = (
    "header_size",
    "inc_prop_list_ofs", "inc_prop_cnt",
    "inc_prop_name_index_list_ofs", "inc_prop_name_index_cnt",
    "inc_prop_name_list_ofs", "inc_prop_name_cnt",
    "inc_cmd_list_ofs", "inc_cmd_cnt",
    "inc_cmd_name_index_list_ofs", "inc_cmd_name_index_cnt",
    "inc_cmd_name_list_ofs", "inc_cmd_name_cnt",
    "scn_name_index_list_ofs", "scn_name_index_cnt",
    "scn_name_list_ofs", "scn_name_cnt",
    "scn_data_index_list_ofs", "scn_data_index_cnt",
    "scn_data_list_ofs", "scn_data_cnt",
    "scn_data_exe_angou_mod", "original_source_header_size",
)
_PCK_HEADER_SIZE = len(_PCK_HEADER_FIELDS) * 4
_PCK_PAIR = struct.Struct("<ii")


def _pck_header(blob: bytes | bytearray) -> dict:
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < _PCK_HEADER_SIZE:
        raise ValueError("IA_SIGLUS_PCK_HEADER_TRUNCATED")
    values = struct.unpack_from("<" + "i" * len(_PCK_HEADER_FIELDS), blob, 0)
    header = dict(zip(_PCK_HEADER_FIELDS, values))
    if header["header_size"] != _PCK_HEADER_SIZE:
        raise ValueError("IA_SIGLUS_PCK_HEADER_INVALID")
    return header


def _pck_scene_names(blob: bytes | bytearray, header: dict) -> list[str]:
    count = header.get("scn_name_cnt", 0)
    if (count <= 0 or count > 200000 or
            header.get("scn_name_index_cnt") != count or
            header.get("scn_data_index_cnt") != count or
            header.get("scn_data_cnt") != count):
        raise ValueError("IA_SIGLUS_PCK_SCENE_COUNTS_INVALID")
    index_start = header["scn_name_index_list_ofs"]
    name_start = header["scn_name_list_ofs"]
    data_index_start = header["scn_data_index_list_ofs"]
    data_start = header["scn_data_list_ofs"]
    index_end = index_start + count * _PCK_PAIR.size
    if (index_start < _PCK_HEADER_SIZE or index_end > name_start or
            name_start > data_index_start or
            data_index_start + count * _PCK_PAIR.size > data_start or
            data_start > len(blob)):
        raise ValueError("IA_SIGLUS_PCK_SCENE_NAME_BOUNDS_INVALID")
    names = []
    seen = set()
    for index in range(count):
        offset, size = _PCK_PAIR.unpack_from(blob, index_start + index * _PCK_PAIR.size)
        if (offset < 0 or size <= 0 or
                name_start + (offset + size) * 2 > data_index_start):
            raise ValueError("IA_SIGLUS_PCK_SCENE_NAME_ENTRY_INVALID")
        raw = bytes(blob[name_start + offset * 2:name_start + (offset + size) * 2])
        try:
            name = raw.decode("utf-16le", errors="strict")
        except UnicodeDecodeError:
            raise ValueError("IA_SIGLUS_PCK_SCENE_NAME_ENCODING_INVALID") from None
        key = name.casefold()
        if not name or "\0" in name or key in seen:
            raise ValueError("IA_SIGLUS_PCK_SCENE_NAME_DUPLICATE_OR_EMPTY")
        seen.add(key)
        names.append(name)
    return names


def _pck_scene_chunks(blob: bytes | bytearray, header: dict):
    count = header.get("scn_data_cnt", 0)
    if (count <= 0 or count > 200000 or
            header.get("scn_data_index_cnt") != count or
            header.get("scn_name_cnt") != count):
        raise ValueError("IA_SIGLUS_PCK_SCENE_COUNTS_INVALID")
    index_start = header["scn_data_index_list_ofs"]
    data_start = header["scn_data_list_ofs"]
    index_end = index_start + count * _PCK_PAIR.size
    if (index_start < _PCK_HEADER_SIZE or index_end > data_start or
            data_start > len(blob)):
        raise ValueError("IA_SIGLUS_PCK_SCENE_DATA_BOUNDS_INVALID")
    entries = []
    chunks = []
    intervals = []
    for index in range(count):
        offset, size = _PCK_PAIR.unpack_from(blob, index_start + index * _PCK_PAIR.size)
        start = data_start + offset
        end = start + size
        if offset < 0 or size <= 0 or end > len(blob):
            raise ValueError("IA_SIGLUS_PCK_SCENE_DATA_ENTRY_INVALID")
        entries.append((offset, size))
        chunks.append(bytes(blob[start:end]))
        intervals.append((start, end))
    ordered = sorted(intervals)
    if any(ordered[i][0] < ordered[i - 1][1] for i in range(1, len(ordered))):
        raise ValueError("IA_SIGLUS_PCK_SCENE_DATA_OVERLAP")
    return entries, chunks


def _patch_pck_scene_data(original: bytes, partial: bytes) -> tuple[bytes, int]:
    original_header = _pck_header(original)
    partial_header = _pck_header(partial)
    original_names = _pck_scene_names(original, original_header)
    partial_names = _pck_scene_names(partial, partial_header)
    original_entries, original_chunks = _pck_scene_chunks(original, original_header)
    _, partial_chunks = _pck_scene_chunks(partial, partial_header)
    if original_header["scn_data_exe_angou_mod"] != partial_header["scn_data_exe_angou_mod"]:
        raise ValueError("IA_SIGLUS_PCK_SCENE_ENCRYPTION_MODE_MISMATCH")

    original_by_name = {name.casefold(): index for index, name in enumerate(original_names)}
    partial_by_name = {}
    for index, name in enumerate(partial_names):
        key = name.casefold()
        if key not in original_by_name or key in partial_by_name:
            raise ValueError("IA_SIGLUS_PCK_PARTIAL_SCENE_NOT_IN_ORIGINAL")
        partial_by_name[key] = index
    if not partial_by_name:
        raise ValueError("IA_SIGLUS_PCK_PARTIAL_SCENE_EMPTY")

    merged_chunks = list(original_chunks)
    changed = 0
    for key, partial_index in partial_by_name.items():
        original_index = original_by_name[key]
        chunk = partial_chunks[partial_index]
        if chunk != original_chunks[original_index]:
            merged_chunks[original_index] = chunk
            changed += 1
    if changed == 0:
        return bytes(original), 0

    data_start = original_header["scn_data_list_ofs"]
    original_data_end = data_start + max(offset + size for offset, size in original_entries)
    if original_data_end > len(original):
        raise ValueError("IA_SIGLUS_PCK_ORIGINAL_DATA_TRUNCATED")
    prefix = bytearray(original[:data_start])
    index_start = original_header["scn_data_index_list_ofs"]
    data_blob = bytearray()
    for index, chunk in enumerate(merged_chunks):
        _PCK_PAIR.pack_into(prefix, index_start + index * _PCK_PAIR.size,
                            len(data_blob), len(chunk))
        data_blob.extend(chunk)
    tail = bytes(original[original_data_end:])
    patched = bytes(prefix) + bytes(data_blob) + tail

    patched_header = _pck_header(patched)
    if _pck_scene_names(patched, patched_header) != original_names:
        raise ValueError("IA_SIGLUS_PCK_PATCH_SCENE_NAMES_CHANGED")
    _, patched_chunks = _pck_scene_chunks(patched, patched_header)
    for index, expected in enumerate(merged_chunks):
        if patched_chunks[index] != expected:
            raise ValueError("IA_SIGLUS_PCK_PATCH_SCENE_VERIFY_FAILED")
    if not patched.endswith(tail):
        raise ValueError("IA_SIGLUS_PCK_PATCH_ORIGINAL_TAIL_CHANGED")
    return patched, changed


_TEXT_RE = re.compile(r"[A-Za-z\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")
_MAX_CSV_BYTES = 64 * 1024 * 1024
_BATCH_SIZE = 6


def _ordinary_file(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    return not (getattr(path.stat(), "st_file_attributes", 0) & 0x400)


def _ordinary_directory(path: Path) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    return not (getattr(path.stat(), "st_file_attributes", 0) & 0x400)


def _atomic_json(path: Path, payload: dict) -> None:
    if not _ordinary_directory(path.parent) or path.is_symlink():
        raise ValueError("IA_SIGLUS_PREWARM_STATE_PATH_INVALID")
    raw = (json.dumps(payload, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")
    fd, temporary = tempfile.mkstemp(prefix=".prewarm-state-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _sha256_file(path: Path) -> str:
    if not _ordinary_file(path):
        raise ValueError("IA_SIGLUS_PREWARM_SCENE_INVALID")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_name(value: str) -> str:
    result = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    return (result or "scene")[:48]


def _siglus_unescape(value: str) -> str:
    output = []
    index = 0
    while index < len(value):
        if value[index] != "\\" or index + 1 >= len(value):
            output.append(value[index])
            index += 1
            continue
        code = value[index + 1]
        simple = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\"}
        if code in simple:
            output.append(simple[code])
            index += 2
            continue
        if code == "u" and index + 6 <= len(value):
            try:
                first = int(value[index + 2:index + 6], 16)
            except ValueError:
                output.append(value[index:index + 2])
                index += 2
                continue
            if 0xD800 <= first <= 0xDBFF:
                if index + 12 > len(value) or value[index + 6:index + 8] != "\\u":
                    raise ValueError("IA_SIGLUS_PREWARM_SURROGATE_INVALID")
                try:
                    second = int(value[index + 8:index + 12], 16)
                except ValueError:
                    raise ValueError("IA_SIGLUS_PREWARM_SURROGATE_INVALID") from None
                if not 0xDC00 <= second <= 0xDFFF:
                    raise ValueError("IA_SIGLUS_PREWARM_SURROGATE_INVALID")
                output.append(chr(0x10000 + ((first - 0xD800) << 10) + second - 0xDC00))
                index += 12
                continue
            if 0xDC00 <= first <= 0xDFFF:
                raise ValueError("IA_SIGLUS_PREWARM_SURROGATE_INVALID")
            output.append(chr(first))
            index += 6
            continue
        output.append(value[index:index + 2])
        index += 2
    return "".join(output)


def _siglus_escape(value: str) -> str:
    return (value.replace("\\", "\\\\").replace("\r", "\\r")
            .replace("\n", "\\n").replace("\t", "\\t"))


def _map_record_text(row: list[str]) -> tuple[int, str] | None:
    if len(row) < 4 or row[1].strip() not in ("1", "2", "3") or row[2] != row[3]:
        return None
    try:
        original = _siglus_unescape(row[2])
    except ValueError:
        return None
    if not original or len(original) > 100000 or not _TEXT_RE.search(original):
        return None
    return int(row[1].strip()), original


def _read_map_csv(filename: Path) -> list[list[str]]:
    if not _ordinary_file(filename):
        raise ValueError("IA_SIGLUS_PREWARM_MAP_INVALID")
    if filename.stat().st_size > _MAX_CSV_BYTES:
        raise ValueError("IA_SIGLUS_PREWARM_MAP_TOO_LARGE")
    with filename.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    if not rows or rows[0] != _MAP_HEADER or any(len(row) != 4 for row in rows):
        raise ValueError("IA_SIGLUS_PREWARM_MAP_HEADER_INVALID")
    return rows


def _selbtn_anchor_rows(rows: list[list[str]]) -> tuple[set[str], dict[str, str]]:
    found = set()
    observed_kinds = {}
    for row in rows[1:]:
        if len(row) != 4:
            continue
        try:
            source = _siglus_unescape(row[2])
        except ValueError:
            continue
        if source not in _SELBTN_PROFILE_ANCHORS:
            continue
        kind = row[1].strip()
        observed_kinds[source] = kind
        # These two screenshot-confirmed SELBTN labels are choices even in
        # game builds whose text-map exporter labels them as kind 1 or 2.
        if kind in {"1", "2", "3"} and row[2] == row[3]:
            found.add(source)
    return found, observed_kinds


def _write_map_csv(filename: Path, rows: list[list[str]]) -> None:
    if not _ordinary_directory(filename.parent) or filename.is_symlink():
        raise ValueError("IA_SIGLUS_PREWARM_MAP_PATH_INVALID")
    fd, temporary = tempfile.mkstemp(prefix=".translated-map-", dir=filename.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\r\n")
            writer.writerows(rows)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, filename)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _run_cli(cli: Path, arguments: list[str], cwd: Path,
             stop_event: Event, timeout_seconds: float,
             accepted_exit_codes: tuple[int, ...] = (0,)) -> bool:
    if stop_event.is_set() or not _ordinary_file(cli) or not _ordinary_directory(cwd):
        return False
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        process = subprocess.Popen(
            [str(cli), *arguments],
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except (OSError, ValueError):
        return False
    deadline = time.monotonic() + timeout_seconds
    while process.poll() is None:
        if stop_event.wait(0.25):
            try:
                process.terminate()
                process.wait(timeout=3)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
            return False
        if time.monotonic() >= deadline:
            try:
                process.terminate()
                process.wait(timeout=3)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
            return False
    return process.returncode in accepted_exit_codes


def _valid_scene_dat(path: Path) -> bool:
    if not _ordinary_file(path):
        return False
    size = path.stat().st_size
    if size < 132 or size > 64 * 1024 * 1024:
        return False
    try:
        with path.open("rb") as stream:
            header = stream.read(132)
            if len(header) != 132:
                return False
            values = struct.unpack_from("<33i", header, 0)
            header_size, scn_ofs, scn_size, index_ofs, index_count, list_ofs, str_count = values[:7]
            if (header_size != 132 or index_ofs != 132 or
                    index_count < 0 or index_count > 200000 or
                    str_count != index_count or
                    list_ofs != 132 + index_count * _PCK_PAIR.size or
                    scn_ofs < list_ofs or scn_size < 0 or
                    scn_ofs + scn_size > size):
                return False
            index_blob = stream.read(index_count * _PCK_PAIR.size)
            if len(index_blob) != index_count * _PCK_PAIR.size:
                return False
            blob_end_units = (scn_ofs - list_ofs) // 2
            for index in range(index_count):
                offset, length = _PCK_PAIR.unpack_from(index_blob, index * _PCK_PAIR.size)
                if offset < 0 or length < 0 or offset + length > blob_end_units:
                    return False
            return True
    except (OSError, struct.error, ValueError):
        return False


def _extract_scene_dat_files(cli: Path, scene: Path, extract_parent: Path,
                             game_engine: Path, cwd: Path,
                             stop_event: Event, timeout_seconds: float) -> Path | None:
    # siglus-ssu may return 1 when an embedded original-source record fails
    # its own checksum even though every compiled scene DAT was extracted.
    # Accept that recoverable status only after validating every DAT named by
    # the PCK directory; missing or malformed scene data remains fatal.
    if not _run_cli(
        cli, ["-x", str(scene), str(extract_parent), "--angou", str(game_engine)],
        cwd, stop_event, timeout_seconds, accepted_exit_codes=(0, 1),
    ):
        return None
    extracted = _find_extract_dir(extract_parent)
    if extracted is None:
        return None
    try:
        pck_blob = scene.read_bytes()
        scene_names = _pck_scene_names(pck_blob, _pck_header(pck_blob))
    except (OSError, ValueError, struct.error):
        return None
    for name in scene_names:
        relative = PurePosixPath(str(name).replace("\\", "/") + ".dat")
        if (relative.is_absolute() or not relative.parts or
                any(part in ("", ".", "..") or ":" in part for part in relative.parts)):
            return None
        dat_path = extracted.joinpath(*relative.parts)
        if not _valid_scene_dat(dat_path):
            return None
    return extracted


def _find_extract_dir(parent: Path) -> Path | None:
    if not _ordinary_directory(parent):
        return None
    candidates = sorted(
        (item for item in parent.iterdir()
         if item.is_dir() and not item.is_symlink() and item.name.startswith("output_")),
        key=lambda item: item.name.lower(),
    )
    return candidates[0] if len(candidates) == 1 and _ordinary_directory(candidates[0]) else None


def _find_first_scene_dat(root: Path) -> Path | None:
    candidates = []
    for filename in root.rglob("*"):
        if filename.is_dir() or filename.suffix.lower() != ".dat":
            continue
        if filename.name.lower() in ("gameexe.dat", "暗号.dat", "key.dat"):
            continue
        if not _ordinary_file(filename):
            return None
        candidates.append(filename)
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item.stat().st_size, str(item).lower()))


def _dat_contains_selbtn_anchors(path: Path) -> bool:
    if not _valid_scene_dat(path):
        return False
    try:
        raw = path.read_bytes()
        values = struct.unpack_from("<7i", raw, 0)
        _, _, _, index_ofs, index_count, list_ofs, _ = values
        pairs = [
            _PCK_PAIR.unpack_from(raw, index_ofs + index * _PCK_PAIR.size)
            for index in range(index_count)
        ]
    except (OSError, ValueError, struct.error):
        return False
    # Profiles 3, 5 and 8 use an unmasked string table; the other supported
    # profiles use the default 0x7087 per-string XOR multiplier.
    for multiplier in (0x7087, 0):
        found = set()
        for index, (offset, length) in enumerate(pairs):
            if length <= 0 or length > 100000:
                continue
            start = list_ofs + offset * 2
            end = start + length * 2
            if start < list_ofs or end > len(raw):
                continue
            encoded = raw[start:end]
            key = (multiplier * index) & 0xFFFF
            if key:
                mask = struct.pack("<H", key) * length
                decoded = bytes(left ^ right for left, right in zip(encoded, mask))
            else:
                decoded = encoded
            try:
                value = decoded.decode("utf-16le", "surrogatepass")
            except UnicodeDecodeError:
                continue
            if value in _SELBTN_PROFILE_ANCHORS:
                found.add(value)
                if found == _SELBTN_PROFILE_ANCHORS:
                    return True
    return False


def _find_selbtn_probe_dat(root: Path) -> Path | None:
    """Find a scene DAT containing both known SELBTN strings without relying on embedded sources."""
    candidates = []
    for dat in root.rglob("*"):
        if dat.is_dir() or dat.suffix.lower() != ".dat":
            continue
        if dat.name.casefold() in {"gameexe.dat", "暗号.dat", "key.dat"}:
            continue
        if _dat_contains_selbtn_anchors(dat):
            candidates.append(dat)
    if not candidates:
        return None
    return min(candidates, key=lambda item: (item.stat().st_size, str(item).lower()))


def _detect_profile_from_roundtrip(cli: Path, scene: Path, work: Path,
                                   stop_event: Event) -> int | None:
    """Use siglus-ssu's embedded-source round-trip test instead of guessing."""
    report = work / "siglus-profile-test.json"
    if report.exists():
        if not _ordinary_file(report):
            return None
        report.unlink()
    _run_cli(
        cli,
        ["test", "--serial", "--report-json", str(report), str(scene)],
        work, stop_event, 900,
    )
    if stop_event.is_set() or not _ordinary_file(report):
        return None
    if report.stat().st_size > 1024 * 1024:
        return None
    try:
        payload = json.loads(report.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    results = payload.get("results") if isinstance(payload, dict) else None
    if not isinstance(results, list):
        return None
    for result in results:
        if not isinstance(result, dict):
            continue
        reported_path = str(result.get("path", "")).replace("\\", "/")
        if reported_path.rsplit("/", 1)[-1].casefold() != scene.name.casefold():
            continue
        if result.get("status") not in {"EXACT", "PAYLOAD_SAME"}:
            continue
        profile = result.get("profile")
        if isinstance(profile, int) and not isinstance(profile, bool) and 0 <= profile <= 11:
            return profile
    return None


def _patch_manifest_path(patch_root: Path) -> Path:
    return patch_root / "scene-patches.json"


def _atomic_replace_bytes(destination: Path, content: bytes, mode: int) -> None:
    if not _ordinary_directory(destination.parent) or destination.is_symlink():
        raise ValueError("IA_SIGLUS_PATCH_DESTINATION_INVALID")
    fd, temporary = tempfile.mkstemp(prefix=".ia-siglus-pck-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        try:
            os.chmod(destination, mode | stat.S_IWRITE)
        except OSError:
            pass
        os.replace(temporary, destination)
        os.chmod(destination, mode)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def restore_siglus_prelaunch(*, patch_root: Path, game_root: Path) -> dict:
    """Restore reversible Scene*.pck patches, including after an interrupted launch."""
    patch_root = Path(patch_root)
    game_root = Path(game_root)
    if not _ordinary_directory(game_root):
        raise ValueError("IA_SIGLUS_PATCH_GAME_ROOT_INVALID")
    if not patch_root.exists():
        return {"restored_scenes": 0}
    if not _ordinary_directory(patch_root):
        raise ValueError("IA_SIGLUS_PATCH_ROOT_INVALID")
    manifest_path = _patch_manifest_path(patch_root)
    if not _ordinary_file(manifest_path):
        return {"restored_scenes": 0}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("IA_SIGLUS_PATCH_MANIFEST_INVALID") from None
    expected_root = str(game_root.resolve()).casefold()
    if (manifest.get("schema") != "ia-siglus-live-scene-patches-v1" or
            str(manifest.get("game_root", "")).casefold() != expected_root or
            not isinstance(manifest.get("entries"), list)):
        raise ValueError("IA_SIGLUS_PATCH_MANIFEST_INVALID")

    restored = 0
    for entry in reversed(manifest["entries"]):
        if not isinstance(entry, dict):
            raise ValueError("IA_SIGLUS_PATCH_ENTRY_INVALID")
        scene_name = entry.get("scene")
        backup_relative = entry.get("backup")
        original_sha = entry.get("original_sha256")
        patched_sha = entry.get("patched_sha256")
        if (not isinstance(scene_name, str) or
                Path(scene_name).name != scene_name or
                not scene_name.lower().startswith("scene") or
                not scene_name.lower().endswith(".pck") or
                not isinstance(backup_relative, str) or "\\" in backup_relative):
            raise ValueError("IA_SIGLUS_PATCH_ENTRY_INVALID")
        relative = PurePosixPath(backup_relative)
        if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
            raise ValueError("IA_SIGLUS_PATCH_BACKUP_PATH_INVALID")
        if (not isinstance(original_sha, str) or len(original_sha) != 64 or
                not isinstance(patched_sha, str) or len(patched_sha) != 64):
            raise ValueError("IA_SIGLUS_PATCH_HASH_INVALID")
        scene = game_root / scene_name
        backup = patch_root.joinpath(*relative.parts)
        try:
            if not backup.resolve().is_relative_to(patch_root.resolve()):
                raise ValueError("IA_SIGLUS_PATCH_BACKUP_PATH_INVALID")
        except OSError:
            raise ValueError("IA_SIGLUS_PATCH_BACKUP_PATH_INVALID") from None
        if not _ordinary_file(scene) or not _ordinary_file(backup):
            raise ValueError("IA_SIGLUS_PATCH_FILE_MISSING")
        if _sha256_file(backup) != original_sha:
            raise ValueError("IA_SIGLUS_PATCH_BACKUP_HASH_MISMATCH")
        current_sha = _sha256_file(scene)
        if current_sha == original_sha:
            continue
        if current_sha != patched_sha:
            raise ValueError("IA_SIGLUS_PATCH_RESTORE_CONFLICT")
        mode = stat.S_IMODE(backup.stat().st_mode)
        _atomic_replace_bytes(scene, backup.read_bytes(), mode)
        if _sha256_file(scene) != original_sha:
            raise ValueError("IA_SIGLUS_PATCH_RESTORE_VERIFY_FAILED")
        restored += 1

    manifest_path.unlink()
    return {"restored_scenes": restored}


def _safe_map_relative(value: str) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("IA_SIGLUS_PATCH_MAP_PATH_INVALID")
    relative = PurePosixPath(value)
    if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
        raise ValueError("IA_SIGLUS_PATCH_MAP_PATH_INVALID")
    return Path(*relative.parts)


def _patch_scene_pck(*, scene: Path, scene_sha: str, map_dir: Path,
                     cli: Path, game_engine: Path, cache_root: Path,
                     patch_root: Path, only_kinds: set[int],
                     stop_event: Event) -> dict | None:
    if not _scene_map_complete(map_dir, scene_sha) or not _ordinary_file(scene):
        raise ValueError("IA_SIGLUS_PATCH_SCENE_MAP_INVALID")
    marker = json.loads((map_dir / "complete.json").read_text(encoding="ascii"))
    profile = marker.get("profile")
    map_names = marker.get("maps")
    if (not isinstance(profile, int) or profile < 0 or profile > 11 or
            not isinstance(map_names, list)):
        raise ValueError("IA_SIGLUS_PATCH_SCENE_PROFILE_INVALID")

    original = scene.read_bytes()
    if hashlib.sha256(original).hexdigest() != scene_sha:
        raise ValueError("IA_SIGLUS_PATCH_SCENE_CHANGED_DURING_PREPARATION")
    original_header = _pck_header(original)
    scene_names = _pck_scene_names(original, original_header)
    scene_keys = {name.casefold() for name in scene_names}

    work = Path(tempfile.mkdtemp(prefix=".siglus-pck-patch-", dir=cache_root))
    try:
        extract_parent = work / "extract"
        extract_parent.mkdir(mode=0o700)
        extracted = _extract_scene_dat_files(
            cli, scene, extract_parent, game_engine, work, stop_event, 900
        )
        if extracted is None:
            raise RuntimeError("IA_SIGLUS_PATCH_SCENE_EXTRACT_FAILED")

        partial_input = work / "partial"
        partial_input.mkdir(mode=0o700)
        expected_translations = set()
        changed_strings = 0
        changed_dat_files = 0
        for map_name in map_names:
            relative_map = _safe_map_relative(map_name)
            if not str(relative_map).lower().endswith(".dat.csv"):
                continue
            dat_relative = Path(str(relative_map)[:-4])
            if dat_relative.stem.casefold() not in scene_keys:
                continue
            source_map = map_dir / relative_map
            source_dat = extracted / dat_relative
            if not _ordinary_file(source_map) or not _ordinary_file(source_dat):
                raise ValueError("IA_SIGLUS_PATCH_SCENE_DAT_MAP_MISSING")
            rows = _read_map_csv(source_map)
            filtered = [rows[0]]
            file_changed = 0
            for row in rows[1:]:
                copy_row = list(row)
                try:
                    kind = int(row[1].strip())
                except (ValueError, IndexError):
                    kind = -1
                try:
                    source_text = _siglus_unescape(row[2])
                    translated_text = _siglus_unescape(row[3])
                except (ValueError, IndexError):
                    source_text = translated_text = ""
                # Keep all unrelated dialogue/name records untouched, while
                # always patching the two confirmed SELBTN option labels.
                force_choice = source_text in _SELBTN_PROFILE_ANCHORS
                if kind not in only_kinds and not force_choice:
                    copy_row[3] = copy_row[2]
                elif source_text and translated_text and source_text != translated_text:
                    file_changed += 1
                    expected_translations.add(translated_text)
                filtered.append(copy_row)
            if file_changed == 0:
                continue
            target_dat = partial_input / dat_relative
            target_dat.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_dat, target_dat)
            _write_map_csv(Path(str(target_dat) + ".csv"), filtered)
            changed_dat_files += 1
            changed_strings += file_changed

        if changed_dat_files == 0:
            return None
        if stop_event.is_set():
            raise RuntimeError("IA_SIGLUS_PATCH_CANCELLED")
        if not _run_cli(
            cli,
            ["--const-profile", str(profile), "-m", "--apply",
             str(partial_input), "--angou", str(game_engine)],
            work, stop_event, 900,
        ):
            raise RuntimeError("IA_SIGLUS_PATCH_TEXTMAP_APPLY_FAILED")

        partial_pck = work / "translated-scenes.partial.pck"
        if not _run_cli(
            cli,
            ["--const-profile", str(profile), "-c", "--dat-repack",
             str(partial_input), str(partial_pck), "--angou", str(game_engine)],
            work, stop_event, 1800,
        ) or not _ordinary_file(partial_pck):
            raise RuntimeError("IA_SIGLUS_PATCH_PARTIAL_PCK_COMPILE_FAILED")

        patched, changed_scenes = _patch_pck_scene_data(original, partial_pck.read_bytes())
        if changed_scenes <= 0:
            raise RuntimeError("IA_SIGLUS_PATCH_NO_SCENE_CHUNKS_CHANGED")

        verify_pck = work / "verified-merged.pck"
        verify_pck.write_bytes(patched)
        verify_parent = work / "verify"
        verify_parent.mkdir(mode=0o700)
        if not _run_cli(cli, ["-x", str(verify_pck), str(verify_parent),
                              "--angou", str(game_engine)],
                        work, stop_event, 900):
            raise RuntimeError("IA_SIGLUS_PATCH_VERIFY_EXTRACT_FAILED")
        verified_extract = _find_extract_dir(verify_parent)
        if verified_extract is None or not _run_cli(
            cli,
            ["--const-profile", str(profile), "-m", str(verified_extract),
             "--angou", str(game_engine)],
            work, stop_event, 900,
        ):
            raise RuntimeError("IA_SIGLUS_PATCH_VERIFY_TEXTMAP_FAILED")
        verified_texts = set()
        for verify_csv in verified_extract.rglob("*.dat.csv"):
            if not _ordinary_file(verify_csv):
                continue
            for row in _read_map_csv(verify_csv)[1:]:
                try:
                    verified_texts.add(_siglus_unescape(row[2]))
                    verified_texts.add(_siglus_unescape(row[3]))
                except (ValueError, IndexError):
                    continue
        missing = expected_translations - verified_texts
        if missing:
            raise RuntimeError("IA_SIGLUS_PATCH_VERIFY_TRANSLATIONS_MISSING")

        patch_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not _ordinary_directory(patch_root):
            raise ValueError("IA_SIGLUS_PATCH_ROOT_INVALID")
        backup_dir = patch_root / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not _ordinary_directory(backup_dir):
            raise ValueError("IA_SIGLUS_PATCH_BACKUP_DIR_INVALID")
        backup_name = f"{scene.name}.{scene_sha[:16]}.bak"
        backup = backup_dir / backup_name
        if backup.exists():
            if not _ordinary_file(backup) or _sha256_file(backup) != scene_sha:
                raise ValueError("IA_SIGLUS_PATCH_BACKUP_COLLISION")
        else:
            shutil.copy2(scene, backup)
        patched_sha = hashlib.sha256(patched).hexdigest()
        manifest_path = _patch_manifest_path(patch_root)
        if _ordinary_file(manifest_path):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise ValueError("IA_SIGLUS_PATCH_MANIFEST_INVALID") from None
        else:
            manifest = {
                "schema": "ia-siglus-live-scene-patches-v1",
                "game_root": str(game_engine.parent.resolve()),
                "entries": [],
            }
        if (manifest.get("schema") != "ia-siglus-live-scene-patches-v1" or
                str(manifest.get("game_root", "")).casefold() !=
                str(game_engine.parent.resolve()).casefold() or
                not isinstance(manifest.get("entries"), list)):
            raise ValueError("IA_SIGLUS_PATCH_MANIFEST_INVALID")
        if any(isinstance(item, dict) and
               str(item.get("scene", "")).casefold() == scene.name.casefold()
               for item in manifest["entries"]):
            raise ValueError("IA_SIGLUS_PATCH_DUPLICATE_SCENE")
        backup_relative = f"backups/{backup_name}"
        entry = {
            "scene": scene.name,
            "backup": backup_relative,
            "original_sha256": scene_sha,
            "patched_sha256": patched_sha,
            "patched_strings": changed_strings,
            "patched_texts": sorted(expected_translations),
            "state": "prepared",
        }
        manifest["entries"].append(entry)
        manifest["patched_scenes"] = len(manifest["entries"])
        manifest["patched_strings"] = sum(
            int(item.get("patched_strings", 0))
            for item in manifest["entries"] if isinstance(item, dict)
        )
        _atomic_json(manifest_path, manifest)

        if _sha256_file(scene) != scene_sha:
            raise RuntimeError("IA_SIGLUS_PATCH_SCENE_CHANGED_BEFORE_REPLACE")
        original_mode = stat.S_IMODE(scene.stat().st_mode)
        _atomic_replace_bytes(scene, patched, original_mode)
        if _sha256_file(scene) != patched_sha:
            raise RuntimeError("IA_SIGLUS_PATCH_SCENE_REPLACE_VERIFY_FAILED")
        entry["state"] = "applied"
        _atomic_json(manifest_path, manifest)
        return {
            "patched_scenes": 1,
            "patched_strings": changed_strings,
            "patched_texts": sorted(expected_translations),
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _scene_map_complete(map_dir: Path, scene_sha: str) -> bool:
    marker = map_dir / "complete.json"
    if not _ordinary_directory(map_dir) or not _ordinary_file(marker):
        return False
    try:
        payload = json.loads(marker.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return False
    profile = payload.get("profile")
    profile_validation = payload.get("profile_validation")
    choice_anchor_count = payload.get("choice_anchor_count")
    if (payload.get("schema") != "ia-siglus-live-scene-maps-v3" or
            payload.get("sha256") != scene_sha or
            profile_validation not in {"selbtn-anchor-ranked-v2", "roundtrip-v1"} or
            not isinstance(profile, int) or isinstance(profile, bool) or
            not 0 <= profile <= 11 or
            not isinstance(choice_anchor_count, int) or
            not 0 <= choice_anchor_count <= len(_SELBTN_PROFILE_ANCHORS) or
            (profile_validation == "selbtn-anchor-v1" and
             choice_anchor_count != len(_SELBTN_PROFILE_ANCHORS))):
        return False
    maps = payload.get("maps")
    return (isinstance(maps, list) and bool(maps) and
            all(isinstance(name, str) and _ordinary_file(map_dir / name) and
                (map_dir / name).suffix.lower() == ".csv" for name in maps))


def _prepare_scene_maps(scene: Path, scene_sha: str, map_dir: Path,
                        cli: Path, game_engine: Path, cache_root: Path,
                        stop_event: Event) -> bool:
    if map_dir.exists():
        if not _ordinary_directory(map_dir):
            return False
        shutil.rmtree(map_dir)
    map_dir.mkdir(parents=True, mode=0o700)
    work = Path(tempfile.mkdtemp(prefix=".siglus-scene-", dir=cache_root))
    try:
        extract_parent = work / "extract"
        extract_parent.mkdir(mode=0o700)
        extracted = _extract_scene_dat_files(
            cli, scene, extract_parent, game_engine, work, stop_event, 900
        )
        if extracted is None:
            return False

        # A non-empty CSV is not proof of a valid engine profile. When the
        # known SELBTN probe pair is present, evaluate every candidate profile
        # and prefer the one that exposes the largest number of valid kind-3
        # choice records. Some profiles decode the two probe labels as kind 1
        # or 2; accepting the first match can therefore hide the real choice
        # table and leave every other option untranslated.
        anchor_sample = _find_selbtn_probe_dat(extracted)
        sample = anchor_sample or _find_first_scene_dat(extracted)
        if sample is None:
            return False
        sample_csv = Path(str(sample) + ".csv")
        selected_profile = None
        profile_validation = "selbtn-anchor-ranked-v2" if anchor_sample else "roundtrip-v1"
        if anchor_sample is not None:
            profile_deadline = time.monotonic() + 60
            candidates = []
            for profile in range(12):
                if stop_event.is_set():
                    return False
                remaining = profile_deadline - time.monotonic()
                if remaining <= 0:
                    break
                if sample_csv.exists():
                    if not _ordinary_file(sample_csv):
                        return False
                    sample_csv.unlink()
                ok = _run_cli(
                    cli,
                    ["--const-profile", str(profile), "-m", str(sample),
                     "--angou", str(game_engine)],
                    work, stop_event, remaining,
                )
                if not ok:
                    continue
                try:
                    rows = _read_map_csv(sample_csv)
                    found, observed_kinds = _selbtn_anchor_rows(rows)
                    if found != _SELBTN_PROFILE_ANCHORS:
                        continue
                    valid_type3 = sum(
                        1 for row in rows[1:]
                        if (parsed := _map_record_text(row)) is not None and parsed[0] == 3
                    )
                    anchor_type3 = sum(
                        1 for kind in observed_kinds.values() if kind == "3"
                    )
                    candidates.append((valid_type3, anchor_type3, profile))
                except (OSError, ValueError):
                    continue

            if candidates:
                best_score = max((item[0], item[1]) for item in candidates)
                tied = [item for item in candidates if (item[0], item[1]) == best_score]
                if len(tied) > 1 or best_score[0] == 0:
                    roundtrip_profile = _detect_profile_from_roundtrip(
                        cli, scene, work, stop_event
                    )
                    if any(item[2] == roundtrip_profile for item in candidates):
                        selected_profile = roundtrip_profile
                if selected_profile is None:
                    selected_profile = max(
                        candidates, key=lambda item: (item[0], item[1], -item[2])
                    )[2]
        if selected_profile is None:
            selected_profile = _detect_profile_from_roundtrip(
                cli, scene, work, stop_event
            )
            profile_validation = "roundtrip-v1"
        if selected_profile is None or stop_event.is_set():
            return False
        if sample_csv.exists():
            if not _ordinary_file(sample_csv):
                return False
            sample_csv.unlink()
        if not _run_cli(
            cli,
            ["--const-profile", str(selected_profile), "-m", str(extracted),
             "--angou", str(game_engine)],
            work, stop_event, 900,
        ):
            return False
        map_paths = sorted(
            (path for path in extracted.rglob("*")
             if path.is_file() and path.name.lower().endswith(".dat.csv")),
            key=lambda item: str(item).lower(),
        )
        if not map_paths:
            return False
        relative_maps = []
        choice_anchors_found = set()
        for source in map_paths:
            if not _ordinary_file(source):
                return False
            rows = _read_map_csv(source)
            found, _ = _selbtn_anchor_rows(rows)
            choice_anchors_found.update(found)
            relative = source.relative_to(extracted)
            destination = map_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            relative_maps.append(relative.as_posix())
        if (anchor_sample is not None and
                not _SELBTN_PROFILE_ANCHORS.issubset(choice_anchors_found)):
            return False
        _atomic_json(map_dir / "complete.json", {
            "schema": "ia-siglus-live-scene-maps-v3",
            "scene": scene.name,
            "sha256": scene_sha,
            "profile": selected_profile,
            "profile_validation": profile_validation,
            "choice_anchor_count": len(choice_anchors_found),
            "maps": relative_maps,
        })
        return True
    finally:
        shutil.rmtree(work, ignore_errors=True)


def prewarm_siglus_scenes(*, cli: Path, game_engine: Path, cache_root: Path,
                          live_root: Path, nonce: str, memory, neural,
                          translate_batch: Callable, quality: Callable,
                          stop_event: Event,
                          refresh_snapshot: Callable[[], int],
                          on_progress: Callable[[dict], None] | None = None,
                          only_kinds: set[int] | None = None,
                          patch_scene_pcks: bool = False,
                          patch_root: Path | None = None) -> dict:
    """Extract Scene*.pck maps, translate selected records, and optionally patch reversibly.

    Work is resumable. Extracted maps and checkpoints live under the translation
    cache. In patch mode, only selected record kinds are rebuilt into the original
    scene packages after every pending translation passes validation; SHA-256
    backups are retained for restoration on game exit or next launch.
    """
    if (not _ordinary_file(cli) or not _ordinary_file(game_engine) or
            not _ordinary_directory(cache_root) or not _ordinary_directory(live_root)):
        raise ValueError("IA_SIGLUS_PREWARM_INPUT_INVALID")
    if (only_kinds is not None and
            (not isinstance(only_kinds, set) or not only_kinds or
             not only_kinds.issubset({1, 2, 3}))):
        raise ValueError("IA_SIGLUS_PREWARM_KIND_FILTER_INVALID")
    if patch_scene_pcks and (only_kinds is None or not only_kinds or patch_root is None):
        raise ValueError("IA_SIGLUS_PREWARM_PATCH_MODE_INVALID")
    if patch_scene_pcks:
        patch_root = Path(patch_root)
        patch_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not _ordinary_directory(patch_root):
            raise ValueError("IA_SIGLUS_PREWARM_PATCH_ROOT_INVALID")
    scene_paths = sorted(
        (path for path in game_engine.parent.iterdir()
         if path.name.lower().startswith("scene") and path.suffix.lower() == ".pck"),
        key=lambda item: item.name.lower(),
    )
    if not scene_paths:
        raise ValueError("IA_SIGLUS_PREWARM_SCENES_NOT_FOUND")
    prewarm_root = cache_root / "prewarm-maps"
    prewarm_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not _ordinary_directory(prewarm_root):
        raise ValueError("IA_SIGLUS_PREWARM_CACHE_INVALID")

    scene_info = []
    for index, scene in enumerate(scene_paths):
        digest = _sha256_file(scene)
        map_dir = prewarm_root / (
            f"{index:02d}-{_safe_name(scene.stem)}-{digest[:12]}"
        )
        scene_info.append((scene, digest, map_dir))

    kind_key = "all" if only_kinds is None else "k" + "".join(
        str(kind) for kind in sorted(only_kinds)
    )
    patch_key = "pck" if patch_scene_pcks else "cache"
    complete_marker = prewarm_root / f"prewarm-complete-{kind_key}-{patch_key}.json"
    expected_scenes = [{"name": scene.name, "sha256": digest}
                       for scene, digest, _ in scene_info]
    if _ordinary_file(complete_marker):
        try:
            previous = json.loads(complete_marker.read_text(encoding="ascii"))
        except (OSError, ValueError):
            previous = {}
        if (not patch_scene_pcks and
                previous.get("schema") == "ia-siglus-live-prewarm-v2" and
                previous.get("scenes") == expected_scenes and
                previous.get("only_kinds") == (sorted(only_kinds) if only_kinds else None) and
                all(_scene_map_complete(map_dir, digest)
                    for _, digest, map_dir in scene_info)):
            return {
                "complete": True, "scenes_total": len(scene_info),
                "scenes_done": len(scene_info),
                "texts_total": int(previous.get("texts_total", 0)),
                "texts_translated": int(previous.get("texts_translated", 0)),
                "rejected": int(previous.get("rejected", 0)),
                "choice_sources_found": list(previous.get("choice_sources_found", [])),
            }

    scenes_done = 0
    for index, (scene, digest, map_dir) in enumerate(scene_info):
        if stop_event.is_set():
            break
        if not _scene_map_complete(map_dir, digest):
            if on_progress:
                on_progress({
                    "phase": "extracting", "scenes_total": len(scene_info),
                    "scenes_done": scenes_done, "scene": scene.name,
                    "texts_total": 0, "texts_done": 0,
                })
            if not _prepare_scene_maps(
                scene, digest, map_dir, cli, game_engine, cache_root, stop_event
            ):
                continue
        scenes_done += 1

    if stop_event.is_set():
        return {
            "complete": False, "scenes_total": len(scene_info),
            "scenes_done": scenes_done, "texts_total": 0,
            "texts_translated": 0, "rejected": 0,
        }

    # Translate every successfully exported scene even if another PCK needs
    # a retry on the next launch; completed scene maps remain checkpointed.
    map_files = []
    references = []
    choice_sources_found = set()
    choice_records_total = 0
    choice_pending_total = 0
    next_id = 1
    scene_map_keys = {}
    if patch_scene_pcks:
        for scene, _, _ in scene_info:
            pck_blob = scene.read_bytes()
            scene_map_keys[scene.name.casefold()] = {
                name.casefold() for name in _pck_scene_names(
                    pck_blob, _pck_header(pck_blob)
                )
            }
    for scene, _, map_dir in scene_info:
        allowed_scene_names = scene_map_keys.get(scene.name.casefold())
        for filename in sorted(
            (path for path in map_dir.rglob("*")
             if path.is_file() and path.name.lower().endswith(".dat.csv") and
             (allowed_scene_names is None or
              Path(str(path.name)[:-4]).stem.casefold() in allowed_scene_names)),
            key=lambda item: str(item).lower(),
        ):
            records = _read_map_csv(filename)
            file_index = len(map_files)
            map_files.append({"filename": filename, "records": records, "changed": False})
            for row_index in range(1, len(records)):
                row = records[row_index]
                if len(row) == 4:
                    try:
                        choice_source = _siglus_unescape(row[2]).strip()
                        choice_kind = row[1].strip()
                        if (choice_source and choice_kind in {"1", "2", "3"} and
                                (choice_kind == "3" or
                                 choice_source in _SELBTN_PROFILE_ANCHORS)):
                            choice_records_total += 1
                    except ValueError:
                        pass
                parsed = _map_record_text(row)
                if parsed is None:
                    continue
                kind, source = parsed
                # General choices use kind 3. The two confirmed SELBTN
                # labels are explicit exceptions because some builds export
                # them as dialogue/name records (kind 1/2).
                is_choice = kind == 3 or source in _SELBTN_PROFILE_ANCHORS
                if (only_kinds is not None and kind not in only_kinds and
                        source not in _SELBTN_PROFILE_ANCHORS):
                    continue
                if is_choice:
                    choice_pending_total += 1
                references.append({
                    "file_index": file_index, "row": row_index,
                    "id": next_id, "kind": kind, "text": source,
                })
                if source in _SELBTN_PROFILE_ANCHORS:
                    choice_sources_found.add(source)
                next_id += 1

    # General choices are discovered by kind 3, regardless of wording.
    # The two screenshot-confirmed SELBTN labels are explicit exceptions for
    # builds that export those controls as kind 1 or 2. All other records keep
    # the kind-3 gate. Preserve scene/map order and use the same OPUS/cache path.
    references.sort(key=lambda item: (item["file_index"], item["row"]))
    texts_total = len(references)
    translated_total = 0
    rejected_total = 0
    texts_done = 0
    changed_files = set()
    last_snapshot = time.monotonic()
    failed = False

    def persist_changed() -> None:
        for file_index in tuple(changed_files):
            state = map_files[file_index]
            _write_map_csv(state["filename"], state["records"])
            changed_files.discard(file_index)

    for offset in range(0, len(references), _BATCH_SIZE):
        if stop_event.is_set():
            break
        batch_refs = references[offset:offset + _BATCH_SIZE]
        items = [{"id": item["id"], "text": item["text"]} for item in batch_refs]
        try:
            results = translate_batch(neural, memory, items)
        except Exception:
            failed = True
            break
        if not isinstance(results, list) or len(results) != len(batch_refs):
            failed = True
            break
        for item, result in zip(batch_refs, results):
            texts_done += 1
            if (not isinstance(result, dict) or result.get("error") or
                    not isinstance(result.get("translated"), str) or
                    not result["translated"]):
                rejected_total += 1
                continue
            state = map_files[item["file_index"]]
            state["records"][item["row"]][3] = _siglus_escape(result["translated"])
            state["changed"] = True
            changed_files.add(item["file_index"])
            translated_total += 1

        now = time.monotonic()
        if (offset // _BATCH_SIZE + 1) % 20 == 0 or now - last_snapshot >= 15:
            persist_changed()
            refresh_snapshot()
            last_snapshot = now
            if on_progress:
                on_progress({
                    "phase": "translating", "scenes_total": len(scene_info),
                    "scenes_done": scenes_done, "texts_total": texts_total,
                    "texts_done": texts_done, "texts_translated": translated_total,
                    "rejected": rejected_total,
                })
        # Give render-thread requests a chance to acquire the model lock.
        time.sleep(0.005)

    persist_changed()
    refresh_snapshot()
    choice_patchable_total = 0
    for state in map_files:
        for row in state["records"][1:]:
            if len(row) != 4:
                continue
            try:
                kind = row[1].strip()
                source_text = _siglus_unescape(row[2]).strip()
                translated_text = _siglus_unescape(row[3]).strip()
            except ValueError:
                continue
            is_choice = kind == "3" or source_text in _SELBTN_PROFILE_ANCHORS
            if (is_choice and source_text and translated_text and
                    source_text != translated_text):
                choice_patchable_total += 1
    choices_ready = (
        rejected_total == 0 and choice_records_total > 0 and
        (choice_patchable_total > 0 or choice_pending_total == 0)
    )
    complete = (not stop_event.is_set() and not failed and
                scenes_done == len(scene_info) and
                (not patch_scene_pcks or choices_ready))
    patched_scenes = 0
    patched_strings = 0
    patched_texts = set()
    if patch_scene_pcks and complete and choice_patchable_total > 0:
        for scene, digest, map_dir in scene_info:
            if stop_event.is_set():
                complete = False
                break
            if on_progress:
                on_progress({
                    "phase": "patching", "scenes_total": len(scene_info),
                    "scenes_done": patched_scenes, "scene": scene.name,
                    "texts_total": texts_total, "texts_done": texts_done,
                    "texts_translated": translated_total,
                })
            patch_result = _patch_scene_pck(
                scene=scene, scene_sha=digest, map_dir=map_dir,
                cli=cli, game_engine=game_engine, cache_root=cache_root,
                patch_root=patch_root, only_kinds=only_kinds,
                stop_event=stop_event,
            )
            if patch_result:
                patched_scenes += int(patch_result["patched_scenes"])
                patched_strings += int(patch_result["patched_strings"])
                patched_texts.update(patch_result.get("patched_texts", []))
        if (choice_records_total <= 0 or choice_patchable_total <= 0 or
                patched_scenes <= 0 or patched_strings != choice_patchable_total):
            complete = False

    summary = {
        "complete": complete, "scenes_total": len(scene_info),
        "scenes_done": scenes_done, "texts_total": texts_total,
        "texts_translated": translated_total, "rejected": rejected_total,
        "patched_scenes": patched_scenes, "patched_strings": patched_strings,
        "patched_texts": sorted(patched_texts),
        "choice_records_total": choice_records_total,
        "choice_pending_total": choice_pending_total,
        "choice_patchable_total": choice_patchable_total,
        "choice_sources_found": sorted(choice_sources_found),
    }
    if complete:
        _atomic_json(complete_marker, {
            "schema": "ia-siglus-live-prewarm-v2",
            "scenes": expected_scenes,
            "only_kinds": sorted(only_kinds) if only_kinds else None,
            "patch_scene_pcks": patch_scene_pcks,
            "texts_total": texts_total,
            "texts_translated": translated_total,
            "rejected": rejected_total,
            "patched_scenes": patched_scenes,
            "patched_strings": patched_strings,
            "choice_records_total": choice_records_total,
            "choice_pending_total": choice_pending_total,
            "choice_patchable_total": choice_patchable_total,
            "choice_sources_found": sorted(choice_sources_found),
        })
    if on_progress:
        on_progress({
            "phase": "complete" if complete else "partial",
            "scenes_total": len(scene_info), "scenes_done": scenes_done,
            "texts_total": texts_total, "texts_done": texts_done,
            "texts_translated": translated_total, "rejected": rejected_total,
        })
    return summary
