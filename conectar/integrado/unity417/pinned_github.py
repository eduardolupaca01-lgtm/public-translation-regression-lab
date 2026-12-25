"""Build-only transport for the same official, immutable Unity references.

No third-party mirror, production download, alternate version or synthetic
reference is accepted. Original caller-side hashes remain in force.
"""
from __future__ import annotations
import base64
from dataclasses import dataclass
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request


@dataclass(frozen=True)
class Blob:
    repo: str
    ref: str
    path: str
    oid: str
    size: int
    sha256: str = ""
    normalize_lf: bool = False

    @property
    def raw(self):
        return "https://raw.githubusercontent.com/" + self.repo + "/" + self.ref + "/" + self.path

    @property
    def api(self):
        return "https://api.github.com/repos/" + self.repo + "/git/blobs/" + self.oid


BEP = "BepInEx/BepInEx"
BEP_COMMIT = "dbc82f05b8ea34833de5b6a723eb60dd8398e0b1"
CORE = Blob(BEP, BEP_COMMIT,
            "Runtimes/Unity/BepInEx.Unity.IL2CPP/lib/UnityEngine.CoreModule.dll",
            "3564143412ce01b179b65c6d7e70a7fb4a8c583a", 2086912,
            "4bcc37f551deec1d85256cb5941241724680fbe98a94b19b29ec6f92dc7720d6")
BEP_LICENSE = Blob(BEP, BEP_COMMIT, "LICENSE",
                   "bb491d79d0106a76f7ddead626fe9fae5f6f8e2f", 25338,
                   "f2ceca48af033d8adf337a8f9453e633cfad10a1f8c9fec2e5ae55a2d8ffe952", True)
DOTNET_LICENSE = Blob("dotnet/runtime", "v6.0.7", "LICENSE.TXT",
                      "984713a49622a96da110443c15477613bc12656b", 1116)
DOTNET_NOTICE = Blob("dotnet/runtime", "v6.0.7", "THIRD-PARTY-NOTICES.TXT",
                     "e8185f3ca0d53ac277dfe129bf045ae946b50c9e", 46771)
SOURCES = {b.raw: b for b in (CORE, BEP_LICENSE, DOTNET_LICENSE, DOTNET_NOTICE)}
CACHE = {}


def verified(blob, raw, cap):
    if not isinstance(raw, bytes) or len(raw) != blob.size or not 0 < len(raw) <= cap:
        raise ValueError("UNITY_417_SOURCE_SIZE")
    oid = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
    if oid != blob.oid:
        raise ValueError("UNITY_417_SOURCE_GIT_BLOB")
    check = raw.replace(b"\r\n", b"\n") if blob.normalize_lf else raw
    if blob.sha256 and hashlib.sha256(check).hexdigest() != blob.sha256:
        raise ValueError("UNITY_417_SOURCE_SHA256")
    return raw


def request(url, limit, *, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Servidor-Unity-R17-source",
        "Accept": "application/vnd.github+json" if url.startswith("https://api.github.com/") else "application/octet-stream",
    })
    with opener(req, timeout=45) as response:
        dest = urllib.parse.urlsplit(response.geturl())
        if dest.scheme != "https" or dest.hostname not in {"api.github.com", "raw.githubusercontent.com"}:
            raise ValueError("UNITY_417_SOURCE_REDIRECT")
        raw = response.read(limit + 1)
    if not 0 < len(raw) <= limit:
        raise ValueError("UNITY_417_SOURCE_RESPONSE_SIZE")
    return raw


def api_bytes(blob, cap, opener):
    obj = json.loads(request(blob.api, 2 * cap + 65536, opener=opener))
    if (not isinstance(obj, dict) or obj.get("sha") != blob.oid or
            obj.get("size") != blob.size or obj.get("encoding") != "base64" or
            not isinstance(obj.get("content"), str)):
        raise ValueError("UNITY_417_SOURCE_API_IDENTITY")
    return base64.b64decode("".join(obj["content"].split()), validate=True)


