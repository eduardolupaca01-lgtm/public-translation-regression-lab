import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from unity_e1.preparation import PreparationSession
from unity_e1.prepared_service import PreparedService
from unity_e1.store import TranslationStore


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
        self.service = PreparedService(self.session, start_worker=False)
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

    def test_authenticated_prepared_lookup_returns_cached_translation(self):
        with self.request("/v1/prepared-lookup", {"language":"en", "source":"PLAY"}, self.service.token) as response:
            value = json.loads(response.read().decode("utf-8"))
        self.assertEqual(value, {"found": True, "translated": "JUGAR"})

    def test_cache_miss_returns_original_policy_without_enqueuing(self):
        before = self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        with self.request("/v1/prepared-lookup", {"language":"en", "source":"PLAY NOW"}, self.service.token) as response:
            value = json.loads(response.read().decode("utf-8"))
        after = self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        self.assertEqual(value, {"found": False, "translated": None})
        self.assertEqual(before, after)

    def test_no_live_translate_or_request_endpoint_exists(self):
        for path in ("/translate", "/v1/request"):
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
