from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKER_ROOT = REPO_ROOT / "servidor_v2" / "worker"
sys.path.insert(0, str(WORKER_ROOT))

from siglus_live_preparation import (  # noqa: E402
    _PCK_HEADER_FIELDS,
    _patch_pck_scene_data,
    _pck_header,
    _pck_scene_chunks,
    _pck_scene_names,
    restore_siglus_prelaunch,
)


def _build_test_pck(names, chunks, *, tail=b"", include_tables=True):
    fields = {name: 0 for name in _PCK_HEADER_FIELDS}
    fields["header_size"] = len(_PCK_HEADER_FIELDS) * 4
    cursor = fields["header_size"]

    prop_table = struct.pack("<ii", 1, 4) if include_tables else b""
    fields["inc_prop_list_ofs"] = cursor
    fields["inc_prop_cnt"] = 1 if include_tables else 0
    cursor += len(prop_table)
    fields["inc_prop_name_index_list_ofs"] = cursor
    fields["inc_prop_name_index_cnt"] = 0
    fields["inc_prop_name_list_ofs"] = cursor
    fields["inc_prop_name_cnt"] = 0

    cmd_table = struct.pack("<ii", 0, 0) if include_tables else b""
    fields["inc_cmd_list_ofs"] = cursor
    fields["inc_cmd_cnt"] = 1 if include_tables else 0
    cursor += len(cmd_table)
    fields["inc_cmd_name_index_list_ofs"] = cursor
    fields["inc_cmd_name_index_cnt"] = 0
    fields["inc_cmd_name_list_ofs"] = cursor
    fields["inc_cmd_name_cnt"] = 0

    fields["scn_name_index_list_ofs"] = cursor
    fields["scn_name_index_cnt"] = len(names)
    name_index = bytearray()
    name_blob = bytearray()
    for name in names:
        encoded = name.encode("utf-16le")
        name_index.extend(struct.pack("<ii", len(name_blob) // 2, len(encoded) // 2))
        name_blob.extend(encoded)
    cursor += len(name_index)
    fields["scn_name_list_ofs"] = cursor
    fields["scn_name_cnt"] = len(names)
    cursor += len(name_blob)

    fields["scn_data_index_list_ofs"] = cursor
    fields["scn_data_index_cnt"] = len(chunks)
    data_index = bytearray()
    data_blob = bytearray()
    for chunk in chunks:
        data_index.extend(struct.pack("<ii", len(data_blob), len(chunk)))
        data_blob.extend(chunk)
    cursor += len(data_index)
    fields["scn_data_list_ofs"] = cursor
    fields["scn_data_cnt"] = len(chunks)
    fields["scn_data_exe_angou_mod"] = 0
    fields["original_source_header_size"] = len(tail)

    header = struct.pack(
        "<" + "i" * len(_PCK_HEADER_FIELDS),
        *(fields[name] for name in _PCK_HEADER_FIELDS),
    )
    return (
        header + prop_table + cmd_table + bytes(name_index) +
        bytes(name_blob) + bytes(data_index) + bytes(data_blob) + tail
    )


class SiglusLivePckPatchTests(unittest.TestCase):
    def test_patch_replaces_only_named_scene_and_preserves_original_metadata(self):
        source_tail = b"ORIGINAL_SOURCE_TAIL\x00\x01"
        original = _build_test_pck(
            ["seen01003", "seen01004"],
            [b"ORIGINAL-OPTION-A", b"UNCHANGED-SCENE-B"],
            tail=source_tail,
            include_tables=True,
        )
        partial = _build_test_pck(
            ["seen01003"],
            [b"SPANISH-OPTION-A"],
            tail=b"PARTIAL-TAIL-IGNORED",
            include_tables=False,
        )

        patched, changed = _patch_pck_scene_data(original, partial)
        header = _pck_header(patched)
        names = _pck_scene_names(patched, header)
        _, chunks = _pck_scene_chunks(patched, header)

        self.assertEqual(changed, 1)
        self.assertEqual(names, ["seen01003", "seen01004"])
        self.assertEqual(chunks, [b"SPANISH-OPTION-A", b"UNCHANGED-SCENE-B"])
        self.assertEqual(header["inc_prop_cnt"], 1)
        self.assertEqual(header["inc_cmd_cnt"], 1)
        self.assertTrue(patched.endswith(source_tail))

    def test_patch_rejects_scene_names_not_in_original_pack(self):
        original = _build_test_pck(["seen01003"], [b"ORIGINAL"])
        partial = _build_test_pck(
            ["scene_not_in_original"], [b"TRANSLATED"], include_tables=False
        )
        with self.assertRaises(ValueError):
            _patch_pck_scene_data(original, partial)

    def test_restore_reverts_only_manifested_scene_and_removes_manifest(self):
        original = b"ORIGINAL-SCENE-PACK"
        patched = b"PATCHED-SCENE-PACK"
        with tempfile.TemporaryDirectory() as temporary:
            game = Path(temporary) / "game"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            backup_root = patch_root / "backups"
            game.mkdir()
            backup_root.mkdir(parents=True)
            scene = game / "SceneEN.pck"
            backup = backup_root / "SceneEN.pck.original.bak"
            scene.write_bytes(patched)
            backup.write_bytes(original)
            sha = lambda value: hashlib.sha256(value).hexdigest()
            manifest = {
                "schema": "ia-siglus-live-scene-patches-v1",
                "game_root": str(game.resolve()),
                "entries": [{
                    "scene": scene.name,
                    "backup": "backups/SceneEN.pck.original.bak",
                    "original_sha256": sha(original),
                    "patched_sha256": sha(patched),
                    "patched_strings": 2,
                    "patched_texts": ["Opción uno", "Opción dos"],
                    "state": "applied",
                }],
                "patched_scenes": 1,
                "patched_strings": 2,
            }
            manifest_path = patch_root / "scene-patches.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = restore_siglus_prelaunch(patch_root=patch_root, game_root=game)

            self.assertEqual(scene.read_bytes(), original)
            self.assertEqual(result["restored_scenes"], 1)
            self.assertFalse(manifest_path.exists())

    def test_restore_refuses_scene_modified_after_temporary_patch(self):
        original = b"ORIGINAL-SCENE-PACK"
        patched = b"PATCHED-SCENE-PACK"
        external = b"PLAYER-CHANGED-SCENE"
        with tempfile.TemporaryDirectory() as temporary:
            game = Path(temporary) / "game"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            backup_root = patch_root / "backups"
            game.mkdir()
            backup_root.mkdir(parents=True)
            scene = game / "SceneEN.pck"
            backup = backup_root / "SceneEN.pck.original.bak"
            scene.write_bytes(external)
            backup.write_bytes(original)
            sha = lambda value: hashlib.sha256(value).hexdigest()
            manifest = {
                "schema": "ia-siglus-live-scene-patches-v1",
                "game_root": str(game.resolve()),
                "entries": [{
                    "scene": scene.name,
                    "backup": "backups/SceneEN.pck.original.bak",
                    "original_sha256": sha(original),
                    "patched_sha256": sha(patched),
                    "patched_strings": 2,
                    "patched_texts": ["Opción uno", "Opción dos"],
                    "state": "applied",
                }],
                "patched_scenes": 1,
                "patched_strings": 2,
            }
            manifest_path = patch_root / "scene-patches.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            with self.assertRaises(ValueError):
                restore_siglus_prelaunch(patch_root=patch_root, game_root=game)

            self.assertEqual(scene.read_bytes(), external)
            self.assertTrue(manifest_path.exists())

    def test_live_launcher_uses_background_read_only_scene_choice_preparation(self):
        worker = (REPO_ROOT / "servidor_v2" / "worker" / "IATraductora.py").read_text(
            encoding="utf-8"
        )
        preparation = (WORKER_ROOT / "siglus_live_preparation.py").read_text(encoding="utf-8")
        launcher = (REPO_ROOT / "servidor_v2" / "siglus_live" /
                    "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        runtime = (WORKER_ROOT / "siglus_live_runtime.py").read_text(encoding="utf-8")
        hook = (REPO_ROOT / "servidor_v2" / "siglus_live" /
                "siglus_live_hook.cpp").read_text(encoding="utf-8")
        panel = (REPO_ROOT / "servidor_v2" / "siglus_live" /
                 "siglus_countdown.h").read_text(encoding="utf-8")
        bridge = (REPO_ROOT / "servidor_v2" / "siglus_live" /
                  "pipe_bridge.h").read_text(encoding="utf-8")
        go = (REPO_ROOT / "servidor_v2" / "cmd" / "servidor" /
              "siglus_live.go").read_text(encoding="utf-8")

        self.assertIn("prewarm_siglus_scenes(", runtime)
        self.assertIn("only_kinds={3}", runtime)
        self.assertIn("patch_scene_pcks=False", runtime)
        self.assertIn("live_waiting.set()", runtime)
        self.assertIn("if live_waiting.is_set()", runtime)
        self.assertIn("references.sort(key=lambda item: (item[\"file_index\"], item[\"row\"]))",
                      preparation)

        self.assertNotIn("RunSiglusPrelaunch", launcher)
        self.assertNotIn("ReadScenePatchCounters", launcher)
        self.assertNotIn("IA_SIGLUS_LIVE_PCK_PATCHED_SCENES", launcher)
        self.assertNotIn("SIGLUS_LIVE_PCK_RESTORED", launcher)
        self.assertIn("IA_SIGLUS_LIVE_CLI", launcher)
        self.assertIn("IA_SIGLUS_LIVE_GAME_ENGINE", launcher)
        self.assertIn("RestoreScenePackBackups(worker, engine, patch_root)", launcher)

        self.assertIn("args.siglus_live_cli is None", worker)
        self.assertIn("args.siglus_live_engine is None", worker)
        self.assertIn("--siglus-live-cli", bridge)
        self.assertIn("--siglus-live-engine", bridge)
        self.assertIn("WorkerReadyMonitorThread", hook)
        self.assertNotIn("LoadPckPatchCounters", hook)
        self.assertIn("SELBTN LIVE:", panel)
        self.assertNotIn("SELBTN PCK:", panel)
        self.assertIn("return s.hookInstalled", go)
        self.assertNotIn('return errors.New("IA_SIGLUS_LIVE_WORKER_NOT_READY")', go)

if __name__ == "__main__":
    unittest.main()
