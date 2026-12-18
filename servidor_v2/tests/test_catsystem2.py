import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import catsystem2_format as fmt
import catsystem2_runtime as rt

class Memory:
    def __init__(self,*a,**k):self.values={}
    def get(self,k,l,t):return self.values.get(k)
    def put(self,k,l,t,out):self.values[k]=out;return True
    def close(self):pass

def quality(lang,old,new):return None if new and new!=old else "unchanged"
class Model:
    def translate_many(self,lang,texts):return ["Gracias por tu ayuda." for _ in texts]

class CatSystem2Tests(unittest.TestCase):
    def test_live_translation_cached_and_capacity(self):
        raw=b"Thank you for your help."
        parts=rt.safe_message(raw)
        m=Memory()
        out,why=rt.live_result(raw,parts,m,lambda:Model(),quality)
        self.assertEqual((out,why),(b"Gracias por tu ayuda.",""))
        out,why=rt.live_result(raw,parts,m,lambda:self.fail("cached result called model"),quality)
        self.assertEqual((out,why),(b"Gracias por tu ayuda.",""))
        class Long:
            def translate_many(self,lang,texts):return ["Esta frase es extremadamente larga para el lugar disponible."]*len(texts)
        self.assertEqual(rt.live_result(b"Hello!",rt.safe_message(b"Hello!"),Memory(),lambda:Long(),quality),(None,"native-capacity"))

    def test_live_catalog_only_message_records(self):
        scene=rt.neutral_scene()
        class K:
            def read(self,name):return scene
        name=b"neutral.cst"
        expected=hashlib.sha256(name+b"\0"+hashlib.sha256(scene).digest()).hexdigest()
        with patch.object(rt,"catalog",return_value=({name:K()},[name],[])),patch.object(rt,"SCENE_SHA",expected):
            originals,neighbors,unsupported=rt.live_catalog(None,None)
        raw=b"\\fnThank you for your help.\\fn"
        self.assertEqual(set(originals),{fmt.digest(raw)})
        self.assertNotIn(fmt.digest(b"Guide"),originals)
        self.assertNotIn(fmt.digest(b"wait 10"),originals)
        self.assertEqual(neighbors[fmt.digest(raw)],())
        self.assertFalse(unsupported)

    def test_live_owner_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            rt.save_json(p/"owner.json",{"schema":"ia-catsystem2-live-owner-v1","pid":0})
            with self.assertRaises(ValueError):
                with rt.live_owner(p):self.fail("invalid launcher accepted")

    def test_native_roundtrip(self):
        a=fmt.Scene(rt.neutral_scene())
        m=Memory();t="Thank you for your help.";m.put(rt.key("en",t),"en",t,"Gracias por tu ayuda.")
        parts=rt.safe_message(a.lines[1][2:-1])
        out=rt.assemble_message(parts,m,quality)
        self.assertEqual(out,b"\\fnGracias por tu ayuda.\\fn")
        b=fmt.Scene(a.rebuild({1:out}))
        self.assertEqual(a.inputs,b.inputs)
        self.assertEqual(a.lines[0],b.lines[0])
        self.assertEqual(a.lines[2:],b.lines[2:])
        self.assertEqual(b.lines[1][2:-1],out)
        with self.assertRaises(ValueError):a.rebuild({2:b"Do not edit commands."})
    def test_untrusted_controls_and_partial_results(self):
        self.assertIsNone(rt.safe_message(b"Hello \\@ mystery"))
        self.assertIsNone(rt.safe_message(b"Hello $variable"))
        m=Memory();m.put(rt.key("en","Hello friend"),"en","Hello friend","Hola amigo")
        parts=rt.safe_message(b"Hello friend\\nPlease wait")
        self.assertIsNone(rt.assemble_message(parts,m,quality))
        self.assertEqual(rt.render_text("¡Sí, mañana!"),b"Si, manana!")
        self.assertIsNone(rt.render_text("Hola \\unknown"))
    def test_kif_plain_and_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"scene.int";scene=rt.neutral_scene();p.write_bytes(fmt.build_kif({b"hello.cst":scene}))
            self.assertEqual(fmt.Kif(p).read(b"hello.cst"),scene)
            damaged=bytearray(p.read_bytes());struct.pack_into("<I",damaged,72,0xffffffff);p.write_bytes(damaged)
            with self.assertRaises(ValueError):fmt.Kif(p)
    def test_encrypted_kif_index_and_payload(self):
        # Independent neutral encrypted fixture; no real-game keys.
        from cryptography.hazmat.decrepit.ciphers.algorithms import Blowfish
        from cryptography.hazmat.primitives.ciphers import Cipher,modes
        seed=1258;keyseed=8734;key=fmt.mt_first(keyseed).to_bytes(4,"little")
        def enc(data):
            n=len(data)&~7;c=Cipher(Blowfish(key),modes.ECB()).encryptor()
            return fmt.swap_words(c.update(fmt.swap_words(data[:n]))+c.finalize())+data[n:]
        index=1;name=b"hello.cst";shift=sum(fmt.mt_first(seed+index).to_bytes(4,"little"))&255
        obf=bytes(fmt.ALPHA[(51-fmt.ALPHA.index(c)-shift-j)%52] if c in fmt.ALPHA else c for j,c in enumerate(name))
        scene=rt.neutral_scene();offset=8+144
        a,b=struct.unpack("<II",enc(struct.pack("<II",offset,len(scene))))
        blob=b"KIF\0"+struct.pack("<I",2)+b"__key__.dat".ljust(64,b"\0")+struct.pack("<II",154,keyseed)+obf.ljust(64,b"\0")+struct.pack("<II",(a-index)&0xffffffff,b)+enc(scene)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"scene.int";p.write_bytes(blob)
            self.assertEqual(fmt.Kif(p,seed).read(name),scene)
            with self.assertRaises(ValueError):fmt.Kif(p)
    def test_transaction_restore_and_foreign_patch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);side=root/"worker";side.mkdir();exe=root/"neutral.exe"
            report={"applied":1,"patched_scenes":1}
            with patch.object(rt,"closed"):
                rt.publish(root,side,{b"neutral.cst":rt.neutral_scene()},report,exe)
                overlay=root/fmt.PATCH
                first=overlay.read_bytes()
                self.assertEqual(fmt.Kif(overlay).read(b"neutral.cst"),rt.neutral_scene())
                rt.restore(root,side,exe);self.assertFalse(overlay.exists())
                overlay.write_bytes(b"foreign")
                with self.assertRaises(ValueError):rt.restore(root,side,exe)
                self.assertEqual(overlay.read_bytes(),b"foreign")
                with self.assertRaises(ValueError):rt.publish(root,side,{b"neutral.cst":rt.neutral_scene()},report,exe)
                self.assertNotEqual(first,b"foreign")
    def test_prepare_pipeline_from_effective_scene(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);side=root/"worker";side.mkdir();exe=root/"neutral.exe";p=root/"source.int"
            scene=rt.neutral_scene();p.write_bytes(fmt.build_kif({b"op.cst":scene}));arc=fmt.Kif(p)
            fp=hashlib.sha256(b"op.cst\0"+hashlib.sha256(scene).digest()).hexdigest()
            with patch.object(rt,"catalog",return_value=({b"op.cst":arc},[b"op.cst"],[("source",0,"",1)])),patch.object(rt,"SCENE_SHA",fp),patch.object(rt,"closed"):
                report=rt.prepare(root,side,exe,side,lambda _:Model(),Memory,quality)
                self.assertEqual(report["applied"],1);self.assertEqual(report["dialogues"],1)
                self.assertEqual(p.read_bytes(),fmt.build_kif({b"op.cst":scene}))
                out=fmt.Scene(fmt.Kif(root/fmt.PATCH).read(b"op.cst"))
                self.assertEqual(out.lines[1],b"\x01\x20\\fnGracias por tu ayuda.\\fn\0")
    def test_pause_keeps_original_and_cache(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);side=root/"worker";side.mkdir();p=root/"scene.int"
            source=rt.neutral_scene();p.write_bytes(fmt.build_kif({b"op.cst":source}));arc=fmt.Kif(p)
            fp=hashlib.sha256(b"op.cst\0"+hashlib.sha256(source).digest()).hexdigest()
            flag=side/"pause.request";flag.write_bytes(b"IA_CATSYSTEM2_PAUSE_V1")
            with patch.object(rt,"catalog",return_value=({b"op.cst":arc},[b"op.cst"],[("source",0,"",1)])),patch.object(rt,"SCENE_SHA",fp),patch.object(rt,"closed"):
                report=rt.prepare(root,side,root/"neutral.exe",side,lambda _:self.fail("OPUS must not run after pause"),Memory,quality)
                self.assertEqual(report["state"],"paused")
                self.assertFalse(flag.exists());self.assertFalse((root/fmt.PATCH).exists())
                self.assertEqual(fmt.Kif(p).read(b"op.cst"),source)
    def test_neutral_model_selftest(self):
        rt.selftest(Path("."),lambda _:Model(),quality)

if __name__=="__main__":unittest.main()
