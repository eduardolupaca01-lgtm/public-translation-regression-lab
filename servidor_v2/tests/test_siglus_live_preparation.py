from pathlib import Path
import csv
import json
import os
import struct
import sys
import tempfile
import threading
import unittest

WORKER = Path(__file__).resolve().parents[1] / "worker"
sys.path.insert(0, str(WORKER))

from siglus_live_preparation import (
    _dat_contains_selbtn_anchors,
    _detect_profile_from_roundtrip,
    _map_record_text,
    _selbtn_anchor_rows,
    _siglus_escape,
    _siglus_unescape,
    prewarm_siglus_scenes,
)


class FakeMemory:
    def __init__(self):
        self.values = {}

    def get(self, key, lang, source):
        return self.values.get((key, lang, source))

    def put(self, key, lang, source, translated):
        self.values[(key, lang, source)] = translated
        return True


def make_scene_dat(strings, multiplier=0x7087):
    pairs = []
    string_blob = bytearray()
    for index, value in enumerate(strings):
        encoded = value.encode("utf-16le")
        length = len(encoded) // 2
        offset = len(string_blob) // 2
        key = (multiplier * index) & 0xFFFF
        if key:
            mask = struct.pack("<H", key) * length
            encoded = bytes(left ^ right for left, right in zip(encoded, mask))
        pairs.append((offset, length))
        string_blob.extend(encoded)
    list_ofs = 132 + len(pairs) * 8
    scn_ofs = list_ofs + len(string_blob)
    fields = [0] * 33
    fields[0] = 132
    fields[1] = scn_ofs
    fields[2] = 0
    fields[3] = 132
    fields[4] = len(pairs)
    fields[5] = list_ofs
    fields[6] = len(pairs)
    header = struct.pack("<33i", *fields)
    index_blob = b"".join(struct.pack("<ii", offset, length)
                          for offset, length in pairs)
    return header + index_blob + bytes(string_blob)


def make_scene_pck(scene_name):
    name = scene_name.encode("utf-16le")
    name_units = len(name) // 2
    name_index_ofs = 92
    name_list_ofs = name_index_ofs + 8
    data_index_ofs = name_list_ofs + len(name)
    data_list_ofs = data_index_ofs + 8
    scene_data = b"fixture"
    fields = [0] * 23
    fields[0] = 92
    fields[1] = 92
    fields[3] = 92
    fields[5] = 92
    fields[7] = 92
    fields[9] = 92
    fields[11] = 92
    fields[13] = name_index_ofs
    fields[14] = 1
    fields[15] = name_list_ofs
    fields[16] = 1
    fields[17] = data_index_ofs
    fields[18] = 1
    fields[19] = data_list_ofs
    fields[20] = 1
    return (
        struct.pack("<23i", *fields)
        + struct.pack("<ii", 0, name_units)
        + name
        + struct.pack("<ii", 0, len(scene_data))
        + scene_data
    )


