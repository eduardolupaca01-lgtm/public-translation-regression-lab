from pathlib import Path
import csv
import json
import os
import sys
import tempfile
import threading
import unittest

WORKER = Path(__file__).resolve().parents[1] / "worker"
sys.path.insert(0, str(WORKER))

from siglus_live_preparation import (
    _detect_profile_from_roundtrip,
    _map_record_text,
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


class SiglusLivePreparationTests(unittest.TestCase):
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
                "#!/usr/bin/env python3\\n"
                "import json, sys\\n"
                "from pathlib import Path\\n"
                "args = sys.argv[1:]\\n"
                "report = Path(args[args.index('--report-json') + 1])\\n"
                "scene = Path(args[-1])\\n"
                "report.write_text(json.dumps({'results':[{'path':str(scene),'status':'PAYLOAD_SAME','profile':8}]}), encoding='utf-8')\\n",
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
                "#!/usr/bin/env python3\\n"
                "import json, sys\\n"
                "from pathlib import Path\\n"
                "args = sys.argv[1:]\\n"
                "report = Path(args[args.index('--report-json') + 1])\\n"
                "scene = Path(args[-1])\\n"
                "report.write_text(json.dumps({'results':[{'path':str(scene),'status':'SKIP','profile':0}]}), encoding='utf-8')\\n",
                encoding="utf-8",
            )
            cli.chmod(0o755)
            profile = _detect_profile_from_roundtrip(
                cli, scene, work, threading.Event()
            )
            self.assertIsNone(profile)

    @unittest.skipIf(os.name == "nt", "the fake CLI fixture uses a POSIX executable script")
    def test_scene_preparation_prioritizes_choices_and_resumes_from_persisted_maps(self):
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
            scene.write_bytes(b"original-scene-fixture")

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
                "        if include_choices:\n"
                "            writer.writerow(['2','3','Use something she likes','Use something she likes'])\n"
                "            writer.writerow(['3','3','Use something she dislikes','Use something she dislikes'])\n"
                "        else:\n"
                "            writer.writerow(['2','3','Unrecognized choice text','Unrecognized choice text'])\n"
                "if args[0] == '-x':\n"
                "    output = Path(args[2]) / 'output_0'\n"
                "    output.mkdir(parents=True, exist_ok=True)\n"
                "    (output / 'seen01003.ss').write_bytes(b'SELBTN(\\\"Use something she likes\\\")\\nSELBTN(\\\"Use something she dislikes\\\")')\n"
                "    (output / 'seen01003.dat').write_text('choice-scene', encoding='ascii')\n"
                "    (output / 'small.dat').write_text('smaller-wrong-probe', encoding='ascii')\n"
                "    (output / 'gameexe.dat').write_text('ignored', encoding='ascii')\n"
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
            self.assertEqual(summary["texts_total"], 3)
            self.assertEqual(summary["texts_translated"], 3)
            self.assertEqual(
                summary["choice_sources_found"],
                ["Use something she dislikes", "Use something she likes"],
            )
            self.assertEqual(
                batches[0],
                ["Use something she likes", "Use something she dislikes",
                 "Hello from scene."],
            )
            self.assertTrue(snapshot_refreshes)
            self.assertEqual(scene.read_bytes(), b"original-scene-fixture")

            translated_maps = list((cache / "prewarm-maps").rglob("*.dat.csv"))
            self.assertEqual(len(translated_maps), 1)
            map_state = json.loads((translated_maps[0].parent / "complete.json").read_text(encoding="ascii"))
            self.assertEqual(map_state["profile"], 4)
            self.assertEqual(map_state["profile_validation"], "selbtn-anchor-v1")
            self.assertEqual(map_state["choice_anchor_count"], 2)
            with translated_maps[0].open("r", encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(rows[1][3], "Hola desde la escena.")
            self.assertEqual(rows[2][3], "Usa algo que le guste")
            self.assertEqual(rows[3][3], "Usa algo que no le guste")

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


if __name__ == "__main__":
    unittest.main()
