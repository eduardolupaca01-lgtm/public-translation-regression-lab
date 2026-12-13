from __future__ import annotations

import re
import struct
import sys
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

    def test_prelaunch_path_is_wired_before_game_process_creation(self):
        worker = (REPO_ROOT / "servidor_v2" / "worker" / "IATraductora.py").read_text(
            encoding="utf-8"
        )
        runtime = (WORKER_ROOT / "siglus_live_runtime.py").read_text(encoding="utf-8")
        launcher = (REPO_ROOT / "servidor_v2" / "siglus_live" /
                    "siglus_live_launcher.cpp").read_text(encoding="utf-8")
        self.assertIn("--siglus-live-prelaunch", worker)
        parser_decl = re.search(r"^\s*(\w+)\s*=\s*argparse\.ArgumentParser", worker, re.MULTILINE)
        flag_line = next(line.strip() for line in worker.splitlines()
                         if "--siglus-live-prelaunch" in line and "add_argument" in line)
        self.assertIsNotNone(parser_decl)
        self.assertTrue(flag_line.startswith(parser_decl.group(1) + ".add_argument"))
        self.assertIn("if args.siglus_live_prelaunch:", worker)
        self.assertIn("patch_scene_pcks=True", runtime)
        self.assertIn("only_kinds={3}", runtime)
        self.assertIn("IA_SIGLUS_PRELAUNCH_SELBTN_SOURCE_NOT_EXTRACTED", runtime)
        self.assertIn("choice_sources_found", runtime)
        self.assertIn("IA_SIGLUS_PRELAUNCH_OPTIONS_NOT_PATCHED", runtime)
        self.assertIn("RestoreScenePackBackups", launcher)
        main = launcher[launcher.index("int wmain("):]
        self.assertIn("RunSiglusPrelaunch", main)
        self.assertLess(main.index("RunSiglusPrelaunch"), main.index("CreateProcessW"))


if __name__ == "__main__":
    unittest.main()
