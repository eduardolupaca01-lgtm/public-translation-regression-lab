import sys,struct,tempfile,threading,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import mages_runtime as m
def make_raw(text):
    return b"\x01"+m.encode("Alex")+b"\x02"+m.encode(text)+b"\x03\xff"
def archive(raw):
    sc=b"SC3\0"+struct.pack("<II",16,20)+b"\0"*4+struct.pack("<I",20)+raw
    head=b"MPK\0"+struct.pack("<II",0x20000,1)+b"\0"*52
    entry=struct.pack("<IIQQQ",0,0,2048,len(sc),len(sc))+b"SG00_01.SCX".ljust(224,b"\0")
    return (head+entry).ljust(2048,b"\0")+sc
class Memory:
    data={}
    def __init__(self,*_):pass
    def get(self,k,*_):return self.data.get(k)
    def put(self,k,l,s,t):self.data[k]=t;return True
    def close(self):pass
class Model:
    def translate_many(self,lang,items):
        assert lang=="en" and len(items)<=6
        return ["Gracias por tu ayuda." for _ in items]
class TestMAGES(unittest.TestCase):
    def test_controls(self):
        raw=b"\x01"+m.encode("Alex")+b"\x02"+m.encode("Hello friend.")+b"\x0c\x00\xff"+m.encode("Good morning.")+b"\x03\xff"
        parts=m.plan(raw);dst=m.repack(raw,parts,{t:"Hola amigo." for _,t,_,_ in parts if t})
        self.assertTrue(m.valid(raw,dst));self.assertNotEqual(raw,dst)
        self.assertIn(b"\x0c\x00\xff",dst)
        self.assertFalse(m.valid(raw,dst.replace(m.encode("Alex"),m.encode("Other"))))
        self.assertIsNone(m.repack(raw,parts,{}))
    def test_mpk(self):
        raw=make_raw("Hello friend.")
        b=archive(raw)
        r,o,n=m.catalogue(b);self.assertEqual(n,1);self.assertEqual(o,[(0,0)]);self.assertEqual(r[(0,0)][1],raw)
        with self.assertRaises(ValueError):m.catalogue(b[:-1])
        with self.assertRaises(ValueError):m.tokens(b"\x04\x80")
    def test_glyphs(self):
        self.assertEqual(m.encode("ñ"),m.encode("n"))
        self.assertEqual(m.encode("é"),m.glyph(2857))
        self.assertIsNone(m.encode("漢"))
    def test_worker_and_cache(self):
        Memory.data.clear()
        m.selftest(Path("."),lambda _:Model(),Memory,lambda *args:None)
if __name__=="__main__":unittest.main()
