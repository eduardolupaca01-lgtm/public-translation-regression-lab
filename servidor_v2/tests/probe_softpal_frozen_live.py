"""Exercise the installed frozen worker with a live child and real SQLite.
No game assets are needed, and native scenario checksums must not change.
"""
import argparse
import base64
import hashlib
import json
import re
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

from test_softpal_finalize import PublishTests
from softpal_batch import live_atomic, LIVE_READY_NAME


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--worker",type=Path,required=True)
    parser.add_argument("--models",type=Path)
    args=parser.parse_args()
    fixture=PublishTests("test_commit_updates_only_referenced_script_words")
    fixture.setUp()
    child=None
    worker=None
    try:
        root=fixture.root
        side=root/"IA Traductora"/".local"/"SoftPAL"
        engine=side/"engine"
        engine.mkdir()
        if args.models is not None:
            shutil.copytree(args.models.resolve(strict=True),engine/"models")
        target=engine/"IATraductora.exe"
        shutil.copy2(args.worker.resolve(strict=True),target)
        cache=side/"cache"
        cache.mkdir()
        db=sqlite3.connect(cache/"translation-memory-v2.sqlite3")
        db.execute("CREATE TABLE translations(key_sha256 TEXT PRIMARY KEY,schema_version INTEGER NOT NULL,source TEXT NOT NULL,original TEXT NOT NULL,translated TEXT NOT NULL,created_unix INTEGER NOT NULL)")
        lines=[("Good evening, friend.","Buenas tardes, amigo."),
               ("How are you?","¿Cómo estás?"),("Open the front door.","Abre la puerta principal."),
               ("The train - and the bus are here.","El tren y el autobús están aquí.")]
        for en,es in lines:
            key=hashlib.sha256(("en\\0"+en).encode()).hexdigest()
            db.execute("INSERT INTO translations VALUES (?,?,?,?,?,0)",(key,2,"en",en,es))
        db.commit();db.close()
        batch=side/"batch"
        status=batch/"worker.status"
        originals=[(root/"data"/name,(root/"data"/name).read_bytes()) for name in ("script.src","TEXT.DAT")]
        lines.append(("Hehe... How are you?♪ Open the front door.♪",
                      "Je, je... ¿Cómo estás? Abre la puerta principal."))
        lines.extend([("Eh...?",""),("Ah! How are you?♪ No! Open the front door.",
                    "Ah! ¿Cómo estás? No! Abre la puerta principal."),
                    (b"The train \x81\x01 and the bus are here.","El tren y el autobús están aquí.")])
        if args.models is not None:
            lines.append(("Thank you for your help.",None))
            lines.append(("Hehe... The train is here.♪ Please bring the blue bag.♪",None))
            lines.append((b"The red train \x81\x01 and the blue bus are here.",None))
        child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(180)"])
        mutex="Local\\IA_SOFTPAL_GAME_"+hashlib.sha256(str(root.resolve()).lower().encode()).hexdigest()[:24]
        worker=subprocess.Popen([str(target),"--softpal-prepare-root",str(root),
            "--softpal-game-pid",str(child.pid),"--softpal-mutex",mutex,
            "--softpal-live","--diagnostic-file",str(status)])
        for original,expected in lines:
            raw=original if isinstance(original,bytes) else original.encode("cp932")
            ident=hashlib.sha256(raw).hexdigest()
            assert live_atomic(batch/"live.request.json",{"schema":"ia-softpal-live-request-v1","id":ident,"raw_b64":base64.b64encode(raw).decode()})
            deadline=time.monotonic()+60
            while time.monotonic()<deadline:
                if worker.poll() is not None:
                    raise RuntimeError(f"frozen live worker ended early: {worker.returncode} {status.read_text() if status.exists() else ''}")
                result_file=batch/"live.result.json"
                if result_file.is_file():
                    try:result=json.loads(result_file.read_text("utf8"))
                    except (OSError,ValueError):result={}
                    if result.get("id")==ident:
                        actual=result.get("text","")
                        if expected=="":
                            assert result.get("status")=="preserved" and result.get("reason")=="already-local" and actual=="", "neutral expression incorrectly counted"
                            break
                        assert result.get("status")=="translated", (result.get("status"),result.get("reason"))
                        if expected is not None:
                            assert actual==expected
                        elif isinstance(original,bytes):
                            assert re.search(r"\btren\b",actual,re.I) and re.search(r"\b(autobús|autobúses|bus|autocar)\b",actual,re.I) and re.search(r"\bazul\b",actual,re.I), "malformed separator prevented new OPUS inference"
                        elif original.startswith("Hehe..."):
                            assert re.search(r"\btren\b",actual,re.I) and re.search(r"\b(bolsa|bolso|maleta|mochila)\b",actual,re.I) and re.search(r"\bazul\b",actual,re.I), "the full multipart dialogue was not translated"
                            assert "♪" not in actual and "Hehe" not in actual
                        else:
                            assert re.search(r"\b(gracias|agradezco|agradecemos|ayuda|asistencia)\b",actual,re.I), "new dialogue failed actual OPUS inference"
                        break
                time.sleep(.1)
            else:raise RuntimeError("frozen live worker did not return a current dialogue")
            if original=="Good evening, friend.":
                # The next table entry must become ready WITHOUT drawing it.
                next_raw=b"Open the <br> front door."
                ahead_id=hashlib.sha256(next_raw).hexdigest()
                ahead=batch/LIVE_READY_NAME/(ahead_id+".json")
                deadline=time.monotonic()+15
                while time.monotonic()<deadline and not ahead.is_file():
                    if worker.poll() is not None:raise RuntimeError("worker exited before prefetch")
                    time.sleep(.05)
                assert ahead.is_file(), "verified lookahead did not publish its ready response"
                assert json.loads(ahead.read_text("utf8"))["text"]=="Abre la puerta principal."
                # On Windows, retain a read handle to the old mailbox. The
                # new immutable response must still publish without ending
                # the worker, even if ReplaceFile/MoveFileEx is denied.
                raw2=b"How are you?"
                id2=hashlib.sha256(raw2).hexdigest()
                ready2=batch/LIVE_READY_NAME/(id2+".json")
                with (batch/"live.result.json").open("rb"):
                    assert live_atomic(batch/"live.request.json",{"schema":"ia-softpal-live-request-v1","id":id2,"raw_b64":base64.b64encode(raw2).decode()})
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline and not ready2.is_file():
                        if worker.poll() is not None:raise RuntimeError("worker died while mailbox was held")
                        time.sleep(.05)
                    assert ready2.is_file(), "ready response blocked by held mailbox"
                    time.sleep(.35)
                    assert worker.poll() is None
                assert json.loads(ready2.read_text("utf8"))["text"]=="¿Cómo estás?"
                print("IA_SOFTPAL_FROZEN_LIVE_LOOKAHEAD_AND_HELD_MAILBOX")
        child.terminate()
        child.wait(timeout=10)
        assert worker.wait(timeout=20)==0
        for path,data in originals:
            assert path.read_bytes()==data, "native scenario changed"
        print("IA_SOFTPAL_FROZEN_LIVE_TWO_DIALOGUES_WITHOUT_RESTART")
        print("IA_SOFTPAL_FROZEN_LIVE_NEUTRAL_AND_MALFORMED_SEPARATOR")
        if args.models is not None:
            db=sqlite3.connect(cache/"translation-memory-v2.sqlite3")
            try:
                assert db.execute("SELECT COUNT(*) FROM translations WHERE original=?",("Thank you for your help.",)).fetchone()[0]==1
            finally:
                db.close()
            print("IA_SOFTPAL_FROZEN_LIVE_REAL_OPUS_CACHE_MISS_TRANSLATED")
    finally:
        for proc in (child,worker):
            if proc is not None and proc.poll() is None:
                proc.terminate();proc.wait(timeout=10)
        fixture.tearDown()

if __name__=="__main__":main()
