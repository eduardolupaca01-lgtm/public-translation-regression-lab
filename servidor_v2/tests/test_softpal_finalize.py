"""Regression fixtures for deferred, native SoftPAL scenario publication."""
import base64
import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
from softpal_finalize import commit, _clean_candidate

def digest(data):return hashlib.sha256(data).hexdigest()
def le(i):return struct.pack("<I",i)

def build_pac(script):
    members=[
        ("POINT.DAT",b"$POINT_LIST_****"+b"\0"*16),
        ("SCRIPT.SRC",script),
        ("TEXT.DAT",b"$TEXT_LIST__"+b"\0"*24),
    ]
    raw=bytearray(0x800+40*len(members)+4)
    raw[:4]=b"PAC "
    raw[8:12]=le(len(members))
    prev=0
    for index,(name,body) in enumerate(members):
        at=0x800+40*index
        raw[at:at+4]=le(prev)
        raw[at+4:at+4+len(name)]=name.encode()
        raw[at+36:at+40]=le(len(body))
        prev=len(raw)
        raw.extend(body)
    return bytes(raw+b"\0"*4)

class PublishTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        (self.root/"data").mkdir()
        self.batch=self.root/"IA Traductora"/".local"/"SoftPAL"/"batch"
        self.backup=self.batch.parent/"backup"
        self.batch.mkdir(parents=True)
        self.backup.mkdir()
        # Real direct-message operand shape; two independent records.
        self.raw=bytearray(b"Sv20"+bytes(8))
        self.ref_offsets=[]
        for i in (1,2):
            self.ref_offsets.append(len(self.raw)+12)
            self.raw.extend(struct.pack("<11I",0x1001f,0,0x1001f,i,
                0x1001f,0xfffffff,0x1001f,0xfffffff,0x10017,0x20002,0))
        self.original=bytes(self.raw)
        self.text=bytearray(b"_TEXT_LIST__"+le(2)+le(0)+b"source a\0"+le(1)+b"source b\0")
        self.offsets=[]
        for phrase in (b"Good evening, friend.",b"Open the <br> front door."):
            self.offsets.append(len(self.text))
            self.text.extend(le(0)+phrase+b"\0")
        self.text=bytes(self.text)
        self.patched=bytearray(self.original)
        for at,offset in zip(self.ref_offsets,self.offsets):
            struct.pack_into("<I",self.patched,at,offset)
        self.patched=bytes(self.patched)
        (self.root/"data.pac").write_bytes(build_pac(self.original))
        (self.root/"data"/"script.src").write_bytes(self.patched)
        (self.root/"data"/"TEXT.DAT").write_bytes(self.text)
        (self.backup/"script.src.original").write_bytes(self.patched)
        (self.backup/"TEXT.DAT.original").write_bytes(self.text)
        request={
            "schema":"ia-softpal-prepare-v1",
            "script_sha256":digest(self.patched),
            "text_sha256":digest(self.text),
            "entries":[
                {"index":i,"raw_b64":base64.b64encode(p).decode("ascii")}
                for i,p in enumerate((b"Good evening, friend.",b"Open the <br> front door."))
            ]}
        encoded=json.dumps(request,separators=(",",":")).encode("utf8")
        (self.batch/"request.json").write_bytes(encoded)
        self.result={
            "schema":"ia-softpal-results-v1",
            "request_sha256":digest(encoded),
            "script_sha256":digest(self.patched),
            "text_sha256":digest(self.text),
            "translated":2,"skipped":0,
            "translations":[{"index":0,"translated":"Buenas noches."},
                            {"index":1,"translated":"Abre la <br> puerta."}]}
        (self.batch/"results.json").write_text(json.dumps(self.result),"utf8")
        game=bytes(b"MZ")+bytes(510)
        (self.root/"trial.exe").write_bytes(game)
        self.receipt={
            "schema":"ia-softpal-install-v1",
            "state":"ready",
            "game_exe":"trial.exe",
            "game_sha256":digest(game),
            "original_script_sha256":digest(self.patched),
            "original_text_sha256":digest(self.text),
            "new_script_sha256":digest(self.patched),
            "new_text_sha256":digest(self.text),
            "translated":0,"skipped":2}
        (self.root/".ia-softpal-install-v1").write_text(json.dumps(self.receipt),"utf8")
    def tearDown(self):self.tmp.cleanup()
    def test_commit_updates_only_referenced_script_words(self):
        self.assertEqual(commit(self.root),2)
        final=(self.root/"data"/"script.src").read_bytes()
        text=(self.root/"data"/"TEXT.DAT").read_bytes()
        self.assertEqual(text[:len(self.text)],self.text)
        restored=bytearray(final)
        for at in self.ref_offsets:restored[at:at+4]=self.patched[at:at+4]
        self.assertEqual(bytes(restored),self.patched)
        self.assertIn(b"Buenas noches.",text)
        self.assertIn(b"Abre la <br> puerta.",text)
        receipt=json.loads((self.root/".ia-softpal-install-v1").read_text("utf8"))
        self.assertEqual(receipt["state"],"installed")
        self.assertEqual(receipt["translated"],2)
        self.assertEqual((self.backup/"TEXT.DAT.original").read_bytes(),self.text)
    def test_modified_game_rejects_stale_translations(self):
        (self.root/"data"/"TEXT.DAT").write_bytes(self.text+b"untrusted")
        with self.assertRaises(ValueError):commit(self.root)
        self.assertEqual((self.root/"data"/"script.src").read_bytes(),self.patched)
        self.assertEqual(json.loads((self.root/".ia-softpal-install-v1").read_text())["state"],"ready")
    def test_game_executable_hash_must_match(self):
        (self.root/"trial.exe").write_bytes(b"MZ"+bytes(512))
        with self.assertRaises(ValueError):commit(self.root)
        self.assertEqual((self.root/"data"/"script.src").read_bytes(),self.patched)
    def test_rejected_markup_retains_original_english_reference(self):
        self.result["translations"][1]["translated"]="Abre la puerta."
        (self.batch/"results.json").write_text(json.dumps(self.result),"utf8")
        self.assertEqual(commit(self.root),1)
        final=(self.root/"data"/"script.src").read_bytes()
        self.assertEqual(struct.unpack_from("<I",final,self.ref_offsets[1])[0],self.offsets[1])
    def test_cp932_marks(self):
        self.assertIsNone(_clean_candidate(b"Hello!", "Hola!♪"))
        self.assertIsNotNone(_clean_candidate(b"Hello!\x81\xf4","Hola!♪"))
        self.assertIsNone(_clean_candidate(b"Name\x81yAlice\x81z","Nombre Alice"))

if __name__=="__main__":unittest.main()
