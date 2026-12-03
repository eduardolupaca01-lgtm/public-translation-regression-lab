import tempfile
import unittest
from pathlib import Path
from test_unity_ra04 import ra, Neural, native_quality_reason, GAME, PLAN, MODEL, unit
from unity_ra_chunks import split_plain

class Fix4Tests(unittest.TestCase):
    def test_complete_chunks_without_cutting_words(self):
        for original in ('Not really...', 'You died, but this is not the end. '*100, 'これは長い文章です。'*150):
            chunks=split_plain(original)
            self.assertEqual(''.join(chunks),original)
            self.assertTrue(all(len(c)<=360 for c in chunks))
        with self.assertRaises(ValueError):split_plain('a'*901)

    def test_plan_preload_and_reopen_without_second_inference(self):
        with tempfile.TemporaryDirectory() as td:
            u=unit('You died.','die');n=Neural({('en','You died.'):'Tú moriste.'})
            s=ra.Service(Path(td),GAME,PLAN,MODEL,[u],lambda:n,native_quality_reason)
            try:
                self.assertEqual(s.prepared_page({'cursor':0})['items'],[])
                self.assertTrue(s.process_once())
                page=s.prepared_page({'cursor':0})
                self.assertEqual(page['schema'],'unity-ra-prepared-v1')
                self.assertEqual(page['items'][0]['reply']['text'],'Tú moriste.')
                self.assertEqual(page['next'],1)
                self.assertEqual(s.prepared_page({'cursor':1})['items'],[])
                for bad in ({'cursor':True},{'cursor':-1},{'cursor':2},{'cursor':0,'text':'private'}):
                    with self.assertRaises(ValueError):s.prepared_page(bad)
            finally:s.close()
            calls=len(n.calls)
            s=ra.Service(Path(td),GAME,PLAN,MODEL,[u],lambda:n,native_quality_reason)
            try:
                s.process_once()
                self.assertEqual(s.status()['cache_hits'],1)
                self.assertEqual(s.prepared_page({'cursor':0})['items'][0]['reply']['text'],'Tú moriste.')
                self.assertEqual(len(n.calls),calls)
            finally:s.close()

    def test_long_translation_is_atomic(self):
        # A composition contract with a deliberate neural/quality double.
        # Real quality guards are covered by the unchanged worker tests.
        source='You are here. '*200;u=unit(source,'long')
        segments=ra.split_visible(u)[1]
        answers={('en',s):'Estás aquí. '*s.count('You are here.') for _,_,_,s in segments}
        structural=lambda *args:None
        result=ra.translate_batch([u],Neural(answers),structural)
        self.assertIn(0,result)
        self.assertEqual(result[0].count('Estás aquí.'),200)
        missing=dict(answers);missing.pop(next(iter(missing)))
        self.assertEqual(ra.translate_batch([u],Neural(missing),structural),{})

    def test_prepared_endpoint_auth_and_schema(self):
        import json,threading,urllib.request,urllib.error
        with tempfile.TemporaryDirectory() as td:
            s=ra.Service(Path(td),GAME,PLAN,MODEL,[],lambda:Neural({}),native_quality_reason)
            server=ra.ThreadingHTTPServer(('127.0.0.1',0),ra.handler(s))
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                url='http://127.0.0.1:'+str(server.server_port)+'/prepared'
                def call(token):
                    req=urllib.request.Request(url,data=b'{"cursor":0}',headers={'X-IA-Token':token})
                    with urllib.request.urlopen(req,timeout=3) as response:return json.load(response)
                self.assertEqual(call(s.token)['items'],[])
                with self.assertRaises(urllib.error.HTTPError) as err:call('wrong')
                self.assertEqual(err.exception.code,403)
            finally:server.shutdown();server.server_close();t.join();s.close()

if __name__=='__main__':unittest.main()
