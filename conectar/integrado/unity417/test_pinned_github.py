"""Network-free tests for the Unity R17 official source fallback."""
import base64
import hashlib
import io
import json
import unittest
import urllib.error

import pinned_github as p


class Response(io.BytesIO):
    def __init__(self, raw, url):
        super().__init__(raw)
        self.url = url

    def geturl(self):
        return self.url


class Sources(unittest.TestCase):
    def setUp(self):
        self.raw = b"neutral build input"
        oid = hashlib.sha1(b"blob " + str(len(self.raw)).encode() + b"\0" + self.raw).hexdigest()
        self.blob = p.Blob(p.BEP, p.BEP_COMMIT, "neutral.bin", oid, len(self.raw),
                           hashlib.sha256(self.raw).hexdigest())
        self.cache = {}
        self.calls = []
        self.waits = []

    def packed(self, raw=None):
        raw = self.raw if raw is None else raw
        return json.dumps(dict(sha=self.blob.oid, size=self.blob.size, encoding="base64",
                               content=base64.b64encode(raw).decode())).encode()

    def fetch(self, opener, git_reader=None, cap=1024):
        if git_reader is None:
            def git_reader(blob):
                raise AssertionError("unnecessary Git call")
        return p.fetch_blob(self.blob, cap, opener=opener, sleeper=self.waits.append,
                            git_reader=git_reader, cache=self.cache,
                            report=lambda *a, **k: None)

    def test_api_avoids_unavailable_raw_and_cache_reverified(self):
        def opener(req, timeout):
            self.calls.append(req.full_url)
            self.assertEqual(req.full_url, self.blob.api)
            return Response(self.packed(), req.full_url)
        self.assertEqual(self.fetch(opener), self.raw)
        self.assertEqual(self.fetch(opener), self.raw)
        self.assertEqual(self.calls, [self.blob.api])
        self.cache[self.blob] = b"x" * len(self.raw)
        with self.assertRaisesRegex(ValueError, "SOURCE_GIT_BLOB"):
            self.fetch(opener)

    def test_api_503_uses_same_pinned_raw(self):
        def opener(req, timeout):
            self.calls.append(req.full_url)
            if req.full_url == self.blob.api:
                raise urllib.error.HTTPError(req.full_url, 503, "unavailable", None, None)
            return Response(self.raw, req.full_url)
        self.assertEqual(self.fetch(opener), self.raw)
        self.assertEqual(self.calls, [self.blob.api, self.blob.raw])

    def test_both_503_use_pinned_git(self):
        def opener(req, timeout):
            self.calls.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, 503, "Backend.max_conn reached", None, None)
        def git_reader(blob):
            self.calls.append("git")
            self.assertEqual(blob, self.blob)
            return self.raw
        self.assertEqual(self.fetch(opener, git_reader), self.raw)
        self.assertEqual(self.calls, [self.blob.api, self.blob.raw, "git"])

    def test_corrupt_api_data_never_accepted(self):
        def opener(req, timeout):
            if req.full_url == self.blob.api:
                return Response(self.packed(b"x" * len(self.raw)), req.full_url)
            return Response(self.raw, req.full_url)
        self.assertEqual(self.fetch(opener), self.raw)
        self.assertEqual(self.cache[self.blob], self.raw)

    def test_wrong_bytes_all_routes_fail_closed(self):
        def opener(req, timeout):
            invalid = b"x" * len(self.raw)
            return Response(self.packed(invalid) if req.full_url == self.blob.api else invalid, req.full_url)
        with self.assertRaisesRegex(RuntimeError, "PINNED_SOURCE_UNAVAILABLE"):
            self.fetch(opener, lambda blob: b"x" * len(self.raw))
        self.assertEqual(self.waits, [8, 25, 60])
        self.assertFalse(self.cache)

    def test_wrong_sha256_rejected_even_with_matching_git_blob(self):
        wrong = p.Blob(self.blob.repo, self.blob.ref, self.blob.path,
                       self.blob.oid, self.blob.size, "0" * 64)
        with self.assertRaisesRegex(ValueError, "SOURCE_SHA256"):
            p.verified(wrong, self.raw, 1024)

    def test_reject_wrong_redirect_and_too_small_cap(self):
        with self.assertRaisesRegex(ValueError, "SOURCE_REDIRECT"):
            p.request(self.blob.raw, 1024, opener=lambda r, timeout: Response(self.raw, "https://example.invalid/file"))
        with self.assertRaisesRegex(ValueError, "SOURCE_CAP"):
            self.fetch(lambda *a, **k: None, cap=1)

    def test_unknown_url_rejected(self):
        with self.assertRaisesRegex(ValueError, "UNKNOWN_SOURCE"):
            p.pinned_github("https://example.invalid/any.bin", 1024)


if __name__ == "__main__":
    unittest.main()
