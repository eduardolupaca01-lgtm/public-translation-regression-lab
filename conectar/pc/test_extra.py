import unittest,io,tempfile
from pathlib import Path
from profiles import scan,map_events,ENGINES,ENTRY
from entries import NAMES
from core import validate_files,pack
from registered import route,storage,identity
from preview import js_fields,bakin_fields
from test_structure import u,string,command

def sample():
    from openpyxl import Workbook
    prefix=bytes(10)+b'WOLFM'+bytes(5)+u(100)+b'e'+string(b'')+u(0)+u(1)*3+bytes(12)
    event=b'o'+u(12345)+u(1)+string(b'name')+u(0)*2+u(1)+u(0)
    page=b'y'+u(0)+string(b'')+bytes(51)+u(3)
    data=prefix+event+page+command(101,b'Please open the door.')+command(102,b'Go inside',b'Stay here')+command(103,b'comment')+u(3)+bytes(3)+b'zpf'
    rows=[];map_events(data,rows)
    wb=Workbook();sheet=wb.active
    sheet.append(['Key','Dialogue']);sheet.append(['map1','The sun is shining.'])
    sheet.append(['map2','=1+1']);sheet.append(['map3','../game.x']);sheet.append(['map4','Go to {name}'])
    stream=io.BytesIO();wb.save(stream)
    rows.extend(bakin_fields(stream.getvalue(),'dialogue',2,(2,5)))
    rows.extend(js_fields(pack({'menus':{'start':'Start a new game','load':'ゲームを始めましょう。','wrong':'go(3)'},'names':{'npc':'Sam'},'onClick':'alert(0)'})))
    return rows

class Review(unittest.TestCase):
    def test_process_pcm(self):
        import struct
        from session import pcm16
        self.assertEqual(struct.unpack('<4h',pcm16(struct.pack('<4f',-1.,0.,.5,2.))),(-32767,0,16383,32767))
        with self.assertRaises(ValueError):pcm16(b'odd')
    def test_review(self):
        self.assertEqual(len(sample()),7)
        with self.assertRaises(ValueError):list(js_fields(b'{"menus":{},"menus":{}}'))
        with self.assertRaises(ValueError):list(js_fields(b'[]'))
    def test_all_routes(self):
        for i in range(17):self.assertEqual(route(Path(ENTRY[i] or NAMES[i])),i)
        for wrong in ('Setup.exe','IATraductora.exe','Foo IA.exe','Servidor.exe'):
            with self.assertRaises(ValueError):route(Path(wrong))
    def test_declared_saves(self):
        for kind,name in [('renpy-saves','1-1-LT1.save'),('rpg-mz','file1.rmmzsave'),('rpg-mv','file1.rpgsave')]:
            validate_files({name:b'x'},kind)
            for extra in ['../'+name,'script.js','user-passwords.txt','file0.dat','engine.exe']:
                with self.assertRaises(ValueError):validate_files({name:b'x',extra:b'x'},kind)
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();folder=root/'save';folder.mkdir()
            (folder/'file1.rmmzsave').write_bytes(b'f')
            self.assertEqual(storage(1,root),('rpg-mz',folder))
            (folder/'file1.rpgsave').write_bytes(b'f')
            self.assertIsNone(storage(1,root))
    def test_bakin(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();exe=root/'Title.exe';header=bytearray(100)
            header[:2]=b'MZ';header[60:64]=u(80);header[80:86]=b'PE\0\0d\x86'
            exe.write_bytes(header+b'RPG Developer Bakin')
            self.assertEqual(scan(exe)[0],'SIN CONFIRMAR')
            (root/'Data').mkdir();(root/'Data/main.rbpack').write_bytes(b'BKNPAK')
            self.assertEqual(scan(exe)[0],'RPG BAKIN')
            exe.write_bytes(header)
            self.assertEqual(scan(exe)[0],'SIN CONFIRMAR')
if __name__=='__main__':
    import os
    from preview import translate
    rows=sample();results=translate(Path(os.environ['CN_SERVER']),rows)
    assert len(results)==7
    for (k,r,s),v in zip(rows,results):print('OPUS_SAMPLE',k,r,ascii(s),ascii(v))
    assert all(results[i]!=rows[i][2] for i in [0,3,5,6])
    assert results[4]==rows[4][2]
