import tempfile
import unittest
import time
from pathlib import Path

from unity_e1.preparation import BackgroundWorker, PreparationSession, TransientOpusError
from unity_e1.store import TranslationStore
from unity_e1.presentation import PreparedPresenter


class FakeOpus:
    def __init__(self): self.calls=[]
    def translate(self, language, text):
        self.calls.append((language,text))
        return text.replace("PLAY", "JUGAR").replace("OPTIONS", "OPCIONES")


def units(n):
    return [{"id":f"line-{i}","context":f"menu-{i}","language":"en","text":"PLAY" if i%2==0 else "OPTIONS","source_path":f"Localization/{i}.json","priority":1} for i in range(n)]


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"cache.sqlite3"
        self.store=TranslationStore(self.path); self.opus=FakeOpus()
    def tearDown(self):
        self.store.close(); self.tmp.cleanup()

    def test_first_48_priority_background_and_complete(self):
        session=PreparationSession(self.store,self.opus,"game",{"units":units(55)},"model-a")
        p=session.progress()
        self.assertEqual((p["initial_total"],p["total"],p["gate_active"]),(48,55,True))
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM jobs WHERE priority=0").fetchone()[0],48)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM jobs WHERE priority=2 AND runtime=0").fetchone()[0],7)
        self.assertEqual(session.drain(),55)
        p=session.progress()
        self.assertEqual((p["initial_done"],p["done"],p["pending"],p["gate_active"]),(48,55,0,False))
        self.assertTrue(self.store.is_settled("game",session.plan_id,"model-a"))
        self.assertEqual(len(self.opus.calls),55)

    def test_play_now_does_not_settle_and_work_continues(self):
        session=PreparationSession(self.store,self.opus,"game",{"units":units(5)},"model-a")
        p=session.play_now()
        self.assertFalse(p["gate_active"])
        self.assertFalse(self.store.is_settled("game",session.plan_id,"model-a"))
        session.drain()
        self.assertTrue(self.store.is_settled("game",session.plan_id,"model-a"))

    def test_timeout_does_not_settle(self):
        times=[100.0]
        session=PreparationSession(self.store,self.opus,"game",{"units":units(3)},"model-a",clock=lambda:times[0],max_wait=25)
        times[0]=126.0
        p=session.progress()
        self.assertEqual(p["gate_reason"],"timeout")
        self.assertFalse(self.store.is_settled("game",session.plan_id,"model-a"))

    def test_reopen_recovers_completed_rows_without_duplicate_jobs(self):
        session=PreparationSession(self.store,self.opus,"game",{"units":units(5)},"model-a")
        session.process_one(); session.process_one()
        plan_id=session.plan_id
        count=self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        self.store.close(); self.store=TranslationStore(self.path)
        resumed=PreparationSession(self.store,self.opus,"game",{"units":units(5)},"model-a")
        self.assertEqual(resumed.plan_id,plan_id)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0],count)
        self.assertEqual(resumed.progress()["done"],2)
        resumed.drain()
        self.assertEqual(len(self.opus.calls),5)

    def test_unseen_runtime_text_is_queued_and_replaced_without_revisiting_scene(self):
        session=PreparationSession(self.store,self.opus,"game",{"units":units(1)},"model-a")
        session.drain()
        presenter=PreparedPresenter(self.store,"game",session.plan_id,"model-a")
        prepared={"id":"line-0","context":"menu-0","language":"en","text":"PLAY"}
        self.assertEqual(presenter.present(prepared),"JUGAR")
        unseen={"id":"not-scanned","context":"scene-new","language":"en","text":"PLAY NOW"}
        before=self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        self.assertEqual(presenter.present(unseen),"PLAY NOW")
        after=self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0]
        self.assertEqual(after,before+1)
        self.assertEqual(self.store.db.execute("SELECT runtime FROM jobs WHERE source='PLAY NOW'").fetchone()[0],1)
        session.drain()
        self.assertEqual(presenter.present(unseen),"JUGAR NOW")

    def test_runtime_jobs_are_prioritized_over_background_inventory(self):
        session=PreparationSession(self.store,self.opus,"game",{"units":units(55)},"model-a")
        queued=session.enqueue_runtime_text("en","VISIBLE DIALOG")
        self.assertTrue(queued["accepted"])
        job=self.store.claim("game",session.plan_id,"model-a")
        self.assertEqual(job["source"],"VISIBLE DIALOG")
        self.assertEqual(job["runtime"],1)
        self.store.finish(job["id"],job["lease"],"DIÁLOGO VISIBLE")

    def test_runtime_enqueue_is_idempotent(self):
        session=PreparationSession(self.store,self.opus,"game",{"units":units(1)},"model-a")
        first=session.enqueue_runtime_text("en","NEW OPTION")
        second=session.enqueue_runtime_text("en","NEW OPTION")
        self.assertTrue(first["queued"])
        self.assertFalse(second["queued"])
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM jobs WHERE runtime=1").fetchone()[0],1)

    def test_background_worker_keeps_running_after_play_now(self):
        session=PreparationSession(self.store,self.opus,"game",{"units":units(8)},"model-a")
        session.play_now()
        worker=BackgroundWorker(session,idle_sleep=0.01)
        worker.start()
        deadline=time.monotonic()+3
        while time.monotonic()<deadline and session.progress()["done"]<8:
            time.sleep(0.01)
        self.assertEqual(session.progress()["done"],8)
        self.assertTrue(worker.stop())
        self.assertFalse(worker.alive)

    def test_transient_opus_error_retries_with_backoff_then_completes(self):
        class Flaky:
            def __init__(self): self.calls=0
            def translate(self,language,text):
                self.calls+=1
                if self.calls==1: raise TransientOpusError("OPUS_LOCAL_TEMPORARY_FAILURE")
                return text.replace("PLAY","JUGAR")
        flaky=Flaky()
        session=PreparationSession(self.store,flaky,"game",{"units":units(1)},"model-a")
        self.assertTrue(session.process_one())
        self.assertEqual(session.progress()["pending"],1)
        retry_after=self.store.db.execute("SELECT retry_after FROM jobs WHERE state='pending'").fetchone()[0]
        self.assertGreater(retry_after,time.time())
        self.store.db.execute("UPDATE jobs SET retry_after=0 WHERE state='pending'")
        self.assertTrue(session.process_one())
        self.assertEqual(session.progress()["done"],1)
        self.assertEqual(flaky.calls,2)

    def test_rejected_initial_job_is_terminal_but_not_ready(self):
        class Rejecting:
            def translate(self, language, text): raise RuntimeError("quality-rejected")
        session=PreparationSession(self.store,Rejecting(),"game",{"units":units(1)},"model-a")
        session.process_one()
        p=session.progress()
        self.assertEqual(p["initial_rejected"],1)
        self.assertEqual(p["initial_done"],0)
        self.assertFalse(p["gate_active"])
        self.assertTrue(self.store.is_settled("game",session.plan_id,"model-a"))

    def test_model_identity_separates_cache(self):
        a=PreparationSession(self.store,self.opus,"game",{"units":units(1)},"model-a")
        a.drain()
        b=PreparationSession(self.store,self.opus,"game",{"units":units(1)},"model-b")
        self.assertEqual(b.progress()["done"],0)


if __name__ == "__main__": unittest.main()
