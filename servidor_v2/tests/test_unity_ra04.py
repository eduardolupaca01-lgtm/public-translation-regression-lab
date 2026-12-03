import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import unity_ra_runtime as ra
from IATraductora import native_quality_reason

GAME="a"*64
PLAN="b"*64
MODEL="c"*64
RESOURCE="d"*64

def unit(text="Start",ctx="start",locale="en",priority=10,spanish="",resource="StreamingAssets/localization/menu.csv",sha=RESOURCE):
    return ra.Unit(resource,ctx,locale,text,sha,spanish,priority)

def request(u):
    return {k:getattr(u,k) for k in ("resource","context","locale","text","resource_sha256")}

class Neural:
    def __init__(self,answers):
        self.answers=answers
        self.calls=[]
    def translate_many(self,lang,texts):
        assert 1<=len(texts)<=6
        self.calls.append((lang,list(texts)))
        return [self.answers.get((lang,t)) for t in texts]

class TestUnityRA04(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.side=Path(self.tmp.name)
        self.services=[]
    def tearDown(self):
        for s in self.services:
            s.close()
        self.tmp.cleanup()
    def service(self,units,neural,identity=MODEL,game=GAME,clock=time.monotonic):
        s=ra.Service(self.side,game,PLAN,identity,units,lambda:neural,native_quality_reason,clock=clock)
        self.services.append(s)
        return s
    def release(self,s):
        s.close();self.services.remove(s)
    def drain(self,s):
        while s.process_once():
            pass

    def test_priority_context_language_and_batch(self):
        n=Neural({("en","Start"):"Empezar",("ja","こんにちは"):"Hola",("en","Later"):"Más tarde"})
        rows=[unit("Later","late",priority=30),unit(),unit("こんにちは","welcome","ja"),unit(ctx="start-other")]
        s=self.service(rows,n)
        visible=unit("Later","late",priority=0)
        self.assertEqual(s.lookup(visible,True)["state"],"pending")
        self.drain(s)
        self.assertEqual(s.status()["prepared"],4)
        self.assertEqual(s.status()["pending"],0)
        self.assertTrue(s.status()["startup_released"])
        self.assertEqual(s.lookup(unit())["text"],"Empezar")
        self.assertEqual(s.lookup(unit(ctx="start-other"))["text"],"Empezar")
        self.assertEqual(s.lookup(unit(sha="e"*64))["state"],"not-prepared")
        self.assertEqual(s.lookup(unit(locale="ja"))["state"],"not-prepared")
        self.assertEqual(n.calls[0],("en",["Later","Start"]))
        self.assertEqual(sum(len(x) for _,x in n.calls),3)

    def test_restart_and_model_game_revision_isolation(self):
        n=Neural({("en","Start"):"Empezar"})
        s=self.service([unit()],n);self.drain(s);self.release(s)
        second=Neural({})
        s=self.service([unit()],second);self.drain(s)
        self.assertEqual(s.status()["cache_hits"],1)
        self.assertEqual(second.calls,[])
        self.release(s)
        for identity,game in [("e"*64,GAME),(MODEL,"f"*64)]:
            s=self.service([unit()],second,identity,game);self.drain(s)
            self.assertEqual(s.status()["cache_hits"],0)
            self.assertEqual(s.lookup(unit())["state"],"rejected")
            self.release(s)

    def test_marker_preservation_and_atomic_rejection(self):
        source="<color=#ff0000>Open {0}</color>\n[Press Enter]"
        n=Neural({("en","Open"):"Abrir",("en","Press Enter"):"Pulsa Intro"})
        u=unit(source);s=self.service([u],n);self.drain(s)
        self.assertEqual(s.lookup(u)["text"],"<color=#ff0000>Abrir {0}</color>\n[Pulsa Intro]")
        self.assertTrue(all("{0}" not in t and "<color" not in t for _,group in n.calls for t in group))
        self.release(s)
        missing=unit("Hello\nWorld","missing")
        ambiguous=unit("{count:plural:one|{count} many}","smart")
        number=unit("You have 12 apples.","number")
        n=Neural({("en","Hello"):"Hola",("en","You have 12 apples."):"Tienes 13 manzanas."})
        s=self.service([missing,ambiguous,number],n);self.drain(s)
        for u in (missing,ambiguous,number):
            self.assertEqual(s.lookup(u),{"state":"rejected","text":u.text})
        self.assertEqual(s.status()["prepared"],0)
        self.assertEqual(s.status()["rejected"],3)

    def test_authored_and_tampered_cache(self):
        s=self.service([unit(spanish="Empezar")],Neural({}))
        self.drain(s)
        self.assertEqual(s.lookup(unit())["origin"],"authored")
        self.assertEqual(s.status()["authored"],1)
        s.memory.db.execute("UPDATE ra_memory SET target='Start'")
        s.memory.db.commit()
        self.release(s)
        n=Neural({("en","Start"):"Comenzar"})
        s=self.service([unit()],n);self.drain(s)
        self.assertEqual(s.lookup(unit())["text"],"Comenzar")
        self.assertEqual(s.status()["cache_hits"],0)

    def test_25_second_gate_does_not_cancel_background(self):
        now=[100.0]
        s=self.service([unit()],Neural({("en","Start"):"Empezar"}),clock=lambda:now[0])
        self.assertFalse(s.status()["startup_released"])
        self.assertEqual(s.status()["startup_remaining_ms"],25000)
        now[0]+=24.0
        self.assertFalse(s.status()["startup_released"])
        now[0]+=1.0
        self.assertTrue(s.status()["startup_released"])
        self.assertEqual(s.status()["state"],"background")
        self.assertEqual(s.status()["pending"],1)
        self.drain(s)
        self.assertEqual(s.status()["state"],"idle")
        self.assertEqual(s.lookup(unit())["text"],"Empezar")

    def test_local_auth_lookup_and_visible_request(self):
        n=Neural({("en","Start"):"Empezar"})
        s=self.service([],n)
        server=ra.ThreadingHTTPServer(("127.0.0.1",0),ra.handler(s))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base="http://127.0.0.1:"+str(server.server_port)
        def call(path,body=None,auth=True):
            data=json.dumps(body).encode() if body is not None else None
            req=urllib.request.Request(base+path,data=data,headers={"X-IA-Token":s.token} if auth else {})
            with urllib.request.urlopen(req,timeout=3) as res:return json.load(res)
        try:
            with self.assertRaises(urllib.error.HTTPError) as e:
                call("/status",auth=False)
            self.assertEqual(e.exception.code,403)
            self.assertEqual(call("/lookup",request(unit()))["state"],"not-prepared")
            self.assertEqual(n.calls,[])
            self.assertEqual(call("/request",request(unit()))["state"],"pending")
            self.drain(s)
            self.assertEqual(call("/lookup",request(unit()))["text"],"Empezar")
            with self.assertRaises(urllib.error.HTTPError) as e:
                call("/request",{**request(unit()),"spanish":"injected"})
            self.assertEqual(e.exception.code,400)
            self.assertNotIn("token",call("/status"))
        finally:
            server.shutdown();server.server_close();thread.join()

    def test_concurrent_lookup_during_inference(self):
        entered,release=threading.Event(),threading.Event()
        class Slow:
            def translate_many(self,lang,texts):
                entered.set()
                if not release.wait(4):raise RuntimeError("timeout")
                return ["Empezar"]*len(texts)
        s=self.service([unit()],Slow())
        s.start()
        try:
            self.assertTrue(entered.wait(3))
            result=[]
            thread=threading.Thread(target=lambda:result.append(s.lookup(unit(),True)))
            thread.start();thread.join(.5)
            self.assertFalse(thread.is_alive(),"lookup waited for model")
            self.assertEqual(result[0]["state"],"pending")
        finally:
            release.set()
        deadline=time.monotonic()+3
        while s.status()["pending"] and time.monotonic()<deadline:time.sleep(.01)
        self.assertEqual(s.lookup(unit())["text"],"Empezar")

    def test_plan_schema_and_lock(self):
        data={"schema":ra.PLAN_SCHEMA,"game_sha256":GAME,"inventory_state":"partial",
              "startup_seconds":25,"candidates":1,"skipped":0,"limited":False,
              "units":[{**request(unit()),"spanish":"","priority":10}]}
        self.assertEqual(ra.checked_plan(data,GAME),[unit()])
        for bad in ({**data,"startup_seconds":26},{**data,"game_sha256":"e"*64},{**data,"skipped":1},
                    {**data,"units":[{**data["units"][0],"resource":"../escape"}]}):
            with self.assertRaises(ValueError):ra.checked_plan(bad,GAME)
        p=self.side/"operation.lock";p.touch()
        with ra.session_lock(self.side):
            with self.assertRaises(ValueError): 
                with ra.session_lock(self.side):pass
        with ra.session_lock(self.side):pass
        record=self.side/"status.json"
        record.write_text('{"foreign":true}')
        with self.assertRaises(ValueError):ra.write_json(record,{"schema":ra.STATUS_SCHEMA,"game_sha256":GAME},True)
        self.assertEqual(record.read_text(),'{"foreign":true}')

    @unittest.skipUnless(os.name=="nt","Windows process handle only")
    def test_windows_exact_parent(self):
        with ra.game_handle(Path(sys.executable),os.getpid()) as alive:
            self.assertTrue(alive())
        other=self.side/"Game.exe";other.write_bytes(b"not the current process")
        with self.assertRaises(ValueError):
            with ra.game_handle(other,os.getpid()):pass

if __name__=="__main__":
    unittest.main()
