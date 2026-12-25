from __future__ import annotations

import ast
import io
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Response(io.BytesIO):
    def __init__(self, content=b"verified transport bytes", url="https://example.invalid/x"):
        super().__init__(content)
        self.url = url

    def geturl(self):
        return self.url


def load_download_function():
    # Test the actual composed builder function without downloading anything.
    source = (ROOT / "tools/build_unity_ra08.py").read_text("utf8")
    tree = ast.parse(source)
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "download"]
    if len(nodes) != 1:
        raise AssertionError("RA12_DOWNLOAD_FUNCTION")
    scope = {"LIMIT": 1024, "urllib": urllib}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "build_unity_ra08.py", "exec"), scope)
    return scope["download"]


class TestBuildRetry(unittest.TestCase):
    def setUp(self):
        if not (ROOT / ".ra08-fix12-source-state.json").is_file():
            self.skipTest("Fix12 source has not been composed yet")
        self.call = load_download_function()

    def test_transient_503_recovers(self):
        err = urllib.error.HTTPError("https://example.invalid/x", 503, "busy", {}, None)
        with patch("urllib.request.urlopen", side_effect=[err, Response(b"OK")]) as opened, patch("time.sleep"):
            self.assertEqual(self.call("https://example.invalid/x"), b"OK")
            self.assertEqual(opened.call_count, 2)

    def test_404_remains_an_error(self):
        err = urllib.error.HTTPError("https://example.invalid/x", 404, "missing", {}, None)
        with patch("urllib.request.urlopen", side_effect=err) as opened, patch("time.sleep"):
            with self.assertRaises(urllib.error.HTTPError):
                self.call("https://example.invalid/x")
            self.assertEqual(opened.call_count, 1)

    def test_https_and_size_guards_not_retried(self):
        for response, reason in [(Response(b"OK", "http://example.invalid/x"), "HTTPS_REQUIRED"),
                                 (Response(b"too long"), "DOWNLOAD_LIMIT")]:
            with patch("urllib.request.urlopen", return_value=response) as opened, patch("time.sleep"):
                with self.assertRaisesRegex(RuntimeError, reason):
                    self.call("https://example.invalid/x", cap=3)
                self.assertEqual(opened.call_count, 1)


if __name__ == "__main__":
    unittest.main()
