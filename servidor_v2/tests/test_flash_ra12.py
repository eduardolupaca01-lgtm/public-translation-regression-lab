"""RA12 root-first readiness, independent model batches and promotion contracts."""
import tempfile,threading,time,unittest
from pathlib import Path
from test_flash_ra import fixture,Neural
from test_flash_ra05 import transition_fixture,SOURCE,TARGET
from flash_ra_runtime import Session,BridgeServer,prepare,simple_batch_source,translate_batch_checked
class RA12Tests(unittest.TestCase):
    def test_root_inventory_before_load(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);raw=transition_fixture(True);(p/'main.swf').write_bytes(raw)
            gate=threading.Event()
            class Model:
                def translate(self,lang,source):
                    gate.wait(5);return TARGET[source]
            s=Session(p,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Model(),lambda *a:None)
            server=BridgeServer(s,p,'main.swf',fixture(),'b'*64)
            try:
                prepare(s,p,'main.swf',server)
                status=s.report()['status']
                self.assertTrue(status['main_static_scan_done'])
                self.assertEqual(status['main_static_total'],2)
                self.assertEqual(status['main_static_pending'],2)
                gate.set();end=time.monotonic()+5
                while s.report()['status']['main_static_pending'] and time.monotonic()<end:time.sleep(.02)
                self.assertEqual(s.report()['status']['main_static_ready'],2)
                server.movie_copy()
                self.assertEqual(s.status['main_static_at_load_ready'],2)
                self.assertEqual(s.status['main_static_at_load_pending'],0)
                self.assertEqual(s.status['static_replacements'],2)
                self.assertEqual((p/'main.swf').read_bytes(),raw)
            finally:gate.set();server.server_close();s.close()
    def test_batch_preserves_quality_and_priority(self):
        with tempfile.TemporaryDirectory() as d:
            gate=threading.Event();calls=[]
            class Model:
                def translate_many(self,lang,texts):
                    calls.append(tuple(texts));return ['Texto de prueba '+str(i) for i in range(len(texts))]
                def translate(self,lang,source):
                    calls.append((source,));return 'Mensaje visible'
            def factory(_):gate.wait(5);return Model()
            s=Session(Path(d),{'backend':'AVM2','original_sha256':'a'*64},factory,lambda *a:None)
            try:
                labels=['Open the door number '+str(i) for i in range(12)]
                for label in labels:self.assertTrue(s.submit(label,urgent=True))
                self.assertTrue(s.submit('Visible message now',visible=True))
                gate.set();end=time.monotonic()+5
                while s.report()['status']['pending'] and time.monotonic()<end:time.sleep(.02)
                self.assertEqual(calls[0],('Visible message now',))
                self.assertEqual(s.report()['status']['neural_batch_items'],12)
                self.assertEqual(s.report()['status']['neural_batch_calls'],2)
                self.assertEqual(s.report()['status']['ready'],13)
                self.assertEqual(s.memory.get('en','Visible message now'),'Mensaje visible')
                self.assertFalse(simple_batch_source('First. Second.'))
                self.assertFalse(simple_batch_source('[Open the door]'))
                self.assertEqual(translate_batch_checked(Model(),lambda l,s,o:'reject' if s==labels[1] else None,'en',labels[:2]),['Texto de prueba 0',''])
            finally:gate.set();s.close()
if __name__=='__main__':unittest.main()
