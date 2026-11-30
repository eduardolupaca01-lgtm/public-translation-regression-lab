import hashlib, io, json, struct, tempfile, unittest, zipfile
from pathlib import Path
from opus_source import REQUIRED, MAGIC, extract_models, digest

def fixture(exe,wrong_hash=False,wrong_footer=False):
    payload=io.BytesIO()
    checks={}
    with zipfile.ZipFile(payload,"w") as z:
        for name in sorted(REQUIRED):
            value=("fixture:"+name).encode()
            checks[name]=hashlib.sha256(value).hexdigest()
            z.writestr(name,value)
        z.writestr("IATraductora.exe",b"not executed")
        if wrong_hash:checks[sorted(REQUIRED)[0]]="0"*64
        z.writestr("manifest.json",json.dumps({"schema":"ia-traductora-package-v1","files":checks}))
    raw=payload.getvalue()
    exe.write_bytes(b"MZ"+b"\0"*100+raw+struct.pack("<Q",len(raw))+hashlib.sha256(raw).digest()+(b"X"*16 if wrong_footer else MAGIC))
    return digest(exe)

class OpusSourceTests(unittest.TestCase):
    def test_extract_only_models(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/"Source.exe";dest=root/"engine";sha=fixture(exe)
            model=extract_models(exe,dest,sha)
            self.assertEqual(len(model),64)
            self.assertEqual({p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()},REQUIRED)
            self.assertEqual(digest(exe),sha);self.assertFalse((dest/"IATraductora.exe").exists())
    def test_wrong_source_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/"Source.exe";dest=root/"engine";fixture(exe)
            self.assertRaises(ValueError,extract_models,exe,dest,"0"*64);self.assertFalse(dest.exists())
    def test_wrong_model_hash_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/"Source.exe";dest=root/"engine";sha=fixture(exe,wrong_hash=True)
            self.assertRaises(ValueError,extract_models,exe,dest,sha);self.assertFalse(dest.exists())
    def test_wrong_footer_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/"Source.exe";dest=root/"engine";sha=fixture(exe,wrong_footer=True)
            self.assertRaises(ValueError,extract_models,exe,dest,sha);self.assertFalse(dest.exists())
if __name__=="__main__":unittest.main()
