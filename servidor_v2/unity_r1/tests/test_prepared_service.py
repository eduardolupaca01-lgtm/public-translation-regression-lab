import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from unity_r1.preparation import PreparationSession
from unity_r1.prepared_service import PreparedService
from unity_r1.store import TranslationStore


class FakeOpus:
    def translate(self, language, text):
        return text.replace("PLAY", "JUGAR")


class PreparedServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TranslationStore(Path(self.tmp.name) / "cache.sqlite3")
        inventory = {"units": [{"id":"play", "context":"menu", "language":"en", "text":"PLAY", "source_path":"strings.csv", "priority":1}]}
        self.session = PreparationSession(self.store, FakeOpus(), "game", inventory, "model")
        self.session.drain()
        self.service = PreparedService(self.session, start_worker=False, diagnostics_provider=lambda: {
            "schema": "unity-r1-session-diagnostics-v1",
            "status": "pilot-confirmation-required",
            "compatibility": {"schema": "unity-r1-compatibility-report-v1", "state": "pilot-eligible"},
            "diagnostic": None,
        })
        self.port = self.service.start()

    def tearDown(self):
        self.service.close()
        self.store.close()
        self.tmp.cleanup()

    def request(self, path, body=None, token=None, origin=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {}
        if token is not None: headers["X-IA-Token"] = token
        if origin is not None: headers["Origin"] = origin
        if data is not None: headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers, method="GET" if data is None else "POST")
        return urllib.request.urlopen(req, timeout=3)

    def test_server_uses_joinable_request_threads(self):
        self.assertFalse(self.service.server.daemon_threads)
        self.assertTrue(self.service.server.block_on_close)

    def test_authenticated_diagnostics_endpoint_returns_session_state(self):
        with self.request("/v1/diagnostics", token=self.service.token) as response:
            value = json.loads(response.read().decode("utf-8"))
        self.assertEqual(value["schema"], "unity-r1-session-diagnostics-v1")
        self.assertEqual(value["status"], "pilot-confirmation-required")

    def test_unconfigured_diagnostics_uses_r1_schema(self):
        service = PreparedService(self.session, start_worker=False)
        port = service.start()
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/diagnostics",
                headers={"X-IA-Token": service.token},
            )
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request, timeout=3)
            value = json.loads(caught.exception.read().decode("utf-8"))
            self.assertEqual(value["schema"], "unity-r1-session-diagnostics-v1")
            self.assertEqual(value["code"], "UNITY_R1_DIAGNOSTICS_PROVIDER_NOT_CONFIGURED")
        finally:
            service.close()

    def test_authenticated_compatibility_endpoint_returns_report(self):
        with self.request("/v1/compatibility", token=self.service.token) as response:
            value = json.loads(response.read().decode("utf-8"))
        self.assertEqual(value["schema"], "unity-r1-compatibility-report-v1")
        self.assertEqual(value["state"], "pilot-eligible")

    def test_diagnostics_endpoint_rejects_missing_token_and_origin(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.request("/v1/diagnostics")
        self.assertEqual(caught.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.request("/v1/diagnostics", token=self.service.token, origin="https://example.com")
        self.assertEqual(caught.exception.code, 403)

    def test_authenticated_prepared_lookup_returns_cached_translation(self):
        with self.request("/v1/prepared-lookup", {"language":"en", "source":"PLAY"}, self.service.token) as response:
            value = json.loads(response.read().decode("utf-8"))
        self.assertEqual(value, {"found": True, "translated": "JUGAR"})

    def test_cache_miss_does_not_enqueue_runtime_translation(self):
        before = self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        with self.request("/v1/prepared-lookup", {"language":"en", "source":"PLAY NOW"}, self.service.token) as response:
            value = json.loads(response.read().decode("utf-8"))
        self.assertEqual(value, {"found": False, "translated": None})
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0], before)
        self.assertIsNone(self.store.db.execute("SELECT 1 FROM jobs WHERE source='PLAY NOW'").fetchone())

    def test_repeated_cache_misses_never_create_runtime_jobs(self):
        body = {"language":"en", "source":"PLAY AGAIN"}
        for _ in range(3):
            with self.request("/v1/prepared-lookup", body, self.service.token) as response:
                self.assertFalse(json.loads(response.read().decode("utf-8"))["found"])
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM jobs WHERE source='PLAY AGAIN' AND runtime=1").fetchone()[0], 0)

    def test_no_direct_translate_or_request_endpoint_exists(self):
        for path in ("/translate", "/v1/request", "/v1/translate"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.request(path, {"language":"en", "source":"UNSCANNED"}, self.service.token)
            self.assertEqual(caught.exception.code, 404)

    def test_authentication_and_browser_origin_are_rejected(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.request("/v1/prepared-lookup", {"language":"en", "source":"PLAY"}, "wrong-token")
        self.assertEqual(caught.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.request("/v1/prepared-lookup", {"language":"en", "source":"PLAY"}, self.service.token, "https://example.com")
        self.assertEqual(caught.exception.code, 403)


if __name__ == "__main__": unittest.main()
