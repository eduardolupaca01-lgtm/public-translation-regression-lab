import gettext,io,struct,tempfile,unittest
from pathlib import Path
from chime_cfsi import CFSI, MO, FormatError, catalogue_candidate, report, align, encode_name, encode_count

HEADER=b"Content-Type: text/plain; charset=UTF-8\nPlural-Forms: nplurals=2; plural=(n != 1);\n"
KEY="設定".encode()
def fixture(endian="<"):
    return MO(endian,[(b"",HEADER),(b"Hello %s",b"Hello %s"),(b"one\0many",b"one\0many"),(KEY,b"Settings")],b"").rebuild()
class ProbeTests(unittest.TestCase):
    def test_valid_both_endian(self):
        for endian in ("<",">"):
            raw=fixture(endian)
            m=MO.parse(raw)
            self.assertEqual(m.endian,endian)
            changed=m.rebuild({KEY:"Configuración".encode(),b"Hello %s":b"Hola %s",b"one\0many":b"uno\0varios"})
            g=gettext.GNUTranslations(io.BytesIO(changed))
            self.assertEqual(g.gettext(KEY.decode()),"Configuración")
            self.assertEqual(g.ngettext("one","many",2),"varios")
            self.assertEqual([k for k,_ in MO.parse(changed).rows],[k for k,_ in m.rows])
    def test_guards(self):
        m=MO.parse(fixture())
        for changes in ({b"":b"bad"},{b"missing":b"bad"},{b"Hello %s":b"Hola"},{b"one\0many":b"uno"},{KEY:b"\xff"}):
            with self.assertRaises(FormatError):m.rebuild(changes)
        raw=bytearray(fixture())
        struct.pack_into("<I",raw,32,0xffffffff)
        with self.assertRaises(FormatError):MO.parse(raw)
    def test_cfsi_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"catalog.cfsi"
            b=fixture();p.write_bytes(catalogue_candidate("locale/en.mo",b))
            r=CFSI(p)
            self.assertEqual(r.read("locale/en.mo"),b)
            self.assertEqual(r.data_base%16,0)
            self.assertEqual(list(r.entries),["locale/en.mo"])
            with self.assertRaises(FormatError):r.read("locale/en.mo",1)
            with self.assertRaises(FormatError):catalogue_candidate("media/voice.bin",b)
            bad=bytearray(p.read_bytes());bad[bad.index(b"en.mo"):bad.index(b"en.mo")+5]=b"../xx"
            p.write_bytes(bad)
            with self.assertRaises(FormatError):CFSI(p)
    def test_bounded_index(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"a.cfsi"
            def build(names, locs):
                h=encode_count(1)+encode_name("locale/")+encode_count(len(names))
                for n,(o,s) in zip(names,locs):h+=encode_name(n)+struct.pack("<II",o,s)
                return h+b"\0"*(align(len(h))-len(h))+b"\0"*48
            for b in (b"\xfc", build(["a","A"],[(0,2),(1,2)]),build(["a","b"],[(0,17),(1,3)]),build(["a"],[(100,3)])):
                p.write_bytes(b)
                with self.assertRaises(FormatError):CFSI(p)
    def test_hash_slots_preserved(self):
        m=MO.parse(fixture())
        # MO hash slots contain one-based indexes, unchanged when keys are unchanged.
        m.hash_bytes=struct.pack("<5I",1,0,2,3,4)
        b=m.rebuild({KEY:b"Opciones"})
        self.assertEqual(MO.parse(b).hash_bytes,m.hash_bytes)
if __name__=="__main__":unittest.main(verbosity=2)
