import unittest,struct,tempfile,os
from pathlib import Path
from profiles import *
from entries import proof
from core import digest,pack,sha
def u(n):return struct.pack('<I',n)
def string(s):return u(len(s)+1)+s+b'\0'
def command(n,*fields):
    return b'\x01'+u(n)+bytes([0,len(fields)])+b''.join(string(t) for t in fields)+b'\0'
class Formats(unittest.TestCase):
    def test_map_roundtrip(self):
        prefix=bytes(10)+b'WOLFM'+bytes(5)+u(100)+b'e'+string(b'')+u(0)+u(1)*3+bytes(12)
        event=b'o'+u(12345)+u(1)+string(b'name')+u(0)*2+u(1)+u(0)
        page=b'y'+u(0)+string(b'')+bytes(51)+u(3)
        data=prefix+event+page+command(101,b'Hello there')+command(102,b'Go',b'Stay')+command(103,b'comment')+u(3)+bytes(3)+b'zpf'
        before=sha(data)
        result=map_events(data)
        self.assertEqual([result[x] for x in ('dialogue','choice','review','commands')],[1,2,3,3])
        self.assertEqual(before,sha(data))
        for invalid in [data[:-1],data+b'\0',data.replace(b'\x79',b'\x7f',1)]:
            with self.assertRaises(ValueError):map_events(invalid)
    def test_rpg_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve();exe=p/'Title.exe';exe.write_bytes(b'MZtest')
            side=p/'IA Traductora'
            files={'js/rpg_core.js','js/plugins/IATraductora.js','js/plugins.js',
                   'IA Traductora/install/receipt.json'}
            for n in ('IATraductora.exe','models/opus_en_es/model.bin','models/opus_ja_es/model.bin'):
                files.add('IA Traductora/.local/Rpg/engine/'+n)
            for n in files:
                f=p/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'test')
            (side/'install/receipt.json').write_bytes(pack(dict(schema='ia-traductora-install-v1',status='INSTALLED',after_sha256=sha(b'test'),plugin_sha256=sha(b'test'))))
            self.assertEqual(proof(1,exe)[exe],digest(exe))
            (p/'js/plugins.js').write_bytes(b'changed')
            with self.assertRaises(ValueError):proof(1,exe)
    def test_ambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            (root/'Data').mkdir();(root/'Data/BasicData.wolf').touch();(root/'Data/MapData.wolf').touch()
            exe=root/'GamePro.exe';buf=bytearray(110);buf[:2]=b'MZ';buf[60:64]=u(68);buf[68:74]=b'PE\0\0L\x01'
            exe.write_bytes(buf)
            self.assertEqual(scan(exe)[0],'SIN CONFIRMAR')
            exe.write_bytes(buf+b'WOLF RPG EDITOR')
            self.assertEqual(scan(exe)[0],'WOLF RPG')
            (root/'helper.js').write_bytes(b'')
            self.assertEqual(scan(root/'helper.js')[0],'SIN CONFIRMAR')
