import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import nexas_runtime as n

def entry(name,raw):
    return n.Entry(name,name.encode("cp932").ljust(64,b"\0"),raw,zlib.compress(raw))
def fixture(*strings):
    instructions=struct.pack("<I",2)+struct.pack("<IIII",7,0,29,1)
    return instructions+struct.pack("<I",len(strings))+b"".join(s+b"\0" for s in strings)+b"\0\x01\xff\x00EXTRA"

class Model:
    def translate_many(self,lang,strings):
        assert lang=="en" and len(strings)<=6
        return ["Traduccion de prueba" for s in strings]

class NeXASTests(unittest.TestCase):
    def test_huffman(self):
        for data in (b"A"*50,bytes(range(256)),b"AABBBBCC\0"*10):
            self.assertEqual(n.huff_decode(n.huff_encode(data),len(data)),data)
    def test_archive_roundtrip_and_edit(self):
        entries=[entry("act_a_op.bin",fixture(b"@vA12345678 Hello world@n Again.",b"BG001.bmp")),entry("system.bin",fixture(b"File.dat"))]
        first=n.pack_pac(entries)
        parsed=n.unpack_pac(first)
        self.assertEqual([e.raw for e in parsed],[e.raw for e in entries])
        script=n.parse_bin(parsed[0].raw)
        edit=n.build_bin(script,{0:b"@vA12345678 Hola mundo@n Otra vez."})
        second=n.unpack_pac(n.pack_pac(parsed,{"act_a_op.bin":edit}))
        self.assertEqual(second[1].stored,parsed[1].stored)
        patched=n.parse_bin(second[0].raw)
        self.assertEqual((patched.prefix,patched.suffix),(script.prefix,script.suffix))
        self.assertEqual(patched.strings[1],script.strings[1])
    def test_tags_unknown_commands_and_resources(self):
        parts=n.split_text(b"@vABC12345678 Hello world@n Test@s1234 Again")
        self.assertIsNotNone(parts)
        t={s:"Nuevo texto" for p,s in parts if not p}
        out=n.render(parts,t)
        self.assertEqual(out,b"@vABC12345678 Nuevo texto@n Nuevo texto@s1234 Nuevo texto")
        self.assertIsNone(n.split_text(b"@vABC12345678 Hello@hUNKNOWN"))
        self.assertIsNone(n.split_text(b" BG001.bmp"))
        self.assertIsNone(n.split_text(b"Name"))
        self.assertIsNone(n.render(parts,{}))
        self.assertEqual(n.display("¿Español? ¡Sí!"),"Espanol? Si!")
        self.assertIsNone(n.display("Inyectar@n"))
    def test_corruption(self):
        pac=n.pack_pac([entry("a.bin",fixture(b" Hi there"))])
        for corrupt in (pac[:10],b"GAC\0"+pac[4:],pac[:-4]+struct.pack("<I",len(pac)+1)):
            with self.assertRaises(ValueError):n.unpack_pac(corrupt)
        with self.assertRaises(ValueError):n.parse_bin(struct.pack("<I",2**30))
    def test_cache_and_safe_build(self):
        with tempfile.TemporaryDirectory() as temp:
            directory=Path(temp)
            entries=n.unpack_pac(n.pack_pac([entry("act_a_op.bin",fixture(b"@v12345678 Hello world",b" Protected asset.bmp",b"Yes",b"No",b" Hello again."))]))
            stats,catalog=n.scan(entries)
            self.assertEqual(stats["eligible_slots"],4)
            memory=n.Memory(directory/"mem.sqlite3","test-provider")
            try:
                output,report=n.translate_catalog(entries,catalog,Model(),memory,lambda *a:None)
                self.assertEqual(report["translated_slots"],4)
                repeat,r2=n.translate_catalog(entries,catalog,Model(),memory,lambda *a:None)
                self.assertEqual(r2["cache_hits"],r2["requested_segments"])
                self.assertEqual(output,repeat)
            finally:memory.close()
            out=directory/"Script.pac";n.atomic_new(out,output)
            with self.assertRaises(ValueError):n.atomic_new(out,b"overwrite")
            self.assertEqual(out.read_bytes(),output)
    def test_real_verified_roundtrip(self):
        root=os.getenv("IA_NEXAS_SAMPLE")
        if not root:self.skipTest("optional local sample; no game assets distributed")
        root=Path(root);exe=n.get_file(root/"Majikoi(2).exe");pac=n.get_file(root/"Script(4).pac");cfg=n.get_file(root/"Config(2).pac")
        hashes=tuple(n.sha(x) for x in (exe,pac,cfg))
        self.assertEqual(hashes,(n.EXE_SHA,n.SCRIPT_SHA,n.CONFIG_SHA))
        entries=n.unpack_pac(pac);conf=n.unpack_pac(cfg)
        self.assertEqual((len(entries),len(conf)),(27,19))
        stats,catalog=n.scan(entries)
        self.assertEqual(stats["string_slots"],196778)
        self.assertGreater(stats["eligible_slots"],90000)
        rebuilt=n.unpack_pac(n.pack_pac(entries))
        self.assertEqual([(e.name,n.sha(e.raw)) for e in entries],[(e.name,n.sha(e.raw)) for e in rebuilt])
        name="act_a_op.bin";script,rows=catalog[name]
        # Test a variable-length replacement in RAM only; no game text is distributed.
        k=next(i for i,ps in rows.items() if script.strings[i].startswith(b"@v") and len(ps)>1)
        replacement=n.render(rows[k],{s:"Traduccion de prueba" for prot,s in rows[k] if not prot})
        self.assertIsNotNone(replacement)
        changed=n.build_bin(script,{k:replacement})
        check=n.unpack_pac(n.pack_pac(entries,{name:changed}))
        byname={e.name:e for e in check}
        self.assertEqual(n.parse_bin(byname[name].raw).strings[k],replacement)
        self.assertEqual(n.parse_bin(byname[name].raw).prefix,script.prefix)
        self.assertEqual(n.parse_bin(byname[name].raw).suffix,script.suffix)
        for e in entries:
            if e.name!=name:self.assertEqual(byname[e.name].stored,e.stored)
        self.assertEqual(tuple(n.sha(n.get_file(root/f)) for f in ("Majikoi(2).exe","Script(4).pac","Config(2).pac")),hashes)
if __name__=="__main__":unittest.main()
