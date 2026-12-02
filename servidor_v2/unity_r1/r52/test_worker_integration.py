import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r2"))
from unity_pipeline import Queue
from segmented_queue import run_slice
from preparation import build_plan, progress_snapshot

MODEL = "d" * 64


class FakeLocalOPUS:
    def __init__(self):
        self.calls = []

    def translate_complete(self, language, source):
        self.calls.append((language, source))
        return source.replace("PLAY", "JUGAR", 1)

    def translate(self, language, source):
        return self.translate_complete(language, source)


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
            finally:
                queue.close()


if __name__ == "__main__":
    unittest.main()