def git_bytes(blob):
    # Only the small pinned BepInEx source repository. Avoid fetching the
    # much larger dotnet/runtime repository for two tiny notice files.
    if blob.repo != BEP or blob.ref != BEP_COMMIT:
        raise ValueError("UNITY_417_SOURCE_GIT_SCOPE")
    with tempfile.TemporaryDirectory(prefix="unity-r17-git-source-") as tmp:
        def git(*args):
            return subprocess.check_output(["git", "-C", tmp, *args], timeout=180)
        git("init", "--quiet")
        git("remote", "add", "origin", "https://github.com/" + blob.repo + ".git")
        git("fetch", "--depth=1", "--no-tags", "origin", blob.ref)
        if git("rev-parse", "FETCH_HEAD").decode("ascii").strip() != blob.ref:
            raise ValueError("UNITY_417_SOURCE_GIT_COMMIT")
        if git("rev-parse", "FETCH_HEAD:" + blob.path).decode("ascii").strip() != blob.oid:
            raise ValueError("UNITY_417_SOURCE_GIT_PATH")
        if int(git("cat-file", "-s", blob.oid)) != blob.size:
            raise ValueError("UNITY_417_SOURCE_GIT_SIZE")
        return git("cat-file", "blob", blob.oid)


def fetch_blob(blob, cap, *, opener=urllib.request.urlopen, sleeper=time.sleep,
               git_reader=git_bytes, cache=None, report=print):
    if blob.size <= 0 or blob.size > cap:
        raise ValueError("UNITY_417_SOURCE_CAP")
    cache = CACHE if cache is None else cache
    if blob in cache:
        return verified(blob, cache[blob], cap)
    routes = (
        ("api", lambda: api_bytes(blob, cap, opener)),
        ("raw", lambda: request(blob.raw, cap, opener=opener)),
    )
    errors = []
    # First alternate transport immediately. If both are busy, back off,
    # then retry with progressively longer waits instead of seven seconds.
    for delay in (0, 8, 25, 60):
        if delay:
            sleeper(delay)
        for route, reader in routes:
            try:
                raw = verified(blob, reader(), cap)
            except (ValueError, OSError, TimeoutError, http.client.HTTPException) as exc:
                errors.append(type(exc).__name__)
                report("UNITY_417_SOURCE_ROUTE_RETRY " + blob.path + " " + route + " " + type(exc).__name__, flush=True)
                continue
            cache[blob] = raw
            report("UNITY_417_SOURCE_VERIFIED " + blob.path + " " + route, flush=True)
            return raw
        # Git is independent of the API/raw object delivery services and
        # uses the same upstream commit and blob, not a substitute binary.
        if blob.repo == BEP and delay == 0:
            try:
                raw = verified(blob, git_reader(blob), cap)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                errors.append(type(exc).__name__)
                report("UNITY_417_SOURCE_ROUTE_RETRY " + blob.path + " git " + type(exc).__name__, flush=True)
            else:
                cache[blob] = raw
                report("UNITY_417_SOURCE_VERIFIED " + blob.path + " git", flush=True)
                return raw
    raise RuntimeError("UNITY_417_PINNED_SOURCE_UNAVAILABLE " + blob.path + " " + ",".join(errors))


def pinned_github(url, cap):
    if url not in SOURCES:
        raise ValueError("UNITY_417_UNKNOWN_SOURCE")
    return fetch_blob(SOURCES[url], cap)


def prefetch_github():
    # Fetch and verify before the costly C# native build. Subsequent
    # caller-side downloads read the identical, reverified in-process bytes.
    for blob in SOURCES.values():
        pinned_github(blob.raw, max(blob.size, 1) + 4096)
    print("UNITY_417_ALL_PINNED_GITHUB_SOURCES_READY", flush=True)
