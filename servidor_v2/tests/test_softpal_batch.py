import base64
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"worker"))
from softpal_batch import run_prepare, text_candidate, progress_record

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

if __name__=="__main__":unittest.main()
