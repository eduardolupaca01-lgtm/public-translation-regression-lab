"""RA12 root-first readiness, independent model batches and promotion contracts."""
import tempfile,threading,time,unittest,urllib.request
from pathlib import Path
from test_flash_ra import fixture,Neural
from test_flash_ra05 import transition_fixture,SOURCE,TARGET
from flash_ra_runtime import Session,BridgeServer,prepare,simple_batch_source,translate_batch_checked,caption_xml_entries,caption_xml_copy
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
class RA12CaptionXMLTests(unittest.TestCase):
    def test_timed_xml_original_metadata_and_live_read(self):
        raw=b'<?xml version="1.0" encoding="UTF-8"?>\r\n<data><caption><text>Open the door</text><type>caption_demo</type><startTime>0</startTime><endTime>1.2</endTime><DR>1</DR><x>45</x><y>500</y><sound>sample.wav</sound></caption><caption><text>Wait</text><type>caption_demo</type><startTime>1.2</startTime><endTime>2</endTime><DR>1</DR><x>45</x><y>500</y></caption><btn id="a" jmp="b">Next</btn></data>'
        entries=caption_xml_entries(raw)
        self.assertEqual([x[2] for x in entries],['Open the door','Wait'])
        out,n,p,outputs=caption_xml_copy(raw,entries,{'Open the door':'Abre & mira','Wait':'Espera'}.get)
        self.assertEqual((n,p),(2,0))
        self.assertEqual(out,raw.replace(b'<text>Open the door</text>',b'<text>Abre &amp; mira</text>').replace(b'<text>Wait</text>',b'<text>Espera</text>'))
        for bad in (raw.replace(b'caption_demo',b'logic'),raw.replace(b'<endTime>1.2',b'<endTime>-1'),raw.replace(b'<text>Wait</text>',b'<text><b>Wait</b></text>'),b'<!DOCTYPE data [<!ENTITY x "bad">]>'+raw.split(b'?>',1)[1]):
            self.assertEqual(caption_xml_entries(bad),[])
        self.assertEqual(caption_xml_copy(raw,entries,lambda s:None)[:3],(raw,0,2))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'main.swf').write_bytes(fixture());(root/'scene.xml').write_bytes(raw)
            s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            s.memory.put('en','Open the door','Abre la puerta');s.memory.put('en','Wait','Espera')
            server=BridgeServer(s,root,'main.swf',fixture(),'b'*64)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                prepare(s,root,'main.swf',server)
                state=s.report()['status']
                self.assertTrue(state['caption_scan_done'])
                self.assertEqual((state['caption_total'],state['caption_ready'],state['caption_pending']),(2,2,0))
                with urllib.request.urlopen(f'http://127.0.0.1:{server.server_port}/'+('b'*64)+'/game/scene.xml',timeout=5) as r:
                    localized=r.read()
                self.assertEqual(localized,raw.replace(b'Open the door',b'Abre la puerta').replace(b'>Wait<',b'>Espera<'))
                self.assertEqual((root/'scene.xml').read_bytes(),raw)
                self.assertEqual(s.status['caption_xml_replacements'],2)
                response=s.respond({'version':1,'texts':['Espera']})
                row=next(x for x in response['results'] if x['source']=='Espera')
                self.assertEqual(row['output'],'Espera');self.assertTrue(row['native_caption'])
                self.assertFalse(any('Espera'==x[1] for x in s.neural.calls))
            finally:server.shutdown();server.server_close();s.close()
if __name__=='__main__':unittest.main()
