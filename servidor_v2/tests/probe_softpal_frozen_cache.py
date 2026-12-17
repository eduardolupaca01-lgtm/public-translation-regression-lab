"""Run the real frozen OPUS executable through SoftPAL's cache-only CLI.

This test is intentionally not a mocked Python module test. It checks that the
actual PyInstaller executable reads SQLite, verifies game resources, publishes
Spanish to native SoftPAL text files, and returns before gameplay.
Fixtures contain no licensed game data.
"""
import argparse
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

from test_softpal_finalize import PublishTests

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--worker",type=Path,required=True)
    args=parser.parse_args()
    source=args.worker.resolve(strict=True)
    fixture=PublishTests("test_commit_updates_only_referenced_script_words")
    fixture.setUp()
    try:
        root=fixture.root
        engine=root/"IA Traductora"/".local"/"SoftPAL"/"engine"
        engine.mkdir(parents=True)
        target=engine/"IATraductora.exe"
        shutil.copy2(source,target)
        cache=engine.parent/"cache"
        cache.mkdir()
        database=cache/"translation-memory-v2.sqlite3"
        db=sqlite3.connect(database)
        db.executescript("""
          CREATE TABLE translations(
          key_sha256 TEXT PRIMARY KEY, schema_version INTEGER NOT NULL,
          source TEXT NOT NULL, original TEXT NOT NULL,
          translated TEXT NOT NULL, created_unix INTEGER NOT NULL);
        """)
        for original,translated in (
            ("Good evening, friend.","Buenas noches."),
            ("Open the","Abre la"),
            ("front door.","puerta."),
        ):
            key=hashlib.sha256(("en\\0"+original).encode()).hexdigest()
            db.execute("INSERT INTO translations VALUES (?,?,?,?,?,0)",
                (key,2,"en",original,translated))
        db.commit()
        db.close()
        status=engine.parent/"batch"/"worker.status"
        outcome=subprocess.run([str(target),"--softpal-cache-root",str(root),
            "--diagnostic-file",str(status)],
            cwd=str(root.parent),stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,timeout=45,check=False)
        if outcome.returncode!=0:
            code="STATUS_MISSING"
            if status.exists():
                try:code=json.loads(status.read_text("utf8")).get("code","STATUS_INVALID")
                except (OSError,ValueError):code="STATUS_INVALID"
            raise RuntimeError(f"IA_SOFTPAL_PACKAGED_CACHE_FAILED exit={outcome.returncode} code={code}")
        receipt=json.loads((root/".ia-softpal-install-v1").read_text("utf8"))
        result=json.loads((root/"IA Traductora"/".local"/"SoftPAL"/"batch"/"cache.result.json").read_text("utf8"))
        text=(root/"data"/"TEXT.DAT").read_bytes()
        if result.get("schema")!="ia-softpal-cache-result-v1" or result.get("applied")!=2:
            raise RuntimeError("IA_SOFTPAL_PACKAGED_CACHE_RESULT_INVALID")
        if receipt.get("state")!="installed" or receipt.get("translated")!=2 or (
            b"Buenas noches." not in text or b"Abre la  <br> puerta." not in text
        ):
            raise RuntimeError("IA_SOFTPAL_PACKAGED_CACHE_ZERO_APPLIED")
        original=fixture.text
        if len(text)!=len(original) or (root/"data"/"script.src").read_bytes()!=fixture.patched:
            raise RuntimeError("IA_SOFTPAL_PACKAGED_CACHE_ORIGINAL_CHANGED")
        print("IA_SOFTPAL_FROZEN_CACHE_NATIVE_SPANISH_READY")
    finally:
        fixture.tearDown()

if __name__=="__main__":main()
