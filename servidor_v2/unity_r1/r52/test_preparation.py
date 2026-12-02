import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r2"))
from unity_pipeline import Queue
from preparation import (
    InitialGate,
    PreparedSession,
    build_candidates,
    build_plan,
    guess_source_language,
    progress_snapshot,
    is_prepared_request,
    publish_progress,
    scan_inventory,
    sidecar_directory,
)

MODEL = "a" * 64
EXE_SHA = "b" * 64


def unit(text, index, language="en", path=None, source_kind="unity_structured_json"):
    path = path or f"Game_Data/StreamingAssets/strings-{index}.json"
    return {
        "unit_id": f"old-{index}",
        "source_language": language,
        "context_group": f"context-{index}",
        "text": text,
        "occurrence_count": 1,
        "occurrences": [{
            "context": path,
            "source_location": path,
            "source_kind": source_kind,
        }],
    }


def inventory(units):
    return {
        "translation_units": units,
        "files": [{
            "path": "Game_Data/StreamingAssets/strings.json",
            "size": 128,
            "sha256": "c" * 64,
            "parse_state": "structured_read",
        }],
        "counts": {"files_scanned": 1},
        "complete": True,
    }


def resource_plan(paths):
    return {
        "by_path": {
            path: {"label": "catalog", "tier": value}
            for path, value in paths.items()
        }
    }


