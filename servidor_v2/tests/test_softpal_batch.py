import base64
import hashlib
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"worker"))
from softpal_batch import run_prepare, text_candidate, progress_record, live_translate, live_atomic, LivePrefetch, live_prefetch_entries, live_ready_read, live_ready_path
from IATraductora import native_quality_reason

class Memory:
    written={}
    def __init__(self,root,namespace=None):
        assert namespace=="SoftPAL"
        self.written={}
    def get(self,key,lang,text):return self.written.get(key)
    def put(self,key,lang,text,value):self.written[key]=value
    def close(self):pass

class FakeNeural:
    def __init__(self,engine):self.engine=engine
    def translate(self,lang,text):
        return {"How are you?":"Como estas?","Open the":"Abre la",
                "door.":"puerta.","Thank you!":"Gracias!"}.get(text,text)

class SoftpalBatchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.batch=self.root/"IA Traductora"/".local"/"SoftPAL"/"batch"
        self.engine=self.batch.parent/"engine"
        self.batch.mkdir(parents=True)
        self.engine.mkdir()
        (self.root/"data").mkdir()
        self.script=b"Sv20"+bytes(60)
        self.text=b"_TEXT_LIST__"+(1).to_bytes(4,"little")+(0).to_bytes(4,"little")+b"Source\0"
        (self.root/"data"/"script.src").write_bytes(self.script)
        (self.root/"data"/"TEXT.DAT").write_bytes(self.text)
        self.entries=[b"How are you?",b"Open the <br> door.",b"\x81yName\x81z",b"Thank you!"]
        request={
            "schema":"ia-softpal-prepare-v1",
            "script_sha256":hashlib.sha256(self.script).hexdigest(),
            "text_sha256":hashlib.sha256(self.text).hexdigest(),
            "entries":[{"index":i,"raw_b64":base64.b64encode(s).decode("ascii")}
                       for i,s in enumerate(self.entries)]
        }
        (self.batch/"request.json").write_text(json.dumps(request),"utf8")
    def tearDown(self):self.temp.cleanup()

    def test_live_translation_can_expand_and_use_unicode_without_reboot(self):
        memory=Memory(self.root,namespace="SoftPAL")
        calls=[]
        def neural(lang,text):
            calls.append(text)
            return "¿Cómo estás esta mañana?"
        self.assertEqual(live_translate(b"How are you?",neural,memory,lambda *args:None),"¿Cómo estás esta mañana?")
        self.assertEqual(live_translate(b"How are you?",neural,memory,lambda *args:None),"¿Cómo estás esta mañana?")
        self.assertEqual(calls,["How are you?"])
        self.assertEqual((self.root/"data"/"TEXT.DAT").read_bytes(),self.text)
        self.assertEqual((self.root/"data"/"script.src").read_bytes(),self.script)

    def test_live_uses_all_cached_fragments_before_loading_model(self):
        memory=Memory(self.root,namespace="SoftPAL")
        for en,es in (("Open the","Abre la"),("door.","puerta.")):
            key=hashlib.sha256(("en\\0"+en).encode()).hexdigest()
            memory.put(key,"en",en,es)
        def unavailable(*args):
            self.fail("should reuse complete cached fragments")
        self.assertEqual(live_translate(b"Open the <br> door.",unavailable,memory,lambda *args:None),"Abre la puerta.")

    def test_live_dialogue_handles_long_records_and_markup(self):
        memory=Memory(self.root,namespace="SoftPAL")
        seen=[]
        def neural(lang,text):
            seen.append(text)
            return "Una traducción española, sin límite de espacio nativo."
        original=b"Please open the <br> door. "+b"This is a long sentence. "*8
        self.assertIsNotNone(live_translate(original,neural,memory,lambda *args:None))
        self.assertNotIn("<br>",seen[0])
        self.assertGreater(len(original),128)

    def test_live_ignores_incomplete_whole_dialogue_cache(self):
        memory=Memory(self.root,namespace="SoftPAL")
        original="Please open the front door. Then bring the red book to me."
        key=hashlib.sha256(("en\\0"+original).encode()).hexdigest()
        memory.put(key,"en",original,"Abre la puerta.")
        calls=[]
        def neural(lang,text):
            calls.append(text)
            return {"Please open the front door.":"Por favor, abre la puerta principal.",
                    "Then bring the red book to me.":"Luego, tráeme el libro rojo."}[text]
        self.assertEqual(live_translate(original.encode(),neural,memory,lambda *args:None),
            "Por favor, abre la puerta principal. Luego, tráeme el libro rojo.")
        self.assertEqual(len(calls),2)

    def test_live_rejects_partial_sentence_and_does_not_publish_half(self):
        memory=Memory(self.root,namespace="SoftPAL")
        original=b"Open the door. Then bring every red book to the round table."
        def neural(lang,text):
            return "Abre la puerta." if text=="Open the door." else "Libro."
        self.assertIsNone(live_translate(original,neural,memory,lambda *args:None))
        key=hashlib.sha256(("en\\0"+original.decode()).encode()).hexdigest()
        self.assertNotIn(key,memory.written)

    def test_live_note_glyph_cannot_hide_a_sentence_boundary(self):
        memory=Memory(self.root,namespace="SoftPAL")
        calls=[]
        raw="Hehe... The train is here.♪ Please bring the <br> blue bag.♪".encode("cp932")
        def neural(lang,text):
            calls.append(text)
            return {"The train is here.":"El tren está aquí.",
                    "Please bring the blue bag.":"Por favor, trae la bolsa azul."}[text]
        self.assertEqual(live_translate(raw,neural,memory,native_quality_reason),
            "Je, je... El tren está aquí. Por favor, trae la bolsa azul.")
        self.assertEqual(calls,["The train is here.","Please bring the blue bag."])

    def test_live_note_glyph_legacy_cache_revalidated(self):
        memory=Memory(self.root,namespace="SoftPAL")
        en="The red train is here.♪"
        key=hashlib.sha256(("en\\0"+en).encode()).hexdigest()
        memory.put(key,"en",en,"El tren rojo está aquí.")
        self.assertEqual(live_translate(en.encode("cp932"),
            lambda *_:self.fail("legacy cache should work"),memory,native_quality_reason),
            "El tren rojo está aquí.")

    def test_live_bounded_clause_recovery_and_reasons(self):
        memory=Memory(self.root,namespace="SoftPAL")
        raw=b"Please open the door, then bring the blue bag."
        def neural(lang,text):
            if text==raw.decode():
                raise RuntimeError("IA_QUALITY_ALL_CANDIDATES_REJECTED")
            return {"Please open the door,":"Por favor, abre la puerta,",
                    "then bring the blue bag.":"luego trae la bolsa azul."}[text]
        self.assertEqual(live_translate(raw,neural,memory,native_quality_reason),
            "Por favor, abre la puerta, luego trae la bolsa azul.")
        detail={}
        self.assertIsNone(live_translate(b"Please <unknown> open it.",neural,memory,
            native_quality_reason,detail))
        self.assertEqual(detail["reason"],"source-control")
        detail={}
        self.assertIsNone(live_translate(b"Please wait for me.",lambda *_:"Please wait for me!",
            memory,native_quality_reason,detail))
        self.assertEqual(detail["reason"],"unchanged")
        detail={}
        self.assertIsNone(live_translate(b"Please return soon.",lambda *_:"<br>Regresa pronto.",
            memory,native_quality_reason,detail))
        self.assertEqual(detail["reason"],"target-control")

    def test_live_neutral_segment_does_not_discard_the_rest(self):
        memory=Memory(self.root,namespace="SoftPAL")
        calls=[]
        def neural(lang,text):
            calls.append(text)
            return {"The train is here.":"El tren está aquí.",
                    "Please bring the blue bag.":"Por favor, trae la bolsa azul."}[text]
        self.assertEqual(live_translate(b"Ah! The train is here. No! Please bring the blue bag.",
            neural,memory,native_quality_reason),
            "Ah! El tren está aquí. No! Por favor, trae la bolsa azul.")
        self.assertEqual(calls,["The train is here.","Please bring the blue bag."])
        detail={}
        self.assertIsNone(live_translate(b"Eh...?",neural,memory,native_quality_reason,detail))
        self.assertEqual(detail["reason"],"already-local")
        self.assertEqual(len(calls),2)
        self.assertEqual(len(memory.written),3) # two changed spans and whole

    def test_live_exact_malformed_separator_not_general_control_allowlist(self):
        memory=Memory(self.root,namespace="SoftPAL")
        raw=b"The train \x81\x01 and the bus are here."
        def neural(lang,text):
            self.assertEqual(text,"The train - and the bus are here.")
            return "El tren y el autobús están aquí."
        self.assertEqual(live_translate(raw,neural,memory,native_quality_reason),
            "El tren y el autobús están aquí.")
        for unsupported in (b"Open \x01 the door.",b"Open \x81\x02 the door.",
                            b"\x81\x01Open the door.",b"Open <cmd>door."):
            detail={}
            self.assertIsNone(live_translate(unsupported,lambda *_:self.fail("unsafe source sent to model"),
                memory,native_quality_reason,detail))
            self.assertIn(detail["reason"],("source-decode","source-control"))

    def test_live_stutter_echo_is_retried_as_complete_word(self):
        memory=Memory(self.root,namespace="SoftPAL")
        calls=[]
        def neural(lang,text):
            calls.append(text)
            if text=="W-Wait!":
                return "W-Wait !"
            return "Espera!" if text=="Wait!" else "El autobús está aquí."
        self.assertEqual(live_translate(b"W-Wait! The bus is here.",neural,memory,native_quality_reason),
            "E-Espera! El autobús está aquí.")
        self.assertEqual(calls,["W-Wait!","Wait!","The bus is here."])

    def test_live_context_retry_requires_each_clause_and_never_caches_partial(self):
        raw=b"The train is here. Please bring the blue bag."
        for target,expected in (
            ("El tren está aquí. Por favor, trae la bolsa azul.","El tren está aquí. Por favor, trae la bolsa azul."),
            ("El tren está aquí.",None)):
            memory=Memory(self.root,namespace="SoftPAL")
            def neural(lang,text):
                return target if text==raw.decode() else text+" "
            detail={}
            self.assertEqual(live_translate(raw,neural,memory,native_quality_reason,detail),expected)
            key=hashlib.sha256(("en\\0"+raw.decode()).encode()).hexdigest()
            self.assertEqual(key in memory.written,expected is not None)
            if expected is None:
                self.assertEqual(detail["reason"],"segment-unchanged")

    def test_live_transient_result_sharing_violation_retries_same_payload(self):
        item={"schema":"ia-softpal-live-result-v1","id":"a"*64,"status":"translated","text":"Hola.","reason":""}
        path=self.batch/"live.result.json"
        delays=[]
        with patch("softpal_batch.atomic_json",side_effect=[PermissionError("sharing"),PermissionError("sharing"),None]) as write:
            self.assertTrue(live_atomic(path,item,delays.append))
            self.assertEqual(write.call_count,3)
            self.assertTrue(all(call.args==(path,item) for call in write.call_args_list))
        self.assertEqual(delays,[.015,.035])
        with patch("softpal_batch.atomic_json",side_effect=PermissionError("sharing")):
            self.assertFalse(live_atomic(path,item,lambda _:None))

    def test_live_prefetch_priority_bounded_and_verified(self):
        entries=live_prefetch_entries(self.root,self.batch)
        self.assertEqual(entries,self.entries)
        scheduler=LivePrefetch(entries)
        scheduler.observe(hashlib.sha256(entries[0]).hexdigest())
        self.assertEqual(scheduler.next()[1],entries[1])
        scheduler.observe(hashlib.sha256(entries[2]).hexdigest())
        self.assertEqual(scheduler.next()[1],entries[3])
        self.assertIsNone(scheduler.next())
        (self.root/"data"/"TEXT.DAT").write_bytes(b"changed")
        self.assertEqual(live_prefetch_entries(self.root,self.batch),[])

    def test_live_ready_accepts_only_exact_success_and_preserved(self):
        folder=self.batch/"live-ready-v3"
        folder.mkdir()
        ident="a"*64
        path=live_ready_path(folder,ident)
        payload={"schema":"ia-softpal-live-result-v1","id":ident,"status":"translated","text":"Hola.","reason":""}
        self.assertTrue(live_atomic(path,payload))
        self.assertEqual(live_ready_read(folder,ident),payload)
        payload["status"]="unchanged"
        self.assertTrue(live_atomic(path,payload))
        self.assertIsNone(live_ready_read(folder,ident))
        with self.assertRaises(ValueError):
            live_ready_path(folder,"../external")

    def test_live_elongated_neutral_vocalization_does_not_drop_clause(self):
        memory=Memory(self.root,namespace="SoftPAL")
        raw=b"Ugh... Nooo! The bus is here."
        def neural(lang,text):
            self.assertEqual(text,"The bus is here.")
            return "El autobús está aquí."
        self.assertEqual(live_translate(raw,neural,memory,native_quality_reason),
            "Uf... Nooo! El autobús está aquí.")

    def test_preparation_atomic_and_does_not_modify_source(self):
        original=(self.root/"data"/"TEXT.DAT").read_bytes()
        num=run_prepare(self.root,self.engine,FakeNeural,Memory,lambda *args:None)
        self.assertEqual(num,3)
        result=json.loads((self.batch/"results.json").read_text("utf8"))
        self.assertEqual(result["schema"],"ia-softpal-results-v1")
        self.assertEqual([x["index"] for x in result["translations"]],[0,1,3])
        self.assertEqual(result["translations"][1]["translated"],"Abre la <br> puerta.")
        self.assertEqual(original,(self.root/"data"/"TEXT.DAT").read_bytes())
        progress=json.loads((self.batch/"progress.json").read_text("utf8"))
        self.assertEqual(progress["scanned"],4)

    def test_rejects_changed_source_before_loading_neural(self):
        (self.root/"data"/"TEXT.DAT").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError,"IA_SOFTPAL_ARCHIVO_CAMBIADO"):
            run_prepare(self.root,self.engine,FakeNeural,Memory,lambda *args:None)
        self.assertFalse((self.batch/"results.json").exists())

    def test_closed_session_distinguishes_pending_from_skipped(self):
        record=progress_record(947,8093,573,"session-ended")
        self.assertEqual(record["scanned"],947)
        self.assertEqual(record["translated"],573)
        self.assertEqual(record["skipped"],374)
        self.assertEqual(record["pending"],7146)
        self.assertEqual(sum(record[key] for key in ("translated","skipped","pending")),8093)

    def test_skips_speaker_controls_and_oversize(self):
        self.assertIsNone(text_candidate(b"\x81yName\x81z"))
        self.assertIsNone(text_candidate(b"X"*130))

    def test_bounded_primer_only_learns_cache_before_game(self):
        self.entries=[b"How are you?"]*90
        req=json.loads((self.batch/"request.json").read_text())
        req["entries"]=[{"index":i,"raw_b64":base64.b64encode(raw).decode()} for i,raw in enumerate(self.entries)]
        (self.batch/"request.json").write_text(json.dumps(req))
        backup=self.batch.parent/"backup"
        backup.mkdir()
        (backup/"script.src.original").write_bytes(self.script)
        (backup/"TEXT.DAT.original").write_bytes(self.text)
        (self.root/".ia-softpal-install-v1").write_text(json.dumps({"schema":"ia-softpal-install-v1","state":"ready"}))
        self.assertEqual(run_prepare(self.root,self.engine,FakeNeural,Memory,lambda *args:None,prime=True),64)
        progress=json.loads((self.batch/"progress.json").read_text())
        self.assertEqual(progress["phase"],"primed")
        self.assertEqual(progress["scanned"],64)
        self.assertEqual(progress["pending"],26)
        self.assertEqual((self.root/"data"/"TEXT.DAT").read_bytes(),self.text)
        self.assertFalse((self.batch/"results.json").exists())
        self.assertFalse((self.batch/"worker.pid").exists())

if __name__=="__main__":unittest.main()
