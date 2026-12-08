import hashlib, json, pickle, tempfile, unittest, zlib
from pathlib import Path
from prepare import archive_index,inventory,Timeline,Hit,similar,atomic,SCHEMA
from projection import load,cue_at
class Contracts(unittest.TestCase):
    def test_rpa_readonly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"archive.rpa";video=b"synthetic fixture";key=0x42424242
            header=("RPA-3.0 %016x %08x\n"%(34+len(video),key)).encode()
            self.assertEqual(len(header),34)
            p.write_bytes(header+video+zlib.compress(pickle.dumps({"gui/clip.webm":[(34^key,len(video)^key,b"")]},protocol=4)))
            before=p.read_bytes();items,issues=archive_index(p)
            self.assertFalse(issues);self.assertEqual(len(items),1)
            self.assertEqual(items[0].extract(root/"clip"),hashlib.sha256(video).hexdigest())
            self.assertEqual(p.read_bytes(),before)
    def test_deny_objects(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"archive.rpa"
            p.write_bytes(b"RPA-3.0 0000000000000022 00000000\n"+zlib.compress(pickle.dumps(eval,protocol=4)))
            with self.assertRaises(ValueError):archive_index(p)
    def test_timeline(self):
        a=Hit("Welcome home.",.97,(.2,.85,.8,.96));b=Hit("See you tomorrow.",.94,(.2,.85,.8,.96))
        t=Timeline(5);t.add(0,a);t.add(.2,a);t.add(.4,b);t.add(.6,None);t.finish(.8)
        self.assertEqual([(c["start"],c["end"]) for c in t.cues],[(0,.4),(.4,.6)])
        self.assertFalse(similar("We have 10 keys.","We have 11 keys."))
        self.assertEqual(t.uncertain,0)
        t.add(.8,Hit("maybe",.7,(.2,.85,.8,.96)));t.finish(1)
        self.assertEqual(t.uncertain,1)
    def test_projection_stale_and_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);g=root/"game";g.mkdir();side=root/"IA Traductora RenPy Video";side.mkdir()
            clip=g/"clip.webm";clip.write_bytes(b"movie")
            s=clip.stat()
            cue={"start":.5,"end":1.5,"rect":[.2,.85,.8,.98],"target":"Bienvenido a casa."}
            data={"schema":SCHEMA,"videos":{"clip.webm":{"sha256":hashlib.sha256(b"movie").hexdigest(),"container":"clip.webm","stamp":[s.st_size,s.st_mtime_ns],"duration":3,"width":1920,"height":1080,"cues":[cue]}}}
            atomic(side/"subtitles.json",data);record=load(root)["clip.webm"]
            self.assertIsNone(cue_at(record,0));self.assertEqual(cue_at(record,.7)[3],cue["target"])
            self.assertIsNone(cue_at(record,1.5));self.assertEqual(cue_at(record,.7)[3],cue["target"])
            self.assertIsNone(cue_at(record,None));clip.write_bytes(b"changed")
            self.assertEqual(load(root),{})
if __name__=="__main__":unittest.main()
