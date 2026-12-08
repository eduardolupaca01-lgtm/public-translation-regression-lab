"""Verified style hints are exact, unambiguous and private to the session."""
import tempfile,time,unittest
from pathlib import Path
from test_flash_ra import Neural
from test_flash_ra05 import transition_fixture,SOURCE
from flash_ra_runtime import Session
from flash_ra_static import inventory,private_movie
class RA11Tests(unittest.TestCase):
    def test_style_metadata_exact_and_no_mixed_guess(self):
        with tempfile.TemporaryDirectory() as d:
            s=Session(Path(d),{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            try:
                raw=transition_fixture(True)
                movie,count=private_movie(raw,lambda _:None,s.register_static_styles)
                self.assertEqual(count,0)
                for source in SOURCE.values():
                    self.assertEqual(s.static_styles[source]['color'],0x1fed89)
                source=SOURCE[3];s.memory.put('en',source,'Abre la puerta')
                s.submit(source,visible=True)
                row=s.respond({'version':1,'texts':[]})['results'][0]
                self.assertEqual(row['static_style']['color'],0x1fed89)
                _,labels=inventory(raw);one=next(v for v in labels.values() if v[0]==source)
                conflict=list(one);conflict[3]=(10,b'\x00\x00\x00\xff',400)
                s.register_static_styles({0:tuple(conflict)})
                self.assertIsNone(s.static_styles[source])
                self.assertNotIn('static_style',s.respond({'version':1,'texts':[]})['results'][0])
            finally:s.close()
    def test_avm1_has_no_static_projection(self):
        with tempfile.TemporaryDirectory() as d:
            s=Session(Path(d),{'backend':'AVM1','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            try:
                private_movie(transition_fixture(False),lambda _:None,s.register_static_styles)
                self.assertEqual(s.static_styles,{})
            finally:s.close()
if __name__=='__main__':unittest.main()
