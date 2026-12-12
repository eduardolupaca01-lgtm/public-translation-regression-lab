"""Mixed style/partial alias, exact glyph packet and original bytes."""
import base64,struct,tempfile,time,unittest
from pathlib import Path
from test_flash_ra06 import mixed_fixture,all_styles
from test_flash_ra03 import bitpack
from test_flash_ra import Neural
from flash_ra_static import rectangle,records,tag,inventory,decoded_labels,private_movie,mixed_glyph_movie
from flash_ra_format import decode_payload
from flash_ra_runtime import Session,BridgeServer

def live_fixture():
    raw=mixed_fixture(False);_,p=rectangle(raw,8);p+=4
    out=bytearray(raw[:p]);struct.pack_into('<H',out,p-4,25*256)
    struct.pack_into('<H',out,p-2,1)
    out.extend(tag(69,struct.pack('<I',8))+tag(9,b'\0\0\0'))
    for code,start,end,_ in records(raw,p):
        if code not in (0,1,9,26,69):out.extend(raw[start:end])
    matrix=bitpack([(0,1),(0,1),(15,5),(2000,15),(6400,15)])
    out.extend(tag(26,b'\x06'+struct.pack('<HH',1,3)+matrix)+tag(1,b'')+tag(0,b''))
    struct.pack_into('<I',out,4,len(out));return bytes(out)

TARGET={'Start':'Inicio','Open the door':'Abre la puerta'}
class RA16Tests(unittest.TestCase):
    def test_partial_copy_remains_upgradable(self):
        raw=live_fixture()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'main.swf').write_bytes(raw)
            s=Session(p,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            try:
                s.memory.put('en','Start','Inicio')
                converted,count=private_movie(raw,s.playback_lookup,s.register_static_styles,s.register_native_outputs,s.register_mixed_alias)
                self.assertEqual(count,1)
                plan=all_styles(converted);literal=plan['native_text']
                self.assertIn(literal,s.static_native_outputs)
                self.assertEqual(s.mixed_aliases[literal][2],frozenset({0}))
                self.assertEqual([g['source'] for g in plan['groups']],['Inicio','Open the door'])
                s.memory.put('en','Open the door','Abre la puerta')
                answer=s.respond({'version':1,'static_texts':[literal]})
                row=next(r for r in answer['results'] if r.get('static_movie'))
                packet=base64.b64decode(row['static_movie'])
                self.assertEqual(decoded_labels(packet),{3:'Inicio\nAbre la puerta'})
                rendered=all_styles(packet)
                self.assertEqual(rendered['native_text'],row['static_movie_text'])
                self.assertEqual([g['runs'][0]['style'][1] for g in rendered['groups']],[g['runs'][0]['style'][1] for g in plan['groups']])
                _,p0=rectangle(decode_payload(packet),8)
                self.assertTrue(all(c in (0,1,11,26,48,69,75) for c,_,_,_ in records(decode_payload(packet),p0+4)))
                self.assertEqual(s.status['mixed_groups_applied'],1)
                self.assertEqual((p/'main.swf').read_bytes(),raw)
            finally:s.close()
    def test_missing_translation_keeps_other_group(self):
        _,labels=inventory(live_fixture());info=next(v for v in labels.values() if isinstance(v,dict))
        packet,done,literal=mixed_glyph_movie(info,{'Open the door':'Abre la puerta'}.get)
        self.assertEqual(done,{1})
        self.assertEqual(decoded_labels(packet),{3:'Start\nAbre la puerta'})
        self.assertEqual(all_styles(packet)['groups'][0]['runs'],info['groups'][0]['runs'])
        self.assertEqual(mixed_glyph_movie(info,lambda _:None),(None,set(),None))
if __name__=='__main__':unittest.main()
