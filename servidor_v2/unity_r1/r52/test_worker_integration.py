import json
import sys
import urllib.request
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r2"))
sys.path.insert(1, str(HERE.parent / "r5"))
from unity_pipeline import Queue
from segmented_queue import run_slice
from unity_bridge import Bridge
from preparation import build_plan, progress_snapshot, is_prepared_request

MODEL = "d" * 64


class FakeLocalOPUS:
    def __init__(self):
        self.calls = []

    def infer(self, language, source):
        self.calls.append((language, source))
        return source.replace("PLAY", "JUGAR", 1)


class PreparedWorkerIntegrationTests(unittest.TestCase):
    def test_existing_worker_consumes_only_prequeued_static_texts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue = Queue(root)
            try:
                units = []
                paths = {}
                for index in range(55):
                    path = f"Game_Data/StreamingAssets/text-{index}.json"
                    units.append({
                        "source_language": "en",
                        "context_group": f"menu-{index}",
                        "text": f"PLAY {index}",
                        "occurrences": [{
                            "source_location": path,
                            "source_kind": "unity_structured_json",
                        }],
                    })
                    paths[path] = {"label": "streaming_text", "tier": 4}
                inventory = {
                    "translation_units": units,
                    "files": [{
                        "path": "Game_Data/StreamingAssets/texts.json",
                        "size": 4096,
                        "sha256": "e" * 64,
                        "parse_state": "structured_read",
                    }],
                    "counts": {"files_scanned": 55},
                    "complete": True,
                }
                plan = build_plan(
                    queue,
                    inventory,
                    {"by_path": paths},
                    MODEL,
                    executable_sha256="f" * 64,
                    initial_limit=48,
                )
                client = FakeLocalOPUS()
                snapshot = progress_snapshot(queue, plan)
                attempts = 0
                while snapshot["initial_done"] < 48 and attempts < 100:
                    run_slice(queue, client, MODEL)
                    snapshot = progress_snapshot(queue, plan)
                    attempts += 1

                self.assertEqual(snapshot["initial_total"], 48)
                self.assertEqual(snapshot["initial_done"], 48)
                self.assertEqual(snapshot["initial_ready"], 48)
                self.assertGreaterEqual(len(client.calls), 48)
                self.assertTrue(all(language == "en" for language, _source in client.calls))
                self.assertTrue(all(source.startswith("PLAY ") for _language, source in client.calls))
                self.assertEqual(snapshot["total"], 55)
                initial_ids = {job["queue_id"] for job in plan["jobs"] if job["initial"]}
                states = dict(queue.db.execute(
                    "SELECT id,state FROM queue WHERE model=?", (MODEL,)
                ).fetchall())
                self.assertTrue(all(states.get(key) == "done" for key in initial_ids))

                # The first native view uses the same stable Line identity.
                # Its request must reuse the prepared SQLite row without
                # triggering a second OPUS inference.
                prepared = plan["jobs"][0]
                original = next(row for row in units if row["context_group"] == prepared["context"])
                class PreparedGuard:
                    def allow_request(self, context, line_id, language, source):
                        return is_prepared_request(plan, context, line_id, language, source)

                bridge = Bridge(root, client, MODEL, preparation=PreparedGuard())
                reused = bridge.request({
                    "context": prepared["context"],
                    "line_id": prepared["line_id"],
                    "language": prepared["language"],
                    "source": original["text"],
                    "priority": 0,
                })
                self.assertEqual(reused["id"], prepared["queue_id"])
                self.assertEqual(reused["state"], "done")
                self.assertEqual(reused["translated"], original["text"].replace("PLAY", "JUGAR", 1))
                self.assertEqual(len(client.calls), 48)
                queue_count = queue.db.execute("SELECT count(*) FROM queue WHERE model=?", (MODEL,)).fetchone()[0]
                with self.assertRaisesRegex(ValueError, "not-prepared"):
                    bridge.request({
                        "context": "runtime-only-scene",
                        "line_id": "runtime-only-line",
                        "language": "en",
                        "source": "UNSCANNED TEXT",
                        "priority": 0,
                    })
                self.assertEqual(queue.db.execute("SELECT count(*) FROM queue WHERE model=?", (MODEL,)).fetchone()[0], queue_count)
                self.assertEqual(len(client.calls), 48)
            finally:
                queue.close()


    def test_preparation_status_and_skip_endpoint(self):
        class FakePreparation:
            def __init__(self):
                self.skipped = False

            def snapshot(self):
                return {
                    "phase": "preparing",
                    "gate_active": not self.skipped,
                    "remaining_seconds": 25,
                }

            def refresh(self, _queue):
                return self.snapshot()

            def skip(self):
                self.skipped = True
                return {
                    "phase": "user-skip",
                    "gate_active": False,
                    "remaining_seconds": 25,
                }

            def fail(self):
                self.skipped = True

        with tempfile.TemporaryDirectory() as directory:
            preparation = FakePreparation()
            bridge = Bridge(Path(directory), FakeLocalOPUS(), MODEL, preparation=preparation)
            port = bridge.start()
            try:
                status_request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/status",
                    headers={"X-IA-Token": bridge.token},
                )
                with urllib.request.urlopen(status_request, timeout=5) as response:
                    status = json.loads(response.read().decode("utf-8"))
                self.assertEqual(status["preparation"]["phase"], "preparing")
                self.assertTrue(status["preparation"]["gate_active"])

                skip_request = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/preparation/skip",
                    data=b"{}",
                    headers={
                        "X-IA-Token": bridge.token,
                        "Content-Type": "application/json",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(skip_request, timeout=5) as response:
                    skipped = json.loads(response.read().decode("utf-8"))
                self.assertEqual(skipped["phase"], "user-skip")
                self.assertFalse(skipped["gate_active"])
                self.assertTrue(preparation.skipped)
            finally:
                bridge.close(timeout=5)



if __name__ == "__main__":
    unittest.main()
