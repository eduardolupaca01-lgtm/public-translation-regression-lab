"""Background SIGLUS scene extraction and translation for an active game session."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
from pathlib import Path
from threading import Event
from typing import Callable


_MAP_HEADER = ["index", "kind", "original", "replacement"]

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
             stop_event: Event, timeout_seconds: float) -> bool:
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
    return process.returncode == 0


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


def _scene_map_complete(map_dir: Path, scene_sha: str) -> bool:
    marker = map_dir / "complete.json"
    if not _ordinary_directory(map_dir) or not _ordinary_file(marker):
        return False
    try:
        payload = json.loads(marker.read_text(encoding="ascii"))
    except (OSError, ValueError):
        return False
    if (payload.get("schema") != "ia-siglus-live-scene-maps-v1" or
            payload.get("sha256") != scene_sha):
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
        if not _run_cli(cli, ["-x", str(scene), str(extract_parent),
                              "--angou", str(game_engine)],
                        work, stop_event, 900):
            return False
        extracted = _find_extract_dir(extract_parent)
        if extracted is None:
            return False
        sample = _find_first_scene_dat(extracted)
        if sample is None:
            return False
        sample_csv = Path(str(sample) + ".csv")
        selected_profile = None
        profile_deadline = time.monotonic() + 60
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
                if len(_read_map_csv(sample_csv)) > 1:
                    selected_profile = profile
                    break
            except (OSError, ValueError):
                pass
        if selected_profile is None or stop_event.is_set():
            return False
        if sample_csv.exists():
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
        for source in map_paths:
            if not _ordinary_file(source):
                return False
            relative = source.relative_to(extracted)
            destination = map_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            relative_maps.append(relative.as_posix())
        _atomic_json(map_dir / "complete.json", {
            "schema": "ia-siglus-live-scene-maps-v1",
            "scene": scene.name,
            "sha256": scene_sha,
            "profile": selected_profile,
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
                          on_progress: Callable[[dict], None] | None = None) -> dict:
    """Extract original Scene*.pck files and translate their CSV maps off-thread.

    Work is game-local and resumable. It only reads the original PCK files;
    extracted maps and checkpoints live under the external translation cache.
    """
    if (not _ordinary_file(cli) or not _ordinary_file(game_engine) or
            not _ordinary_directory(cache_root) or not _ordinary_directory(live_root)):
        raise ValueError("IA_SIGLUS_PREWARM_INPUT_INVALID")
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

    complete_marker = prewarm_root / "prewarm-complete.json"
    expected_scenes = [{"name": scene.name, "sha256": digest}
                       for scene, digest, _ in scene_info]
    if _ordinary_file(complete_marker):
        try:
            previous = json.loads(complete_marker.read_text(encoding="ascii"))
        except (OSError, ValueError):
            previous = {}
        if (previous.get("schema") == "ia-siglus-live-prewarm-v1" and
                previous.get("scenes") == expected_scenes and
                all(_scene_map_complete(map_dir, digest)
                    for _, digest, map_dir in scene_info)):
            return {
                "complete": True, "scenes_total": len(scene_info),
                "scenes_done": len(scene_info),
                "texts_total": int(previous.get("texts_total", 0)),
                "texts_translated": int(previous.get("texts_translated", 0)),
                "rejected": int(previous.get("rejected", 0)),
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
    next_id = 1
    for _, _, map_dir in scene_info:
        for filename in sorted(
            (path for path in map_dir.rglob("*")
             if path.is_file() and path.name.lower().endswith(".dat.csv")),
            key=lambda item: str(item).lower(),
        ):
            records = _read_map_csv(filename)
            file_index = len(map_files)
            map_files.append({"filename": filename, "records": records, "changed": False})
            for row_index in range(1, len(records)):
                parsed = _map_record_text(records[row_index])
                if parsed is None:
                    continue
                kind, source = parsed
                references.append({
                    "file_index": file_index, "row": row_index,
                    "id": next_id, "kind": kind, "text": source,
                })
                next_id += 1

    priority = {3: 0, 2: 1, 1: 2}
    references.sort(key=lambda item: (
        priority[item["kind"]], item["file_index"], item["row"]
    ))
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
    complete = (not stop_event.is_set() and not failed and
                scenes_done == len(scene_info))
    summary = {
        "complete": complete, "scenes_total": len(scene_info),
        "scenes_done": scenes_done, "texts_total": texts_total,
        "texts_translated": translated_total, "rejected": rejected_total,
    }
    if complete:
        _atomic_json(complete_marker, {
            "schema": "ia-siglus-live-prewarm-v1",
            "scenes": expected_scenes,
            "texts_total": texts_total,
            "texts_translated": translated_total,
            "rejected": rejected_total,
        })
    if on_progress:
        on_progress({
            "phase": "complete" if complete else "partial",
            "scenes_total": len(scene_info), "scenes_done": scenes_done,
            "texts_total": texts_total, "texts_done": texts_done,
            "texts_translated": translated_total, "rejected": rejected_total,
        })
    return summary