class SiglusLivePreparationTests(unittest.TestCase):
    def test_dat_anchor_probe_decodes_profile_xor_without_embedded_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "seen01003.dat"
            path.write_bytes(make_scene_dat([
                "Use something she likes",
                "Use something she dislikes",
            ]))
            self.assertTrue(_dat_contains_selbtn_anchors(path))

            unmasked = Path(temporary) / "seen01004.dat"
            unmasked.write_bytes(make_scene_dat([
                "Use something she likes",
                "Use something she dislikes",
            ], multiplier=0))
            self.assertTrue(_dat_contains_selbtn_anchors(unmasked))

    def test_selbtn_anchors_accept_exported_kinds_one_and_two(self):
        rows = [
            ["index", "kind", "original", "replacement"],
            ["1", "1", "Use something she likes", "Use something she likes"],
            ["2", "2", "Use something she dislikes", "Use something she dislikes"],
        ]
        found, observed_kinds = _selbtn_anchor_rows(rows)
        self.assertEqual(
            found,
            {"Use something she likes", "Use something she dislikes"},
        )
        self.assertEqual(observed_kinds, {
            "Use something she likes": "1",
            "Use something she dislikes": "2",
        })

    def test_siglus_escape_round_trip_preserves_newlines_unicode_and_backslashes(self):
        source = 'Primera línea\n「ありがとう」\\V[12]\tfin'
        self.assertEqual(_siglus_unescape(_siglus_escape(source)), source)
        self.assertEqual(_siglus_unescape(r"\u3042\uD83D\uDE03"), "あ😃")

    def test_map_record_accepts_dialogue_names_and_type_three_choices_only(self):
        for kind in ("1", "2", "3"):
            row = ["1", kind, "Use something she likes", "Use something she likes"]
            self.assertEqual(_map_record_text(row), (int(kind), "Use something she likes"))
        self.assertIsNone(_map_record_text(["1", "3", "Use something", "Usa algo"]))
        self.assertIsNone(_map_record_text(["1", "4", "Internal", "Internal"]))
        self.assertIsNone(_map_record_text(["1", "3", "   ", "   "]))

    @unittest.skipIf(os.name == "nt", "the fake CLI fixture uses a POSIX executable script")
    def test_roundtrip_profile_detection_accepts_verified_payload_match(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            work = root / "work"
            work.mkdir()
            cli = root / "siglus-ssu.exe"
            scene = root / "SceneEN.pck"
            scene.write_bytes(b"scene")
            cli.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "report = Path(args[args.index('--report-json') + 1])\n"
                "scene = Path(args[-1])\n"
                "report.write_text(json.dumps({'results':[{'path':str(scene),'status':'PAYLOAD_SAME','profile':8}]}), encoding='utf-8')\n",
                encoding="utf-8",
            )
            cli.chmod(0o755)
            profile = _detect_profile_from_roundtrip(
                cli, scene, work, threading.Event()
            )
            self.assertEqual(profile, 8)

    @unittest.skipIf(os.name == "nt", "the fake CLI fixture uses a POSIX executable script")
    def test_roundtrip_profile_detection_rejects_skipped_or_unverified_results(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            work = root / "work"
            work.mkdir()
            cli = root / "siglus-ssu.exe"
            scene = root / "SceneEN.pck"
            scene.write_bytes(b"scene")
            cli.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "report = Path(args[args.index('--report-json') + 1])\n"
                "scene = Path(args[-1])\n"
                "report.write_text(json.dumps({'results':[{'path':str(scene),'status':'SKIP','profile':0}]}), encoding='utf-8')\n",
                encoding="utf-8",
            )
            cli.chmod(0o755)
            profile = _detect_profile_from_roundtrip(
                cli, scene, work, threading.Event()
            )
            self.assertIsNone(profile)

    @unittest.skipIf(os.name == "nt", "the fake CLI fixture uses a POSIX executable script")
    def test_scene_preparation_preserves_map_order_and_resumes_from_persisted_maps(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = root / "live"
            game.mkdir()
            cache.mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            dat_hex = make_scene_dat([
                "Use something she likes",
                "Use something she dislikes",
            ]).hex()

            cli.write_text(
                "#!/usr/bin/env python3\n"
                "import csv, sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "def write_map(dat, include_choices):\n"
                "    target = Path(str(dat) + '.csv')\n"
                "    target.parent.mkdir(parents=True, exist_ok=True)\n"
                "    with target.open('w', encoding='utf-8-sig', newline='') as stream:\n"
                "        writer = csv.writer(stream, lineterminator='\\r\\n')\n"
                "        writer.writerow(['index','kind','original','replacement'])\n"
                "        writer.writerow(['1','1','Hello from scene.','Hello from scene.'])\n"
                "        writer.writerow(['2','1','Use something she likes','Use something she likes'])\n"
                "        writer.writerow(['3','2','Use something she dislikes','Use something she dislikes'])\n"
                "        if include_choices:\n"
                "            writer.writerow(['4','3','Choose the silver key','Choose the silver key'])\n"
                "            writer.writerow(['5','3','Choose the bronze key','Choose the bronze key'])\n"
                "if args[0] == '-x':\n"
                "    output = Path(args[2]) / 'output_0'\n"
                "    output.mkdir(parents=True, exist_ok=True)\n"
                f"    (output / 'seen01003.dat').write_bytes(bytes.fromhex('{dat_hex}'))\n"
                "    sys.exit(1)  # source-chunk checksum warning; all scene DATs are valid\n"
                "elif args[0] == '--const-profile':\n"
                "    profile = args[1]\n"
                "    target = Path(args[3])\n"
                "    if target.is_file():\n"
                "        if profile == '0': write_map(target, False)\n"
                "        elif profile == '4': write_map(target, True)\n"
                "        else: sys.exit(1)\n"
                "    else:\n"
                "        if profile != '4': sys.exit(1)\n"
                "        for dat in target.rglob('*.dat'):\n"
                "            if dat.name.lower() == 'seen01003.dat': write_map(dat, True)\n"
                "else:\n"
                "    sys.exit(2)\n",
                encoding="utf-8",
            )
            cli.chmod(0o755)

            memory = FakeMemory()
            batches = []
            snapshot_refreshes = []
            translated = {
                "Use something she likes": "Usa algo que le guste",
                "Use something she dislikes": "Usa algo que no le guste",
                "Hello from scene.": "Hola desde la escena.",
                "Choose the silver key": "Elige la llave plateada",
                "Choose the bronze key": "Elige la llave de bronce",
            }

            def translate_batch(_neural, _memory, items):
                batches.append([item["text"] for item in items])
                return [
                    {"id": item["id"], "translated": translated[item["text"]]}
                    for item in items
                ]

            def refresh_snapshot():
                snapshot_refreshes.append(True)
                return 3

            summary = prewarm_siglus_scenes(
                cli=cli,
                game_engine=engine,
                cache_root=cache,
                live_root=live,
                nonce="0123456789abcdef0123456789abcdef",
                memory=memory,
                neural=object(),
                translate_batch=translate_batch,
                quality=lambda *_args: False,
                stop_event=threading.Event(),
                refresh_snapshot=refresh_snapshot,
            )

            self.assertTrue(summary["complete"])
            self.assertEqual(summary["scenes_done"], 1)
            self.assertEqual(summary["texts_total"], 5)
            self.assertEqual(summary["texts_translated"], 5)
            self.assertEqual(
                summary["choice_sources_found"],
                ["Use something she dislikes", "Use something she likes"],
            )
            self.assertEqual(
                batches[0],
                ["Hello from scene.", "Use something she likes",
                 "Use something she dislikes", "Choose the silver key",
                 "Choose the bronze key"],
            )
            self.assertTrue(snapshot_refreshes)
            self.assertEqual(scene.read_bytes(), make_scene_pck("seen01003"))

            translated_maps = list((cache / "prewarm-maps").rglob("*.dat.csv"))
            self.assertEqual(len(translated_maps), 1)
            map_state = json.loads((translated_maps[0].parent / "complete.json").read_text(encoding="ascii"))
            self.assertEqual(map_state["profile"], 4)
            self.assertEqual(map_state["profile_validation"], "selbtn-anchor-ranked-v2")
            self.assertEqual(map_state["choice_anchor_count"], 2)
            with translated_maps[0].open("r", encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(rows[1][3], "Hola desde la escena.")
            self.assertEqual(rows[2][3], "Usa algo que le guste")
            self.assertEqual(rows[3][3], "Usa algo que no le guste")
            self.assertEqual(rows[4][3], "Elige la llave plateada")
            self.assertEqual(rows[5][3], "Elige la llave de bronce")

            before = len(batches)
            second = prewarm_siglus_scenes(
                cli=cli,
                game_engine=engine,
                cache_root=cache,
                live_root=live,
                nonce="0123456789abcdef0123456789abcdef",
                memory=memory,
                neural=object(),
                translate_batch=translate_batch,
                quality=lambda *_args: False,
                stop_event=threading.Event(),
                refresh_snapshot=refresh_snapshot,
            )
            self.assertTrue(second["complete"])
            self.assertEqual(len(batches), before)


    def test_prelaunch_prewarms_generic_type3_options_without_patching_scene_packs(self):
        from unittest.mock import patch
        import siglus_live_preparation as preparation

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = cache / "live" / "0123456789abcdef0123456789abcdef"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            game.mkdir()
            cache.mkdir()
            (cache / "live").mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            cli.write_text("fixture", encoding="utf-8")

            source_options = ["Choose the silver key", "Choose the bronze key"]
            translated = {
                "Choose the silver key": "Elige la llave plateada",
                "Choose the bronze key": "Elige la llave de bronce",
            }

            def prepare_scene(_scene, digest, map_dir, *_args):
                map_dir.mkdir(parents=True, exist_ok=True)
                map_file = map_dir / "seen01003.dat.csv"
                with map_file.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\r\n")
                    writer.writerow(["index", "kind", "original", "replacement"])
                    writer.writerow(["1", "1", "Dialogue stays live", "Dialogue stays live"])
                    writer.writerow(["2", "3", source_options[0], source_options[0]])
                    writer.writerow(["3", "3", source_options[1], source_options[1]])
                (map_dir / "complete.json").write_text(json.dumps({
                    "schema": "ia-siglus-live-scene-maps-v3",
                    "scene": _scene.name,
                    "sha256": digest,
                    "profile": 4,
                    "profile_validation": "roundtrip-v1",
                    "choice_anchor_count": 0,
                    "maps": ["seen01003.dat.csv"],
                }), encoding="ascii")
                return True

            def translate_batch(_neural, _memory, items):
                return [
                    {"id": item["id"], "translated": translated[item["text"]]}
                    for item in items
                ]

            patch_result = {
                "patched_scenes": 1,
                "patched_strings": 2,
                "patched_texts": sorted(translated.values()),
            }
            with patch.object(preparation, "_prepare_scene_maps", side_effect=prepare_scene), \
                 patch.object(preparation, "_patch_scene_pck", return_value=patch_result) as patch_scene:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=engine,
                    cache_root=cache,
                    live_root=live,
                    nonce=live.name,
                    memory=FakeMemory(),
                    neural=object(),
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                    stop_event=threading.Event(),
                    refresh_snapshot=lambda: 1,
                    only_kinds={3},
                    patch_scene_pcks=False,
                )

            self.assertTrue(summary["complete"])
            self.assertEqual(summary["choice_records_total"], 2)
            self.assertEqual(summary["choice_pending_total"], 2)
            self.assertEqual(summary["choice_sources_found"], [])
            self.assertEqual(summary["choice_patchable_total"], 2)
            self.assertEqual(summary["patched_scenes"], 0)
            self.assertEqual(summary["patched_strings"], 0)
            patch_scene.assert_not_called()
            self.assertEqual(scene.read_bytes(), make_scene_pck("seen01003"))
            patched_map = list((cache / "prewarm-maps").rglob("*.dat.csv"))[0]
            with patched_map.open("r", encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(rows[1][3], "Dialogue stays live")
            self.assertEqual(rows[2][3], translated[source_options[0]])
            self.assertEqual(rows[3][3], translated[source_options[1]])

    def test_prelaunch_prewarms_screenshot_options_exported_as_kind_one_or_two(self):
        from unittest.mock import patch
        import siglus_live_preparation as preparation

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = cache / "live" / "0123456789abcdef0123456789abcdef"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            game.mkdir()
            cache.mkdir()
            (cache / "live").mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            cli.write_text("fixture", encoding="utf-8")

            options = [
                "Use something she likes",
                "Use something she dislikes",
            ]
            translated = {
                options[0]: "Usa algo que le guste",
                options[1]: "Usa algo que no le guste",
            }

            def prepare_scene(_scene, digest, map_dir, *_args):
                map_dir.mkdir(parents=True, exist_ok=True)
                map_file = map_dir / "seen01003.dat.csv"
                with map_file.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\r\n")
                    writer.writerow(["index", "kind", "original", "replacement"])
                    writer.writerow(["1", "1", options[0], options[0]])
                    writer.writerow(["2", "2", options[1], options[1]])
                (map_dir / "complete.json").write_text(json.dumps({
                    "schema": "ia-siglus-live-scene-maps-v3",
                    "scene": _scene.name,
                    "sha256": digest,
                    "profile": 4,
                    "profile_validation": "roundtrip-v1",
                    "choice_anchor_count": 2,
                    "maps": ["seen01003.dat.csv"],
                }), encoding="ascii")
                return True

            submitted = []

            def translate_batch(_neural, _memory, items):
                submitted.extend(item["text"] for item in items)
                return [
                    {"id": item["id"], "translated": translated[item["text"]]}
                    for item in items
                ]

            patch_result = {
                "patched_scenes": 1,
                "patched_strings": 2,
                "patched_texts": sorted(translated.values()),
            }
            with patch.object(
                preparation, "_prepare_scene_maps", side_effect=prepare_scene
            ), patch.object(
                preparation, "_patch_scene_pck", return_value=patch_result
            ) as patch_scene:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=engine,
                    cache_root=cache,
                    live_root=live,
                    nonce=live.name,
                    memory=FakeMemory(),
                    neural=object(),
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                    stop_event=threading.Event(),
                    refresh_snapshot=lambda: 1,
                    only_kinds={3},
                    patch_scene_pcks=False,
                )

            self.assertTrue(summary["complete"])
            self.assertEqual(submitted, options)
            self.assertEqual(summary["choice_records_total"], 2)
            self.assertEqual(summary["choice_pending_total"], 2)
            self.assertEqual(summary["choice_sources_found"], sorted(options))
            self.assertEqual(summary["choice_patchable_total"], 2)
            self.assertEqual(summary["patched_scenes"], 0)
            self.assertEqual(summary["patched_strings"], 0)
            patch_scene.assert_not_called()
            self.assertEqual(scene.read_bytes(), make_scene_pck("seen01003"))

    def test_prelaunch_does_not_patch_partial_option_batch(self):
        from unittest.mock import patch
        import siglus_live_preparation as preparation

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = cache / "live" / "fedcba9876543210fedcba9876543210"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            game.mkdir()
            cache.mkdir()
            (cache / "live").mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            cli.write_text("fixture", encoding="utf-8")
            options = ["Choose the silver key", "Choose the bronze key"]

            def prepare_scene(_scene, digest, map_dir, *_args):
                map_dir.mkdir(parents=True, exist_ok=True)
                map_file = map_dir / "seen01003.dat.csv"
                with map_file.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\r\n")
                    writer.writerow(["index", "kind", "original", "replacement"])
                    writer.writerow(["1", "3", options[0], options[0]])
                    writer.writerow(["2", "3", options[1], options[1]])
                (map_dir / "complete.json").write_text(json.dumps({
                    "schema": "ia-siglus-live-scene-maps-v3",
                    "scene": _scene.name,
                    "sha256": digest,
                    "profile": 4,
                    "profile_validation": "roundtrip-v1",
                    "choice_anchor_count": 0,
                    "maps": ["seen01003.dat.csv"],
                }), encoding="ascii")
                return True

            def translate_batch(_neural, _memory, items):
                return [
                    {"id": items[0]["id"], "translated": "Elige la llave plateada"},
                    {"id": items[1]["id"], "error": "OPUS_INVALID_OR_UNCHANGED"},
                ]

            with patch.object(preparation, "_prepare_scene_maps", side_effect=prepare_scene), \
                 patch.object(preparation, "_patch_scene_pck") as patch_scene:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=engine,
                    cache_root=cache,
                    live_root=live,
                    nonce=live.name,
                    memory=FakeMemory(),
                    neural=object(),
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                    stop_event=threading.Event(),
                    refresh_snapshot=lambda: 1,
                    only_kinds={3},
                    patch_scene_pcks=True,
                    patch_root=patch_root,
                )

            self.assertFalse(summary["complete"])
            self.assertEqual(summary["choice_pending_total"], 2)
            self.assertEqual(summary["choice_patchable_total"], 1)
            self.assertEqual(summary["rejected"], 1)
            self.assertEqual(summary["patched_scenes"], 0)
            self.assertEqual(summary["patched_strings"], 0)
            patch_scene.assert_not_called()

    def test_prelaunch_reports_no_choice_records_without_patching(self):
        from unittest.mock import patch
        import siglus_live_preparation as preparation

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = cache / "live" / "0123456789abcdef0123456789abcdef"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            game.mkdir()
            cache.mkdir()
            (cache / "live").mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            cli.write_text("fixture", encoding="utf-8")

            def prepare_scene(_scene, digest, map_dir, *_args):
                map_dir.mkdir(parents=True, exist_ok=True)
                map_file = map_dir / "seen01003.dat.csv"
                with map_file.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\r\n")
                    writer.writerow(["index", "kind", "original", "replacement"])
                    writer.writerow(["1", "1", "Dialogue remains live", "Dialogue remains live"])
                (map_dir / "complete.json").write_text(json.dumps({
                    "schema": "ia-siglus-live-scene-maps-v3",
                    "scene": _scene.name,
                    "sha256": digest,
                    "profile": 4,
                    "profile_validation": "roundtrip-v1",
                    "choice_anchor_count": 0,
                    "maps": ["seen01003.dat.csv"],
                }), encoding="ascii")
                return True

            with patch.object(preparation, "_prepare_scene_maps", side_effect=prepare_scene), \
                 patch.object(preparation, "_patch_scene_pck") as patch_scene:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=engine,
                    cache_root=cache,
                    live_root=live,
                    nonce=live.name,
                    memory=FakeMemory(),
                    neural=object(),
                    translate_batch=lambda *_args: self.fail("no dialogue text should be translated"),
                    quality=lambda *_args: False,
                    stop_event=threading.Event(),
                    refresh_snapshot=lambda: 1,
                    only_kinds={3},
                    patch_scene_pcks=True,
                    patch_root=patch_root,
                )

            self.assertFalse(summary["complete"])
            self.assertEqual(summary["choice_records_total"], 0)
            self.assertEqual(summary["choice_patchable_total"], 0)
            self.assertEqual(summary["patched_scenes"], 0)
            self.assertEqual(summary["patched_strings"], 0)
            patch_scene.assert_not_called()

    def test_prelaunch_accepts_already_spanish_choices_without_patching(self):
        from unittest.mock import patch
        import siglus_live_preparation as preparation

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = cache / "live" / "0123456789abcdef0123456789abcdef"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            game.mkdir()
            cache.mkdir()
            (cache / "live").mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            cli.write_text("fixture", encoding="utf-8")

            def prepare_scene(_scene, digest, map_dir, *_args):
                map_dir.mkdir(parents=True, exist_ok=True)
                map_file = map_dir / "seen01003.dat.csv"
                with map_file.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\\r\\n")
                    writer.writerow(["index", "kind", "original", "replacement"])
                    writer.writerow(["1", "3", "Elige la llave plateada", "Elige la llave plateada"])
                (map_dir / "complete.json").write_text(json.dumps({
                    "schema": "ia-siglus-live-scene-maps-v3",
                    "scene": _scene.name,
                    "sha256": digest,
                    "profile": 4,
                    "profile_validation": "roundtrip-v1",
                    "choice_anchor_count": 0,
                    "maps": ["seen01003.dat.csv"],
                }), encoding="ascii")
                return True

            with patch.object(
                preparation, "_prepare_scene_maps", side_effect=prepare_scene
            ), patch.object(
                preparation, "_patch_scene_pck"
            ) as patch_scene:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=engine,
                    cache_root=cache,
                    live_root=live,
                    nonce=live.name,
                    memory=FakeMemory(),
                    neural=object(),
                    translate_batch=lambda *_args: self.fail(
                        "already-Spanish choice must not be sent to OPUS"
                    ),
                    quality=lambda *_args: False,
                    stop_event=threading.Event(),
                    refresh_snapshot=lambda: 1,
                    only_kinds={3},
                    patch_scene_pcks=True,
                    patch_root=patch_root,
                )

            self.assertTrue(summary["complete"])
            self.assertEqual(summary["choice_records_total"], 1)
            self.assertEqual(summary["choice_pending_total"], 0)
            self.assertEqual(summary["choice_patchable_total"], 0)
            self.assertEqual(summary["patched_scenes"], 0)
            self.assertEqual(summary["patched_strings"], 0)
            patch_scene.assert_not_called()


    def test_prelaunch_applies_fully_translated_type3_options_to_reversible_pcks(self):
        from unittest.mock import patch
        import siglus_live_preparation as preparation

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = cache / "live" / "0123456789abcdef0123456789abcdef"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            game.mkdir()
            cache.mkdir()
            (cache / "live").mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            cli.write_text("fixture", encoding="utf-8")

            options = ["Choose the silver key", "Choose the bronze key"]
            translated = {
                options[0]: "Elige la llave plateada",
                options[1]: "Elige la llave de bronce",
            }

            def prepare_scene(_scene, digest, map_dir, *_args):
                map_dir.mkdir(parents=True, exist_ok=True)
                map_file = map_dir / "seen01003.dat.csv"
                with map_file.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\r\n")
                    writer.writerow(["index", "kind", "original", "replacement"])
                    writer.writerow(["1", "3", options[0], options[0]])
                    writer.writerow(["2", "3", options[1], options[1]])
                (map_dir / "complete.json").write_text(json.dumps({
                    "schema": "ia-siglus-live-scene-maps-v3",
                    "scene": _scene.name,
                    "sha256": digest,
                    "profile": 4,
                    "profile_validation": "roundtrip-v1",
                    "choice_anchor_count": 0,
                    "maps": ["seen01003.dat.csv"],
                }), encoding="ascii")
                return True

            def translate_batch(_neural, _memory, items):
                return [
                    {"id": item["id"], "translated": translated[item["text"]]}
                    for item in items
                ]

            patch_result = {
                "patched_scenes": 1,
                "patched_strings": 2,
                "patched_texts": sorted(translated.values()),
            }
            with patch.object(
                preparation, "_prepare_scene_maps", side_effect=prepare_scene
            ), patch.object(
                preparation, "_patch_scene_pck", return_value=patch_result
            ) as patch_scene:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=engine,
                    cache_root=cache,
                    live_root=live,
                    nonce=live.name,
                    memory=FakeMemory(),
                    neural=object(),
                    translate_batch=translate_batch,
                    quality=lambda *_args: False,
                    stop_event=threading.Event(),
                    refresh_snapshot=lambda: 1,
                    only_kinds={3},
                    patch_scene_pcks=True,
                    patch_root=patch_root,
                )

            self.assertTrue(summary["complete"])
            self.assertEqual(summary["choice_records_total"], 2)
            self.assertEqual(summary["choice_pending_total"], 2)
            self.assertEqual(summary["choice_patchable_total"], 2)
            self.assertEqual(summary["patched_scenes"], 1)
            self.assertEqual(summary["patched_strings"], 2)
            patch_scene.assert_called_once()
            self.assertEqual(patch_scene.call_args.kwargs["patch_root"], patch_root)
            self.assertEqual(scene.read_bytes(), make_scene_pck("seen01003"))


    def test_cached_type3_options_are_reapplied_to_restored_pcks_without_new_opus_calls(self):
        from unittest.mock import patch
        import siglus_live_preparation as preparation

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            game = root / "game"
            cache = root / "cache"
            live = cache / "live" / "fedcba9876543210fedcba9876543210"
            patch_root = game / "IA Traductora" / ".local" / "SiglusBeta" / "scene-patches"
            game.mkdir()
            cache.mkdir()
            (cache / "live").mkdir()
            live.mkdir()
            engine = game / "SiglusEngine_SteamEN.exe"
            scene = game / "SceneEN.pck"
            cli = root / "siglus-ssu.exe"
            engine.write_bytes(b"engine-fixture")
            scene.write_bytes(make_scene_pck("seen01003"))
            cli.write_text("fixture", encoding="utf-8")

            options = [
                ("Choose the silver key", "Elige la llave plateada"),
                ("Choose the bronze key", "Elige la llave de bronce"),
            ]

            def prepare_scene(_scene, digest, map_dir, *_args):
                map_dir.mkdir(parents=True, exist_ok=True)
                map_file = map_dir / "seen01003.dat.csv"
                with map_file.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.writer(stream, lineterminator="\r\n")
                    writer.writerow(["index", "kind", "original", "replacement"])
                    for index, (source, target) in enumerate(options, 1):
                        writer.writerow([str(index), "3", source, target])
                (map_dir / "complete.json").write_text(json.dumps({
                    "schema": "ia-siglus-live-scene-maps-v3",
                    "scene": _scene.name,
                    "sha256": digest,
                    "profile": 4,
                    "profile_validation": "roundtrip-v1",
                    "choice_anchor_count": 0,
                    "maps": ["seen01003.dat.csv"],
                }), encoding="ascii")
                return True

            patch_result = {
                "patched_scenes": 1,
                "patched_strings": 2,
                "patched_texts": sorted(target for _, target in options),
            }
            with patch.object(
                preparation, "_prepare_scene_maps", side_effect=prepare_scene
            ), patch.object(
                preparation, "_patch_scene_pck", return_value=patch_result
            ) as patch_scene:
                summary = prewarm_siglus_scenes(
                    cli=cli,
                    game_engine=engine,
                    cache_root=cache,
                    live_root=live,
                    nonce=live.name,
                    memory=FakeMemory(),
                    neural=object(),
                    translate_batch=lambda *_args: self.fail(
                        "validated option translations should be reused from the map checkpoint"
                    ),
                    quality=lambda *_args: False,
                    stop_event=threading.Event(),
                    refresh_snapshot=lambda: 1,
                    only_kinds={3},
                    patch_scene_pcks=True,
                    patch_root=patch_root,
                )

            self.assertTrue(summary["complete"])
            self.assertEqual(summary["choice_pending_total"], 0)
            self.assertEqual(summary["choice_patchable_total"], 2)
            self.assertEqual(summary["patched_scenes"], 1)
            self.assertEqual(summary["patched_strings"], 2)
            patch_scene.assert_called_once()


if __name__ == "__main__":
    unittest.main()