class R52PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.queue = Queue(self.root)

    def tearDown(self):
        self.queue.close()
        self.temp.cleanup()

    def make_plan(self, units, tiers=None, initial_limit=48, model=MODEL, exe_sha=EXE_SHA):
        paths = {}
        for row in units:
            path = row["occurrences"][0]["source_location"]
            paths[path] = tiers[path] if tiers and path in tiers else 0
        return build_plan(
            self.queue,
            inventory(units),
            resource_plan(paths),
            model,
            executable_sha256=exe_sha,
            initial_limit=initial_limit,
        )

    @staticmethod
    def complete_one(queue, model=MODEL):
        claimed = queue.claim(1, model=model)
        if not claimed:
            raise AssertionError("expected a queued preparation job")
        key, lease, _language, source, _priority = claimed[0]
        numbers = "".join(ch for ch in source if ch.isdigit())
        answer = "JUGAR" + ((" " + numbers) if numbers else "")
        if not queue.complete(key, lease, answer):
            raise AssertionError("fixture translation did not pass the queue quality gate")
        return key

    def complete_initial(self, plan):
        completed = []
        for _ in range(plan["initial_total"]):
            completed.append(self.complete_one(self.queue, plan["model"]))
        return completed

    def test_language_detection_is_conservative(self):
        self.assertEqual(guess_source_language("PLAY"), "en")
        self.assertEqual(guess_source_language("Open the door now"), "en")
        self.assertIsNone(guess_source_language("Bonjour le monde"))
        self.assertIsNone(guess_source_language("Olá tudo bem"))
        self.assertEqual(guess_source_language("こんにちは"), "ja")
        self.assertIsNone(guess_source_language("Jugar ahora"))
        self.assertIsNone(guess_source_language("Iniciar juego"))
        self.assertIsNone(guess_source_language("开始"))
        self.assertIsNone(guess_source_language("保存", "und"))
        self.assertEqual(guess_source_language("保存", "ja"), "ja")

    def test_custom_component_candidates_are_not_queued_automatically(self):
        rows = [
            unit("PLAY", 1, "en", source_kind="unity_custom_component_candidate"),
            unit("Jugar ahora", 2, "und"),
            unit("开始", 3, "und"),
            unit("OPTIONS", 4, "en"),
        ]
        candidates, excluded = build_candidates(inventory(rows), resource_plan({}))
        self.assertEqual([row["text"] for row in candidates], ["OPTIONS"])
        self.assertEqual(excluded["custom_component_candidate"], 1)
        self.assertEqual(excluded["language_unresolved"], 2)

    def test_r51_scanner_extracts_explicit_catalog_text_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "Game_Data" / "StreamingAssets" / "localization.json"
            target.parent.mkdir(parents=True)
            original = json.dumps({
                "schema": "unity-ia-catalog-v1",
                "entries": [
                    {"key": "menu.play", "context": "menu", "en": "PLAY", "ja": "プレイ"},
                ],
            }, ensure_ascii=False).encode("utf-8")
            target.write_bytes(original)
            report, plan = scan_inventory(
                root,
                "6000.3.17f1",
                "mono",
                "x64",
                parse_unity_objects=False,
            )
            self.assertEqual(target.read_bytes(), original)
            self.assertEqual(report["counts"]["text_entries"], 2)
            self.assertEqual(plan["by_path"]["Game_Data/StreamingAssets/localization.json"]["label"], "streaming_text")
            candidates, _excluded = build_candidates(report, plan)
            self.assertEqual({row["language"] for row in candidates}, {"en", "ja"})
            self.assertEqual(len(candidates), 2)

    def test_first_48_are_high_priority_and_remaining_jobs_are_background(self):
        rows = [
            unit(f"PLAY {index}", index, "en", path=f"Game_Data/StreamingAssets/s-{index}.json")
            for index in range(55)
        ]
        tiers = {
            f"Game_Data/StreamingAssets/s-{index}.json": (0 if index < 20 else 1 if index < 48 else 6)
            for index in range(55)
        }
        plan = self.make_plan(rows, tiers=tiers)
        self.assertEqual(plan["total"], 55)
        self.assertEqual(plan["initial_total"], 48)
        priorities = dict(self.queue.db.execute("SELECT id,priority FROM queue WHERE model=?", (MODEL,)).fetchall())
        initial_ids = {job["queue_id"] for job in plan["jobs"] if job["initial"]}
        background_ids = {job["queue_id"] for job in plan["jobs"] if not job["initial"]}
        self.assertEqual({priorities[key] for key in initial_ids}, {0})
        self.assertEqual({priorities[key] for key in background_ids}, {2})
        self.assertEqual([job["resource_tier"] for job in plan["jobs"][:20]], [0] * 20)

    def test_progress_and_queue_resume_without_duplicate_inference_jobs(self):
        rows = [unit(f"PLAY {index}", index, "en") for index in range(5)]
        plan = self.make_plan(rows, initial_limit=3)
        self.complete_one(self.queue)
        self.complete_one(self.queue)
        snapshot = progress_snapshot(self.queue, plan)
        self.assertEqual((snapshot["done"], snapshot["initial_done"], snapshot["pending"]), (2, 2, 3))
        count_before = self.queue.db.execute("SELECT count(*) FROM queue WHERE model=?", (MODEL,)).fetchone()[0]
        self.queue.close()
        self.queue = Queue(self.root)
        plan_again = self.make_plan(rows, initial_limit=3)
        count_after = self.queue.db.execute("SELECT count(*) FROM queue WHERE model=?", (MODEL,)).fetchone()[0]
        resumed = progress_snapshot(self.queue, plan_again)
        self.assertEqual(count_before, 5)
        self.assertEqual(count_after, 5)
        self.assertEqual((resumed["done"], resumed["initial_done"]), (2, 2))

    def test_skip_releases_this_launch_but_next_launch_shows_gate_again(self):
        plan = self.make_plan([unit(f"PLAY {index}", index, "en") for index in range(4)], initial_limit=3)
        marker = sidecar_directory(self.root) / "initial-settled-v1.json"
        gate = InitialGate(marker, plan, initial_done=0)
        self.assertTrue(gate.active)
        gate.skip()
        self.assertEqual(gate.reason, "user-skip")
        self.assertFalse(marker.exists())
        reopened = InitialGate(marker, plan, initial_done=1)
        self.assertTrue(reopened.active)
        self.assertEqual(reopened.remaining_seconds, 25)

    def test_25_second_timeout_does_not_persist_ready_marker(self):
        plan = self.make_plan([unit(f"PLAY {index}", index, "en") for index in range(4)], initial_limit=3)
        marker = sidecar_directory(self.root) / "initial-settled-v1.json"
        now = [100.0]
        gate = InitialGate(marker, plan, initial_done=0, clock=lambda: now[0])
        now[0] += 25.1
        self.assertFalse(gate.tick({"initial_done": 0, "state": "working"}))
        self.assertEqual(gate.reason, "timeout")
        self.assertFalse(marker.exists())
        self.assertTrue(InitialGate(marker, plan, initial_done=0).active)

    def test_initial_group_completion_persists_marker_but_background_continues(self):
        rows = [unit(f"PLAY {index}", index, "en") for index in range(55)]
        plan = self.make_plan(rows, initial_limit=48)
        marker = sidecar_directory(self.root) / "initial-settled-v1.json"
        gate = InitialGate(marker, plan, initial_done=0)
        self.complete_initial(plan)
        snapshot = progress_snapshot(self.queue, plan)
        self.assertEqual((snapshot["initial_done"], snapshot["done"], snapshot["pending"]), (48, 48, 7))
        self.assertFalse(gate.tick(snapshot))
        self.assertEqual(gate.reason, "initial-settled")
        self.assertTrue(marker.is_file())
        reopened = InitialGate(marker, plan, initial_done=snapshot["initial_done"])
        self.assertFalse(reopened.active)
        self.assertEqual(reopened.reason, "already-settled")
        self.assertEqual(progress_snapshot(self.queue, plan)["pending"], 7)

    def test_rejected_initial_jobs_are_terminal_but_not_counted_as_ready(self):
        rows = [unit("PLAY", 1, "en"), unit("OPTIONS", 2, "en")]
        plan = self.make_plan(rows, initial_limit=2)
        claimed = self.queue.claim(1, model=MODEL)[0]
        key, lease, _language, _source, _priority = claimed
        self.assertTrue(self.queue.fail(key, lease, "fixture-rejected", retry=False))
        self.complete_one(self.queue)
        snapshot = progress_snapshot(self.queue, plan)
        self.assertEqual(snapshot["initial_done"], 2)
        self.assertEqual(snapshot["initial_ready"], 1)
        self.assertEqual(snapshot["initial_rejected"], 1)
        gate = InitialGate(sidecar_directory(self.root) / "initial-settled-v1.json", plan, initial_done=2)
        self.assertFalse(gate.active)
        self.assertEqual(gate.reason, "initial-settled")

    def test_empty_inventory_does_not_show_gate_again(self):
        plan = self.make_plan([], initial_limit=48)
        marker = sidecar_directory(self.root) / "initial-settled-v1.json"
        gate = InitialGate(marker, plan, initial_done=0)
        self.assertFalse(gate.active)
        self.assertEqual(gate.reason, "no-candidates")
        self.assertTrue(marker.is_file())
        self.assertFalse(InitialGate(marker, plan, initial_done=0).active)

    def test_progress_file_contains_counts_not_source_text(self):
        plan = self.make_plan([unit("PRIVATE DIALOGUE", 1, "en")], initial_limit=1)
        snapshot = progress_snapshot(self.queue, plan)
        marker = sidecar_directory(self.root) / "initial-settled-v1.json"
        gate = InitialGate(marker, plan, initial_done=0)
        path = sidecar_directory(self.root) / "auto-progress-v1.json"
        record = publish_progress(path, plan, snapshot, gate, phase="working")
        raw = path.read_text(encoding="utf-8")
        self.assertEqual(record["schema"], "ia-unity-r52-progress-v1")
        self.assertNotIn("PRIVATE DIALOGUE", raw)
        self.assertNotIn("source_location", raw)
        self.assertEqual(record["initial_total"], 1)


    def test_prepared_session_scans_queues_and_publishes_settled_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "Game_Data" / "StreamingAssets" / "localization.json"
            target.parent.mkdir(parents=True)
            original = json.dumps({
                "schema": "unity-ia-catalog-v1",
                "entries": [
                    {"key": "menu.play", "context": "menu", "en": "PLAY", "ja": "プレイ"},
                ],
            }, ensure_ascii=False).encode("utf-8")
            target.write_bytes(original)
            session = PreparedSession(
                root,
                "6000.3.17f1",
                "mono",
                "x64",
                MODEL,
                executable_sha256=EXE_SHA,
                parse_unity_objects=False,
            )
            self.assertEqual(session.plan["total"], 2)
            self.assertEqual(session.snapshot()["phase"], "queued")
            self.assertTrue(session.snapshot()["gate_active"])
            self.assertTrue(session.progress_path.is_file())
            self.assertTrue(session.initial_lines_path.is_file())
            index = json.loads(session.initial_lines_path.read_text(encoding="utf-8"))
            self.assertEqual(index["schema"], "ia-unity-r52-initial-lines-v1")
            self.assertEqual(index["initial_total"], 2)
            self.assertEqual(len(index["lines"]), 2)
            self.assertEqual({row["language"] for row in index["lines"]}, {"en", "ja"})
            queue = Queue(root)
            try:
                while session.last_progress["initial_done"] < 2:
                    claimed = queue.claim(1, model=MODEL)
                    self.assertTrue(claimed)
                    key, lease, _language, _source, _priority = claimed[0]
                    self.assertTrue(queue.complete(key, lease, "JUGAR"))
                    session.refresh(queue)
                self.assertEqual(session.last_progress["initial_ready"], 2)
                self.assertFalse(session.snapshot()["gate_active"])
                self.assertEqual(session.snapshot()["phase"], "complete")
                self.assertEqual(session.snapshot()["gate_reason"], "initial-settled")
                self.assertTrue(session.marker_path.is_file())
                marker = json.loads(session.marker_path.read_text(encoding="utf-8"))
                self.assertEqual(marker["schema"], "ia-unity-r52-initial-settled-v1")
                self.assertTrue(marker["settled"])
                progress = session.progress_path.read_text(encoding="utf-8")
                self.assertNotIn("PLAY", progress)
                self.assertEqual(target.read_bytes(), original)
            finally:
                queue.close()



    def test_prepared_request_guard_uses_exact_r5_identity_and_rejects_new_text(self):
        row = unit(
            "プレイ",
            10,
            "ja",
            path="Game_Data/StreamingAssets/strings-ja.json",
        )
        plan = self.make_plan([row], initial_limit=1)
        job = plan["jobs"][0]
        self.assertTrue(is_prepared_request(
            plan, job["context"], job["line_id"], job["language"], row["text"]
        ))
        self.assertFalse(is_prepared_request(
            plan, job["context"], job["line_id"], job["language"], "未登録の文章"
        ))
        self.assertFalse(is_prepared_request(
            plan, "new-scene", "new-line", "en", "UNSCANNED TEXT"
        ))


if __name__ == "__main__":
    unittest.main()
