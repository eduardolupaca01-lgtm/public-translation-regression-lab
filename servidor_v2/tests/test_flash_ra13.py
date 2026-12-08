"""Exact native glyph aliases and static/dynamic isolation."""
import tempfile,unittest
from pathlib import Path
from test_flash_ra import Neural
from test_flash_ra05 import transition_fixture,SOURCE
from flash_ra_static import inventory,private_movie,NativeLabel
from flash_ra_runtime import Session

class RA13Tests(unittest.TestCase):
    def test_native_multiline_alias_uses_canonical_memory_and_separate_result(self):
        original=SOURCE[3]
        try:
            SOURCE[3]='Open the\ndoor'
            raw=transition_fixture(True,only=3)
        finally:SOURCE[3]=original
        _,labels=inventory(raw)
        info=next(v for v in labels.values() if v[0]=='Open the\ndoor')
        self.assertEqual(info.native_text,'Open thedoor')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'main.swf').write_bytes(raw)
            s=Session(p,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            try:
                s.register_static_styles(labels)
                s.memory.put('en','Open the\ndoor','Abre la\npuerta')
                answer=s.respond({'version':1,'texts':[],'static_texts':['Open thedoor']})
                row=next(r for r in answer['results'] if r.get('static_text'))
                self.assertEqual((row['source'],row['output']),('Open thedoor','Abre la\npuerta'))
                self.assertEqual(row['static_style']['lines'],2)
                self.assertEqual(s.status['static_alias_hits'],1)
                self.assertIsNone(s.memory.get('en','Open thedoor'))
                self.assertNotIn(('auto','Open thedoor'),s.complete)
                s.respond({'version':1,'texts':['Open thedoor']})
                self.assertIn(('auto','Open thedoor'),s.visible)
                conflicting=list(info);conflicting[0]='Open thedo or'
                s.register_static_styles({999:NativeLabel(tuple(conflicting),'Open thedoor')})
                self.assertIsNone(s.static_aliases['Open thedoor'])
                answer=s.respond({'version':1,'language':'en','static_texts':['Open thedoor']})
                row=next(r for r in answer['results'] if r.get('static_text') and r['language']=='en')
                self.assertEqual(row['output'],'')
                self.assertEqual(row['static_reason'],'ambiguous')
                self.assertEqual(s.status['static_alias_ambiguous'],1)
            finally:s.close()
    def test_rendered_alias_protects_translated_glyphs(self):
        raw=transition_fixture(True,only=3)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'main.swf').write_bytes(raw)
            s=Session(p,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            try:
                converted,count=private_movie(raw,{'Open the door':'Abre la\npuerta'}.get,s.register_static_styles,s.register_native_outputs)
                self.assertGreater(count,0)
                self.assertIn('Abre lapuerta',s.static_native_outputs)
                row=next(r for r in s.respond({'version':1,'static_texts':['Abre lapuerta']})['results'] if r.get('static_text'))
                self.assertEqual(row['static_reason'],'localized')
                self.assertEqual(row['output'],'')
                self.assertEqual((p/'main.swf').read_bytes(),raw)
            finally:s.close()
if __name__=='__main__':unittest.main()
