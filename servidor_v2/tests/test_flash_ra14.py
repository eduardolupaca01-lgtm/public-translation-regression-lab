"""RA14 exact geometry, forward timeline priority and independent live results."""
import tempfile,threading,time,unittest
from pathlib import Path
from test_flash_ra import Neural
from test_flash_ra05 import transition_fixture,SOURCE
from flash_ra_static import inventory,NativeLabel
from flash_ra_runtime import Session

class RA14Tests(unittest.TestCase):
    def test_collision_resolves_only_exact_symbol_geometry(self):
        _,labels=inventory(transition_fixture(True))
        info=next(v for v in labels.values() if v[0]==SOURCE[3])
        one=list(info);one[0]='Open the door'
        two=list(info);two[0]='Open the\ndoor';two[2]=(0,5000,0,1600)
        with tempfile.TemporaryDirectory() as d:
            s=Session(Path(d),{'backend':'AVM2','original_sha256':'a'*64},lambda _:Neural(),lambda *a:None)
            try:
                s.register_static_styles({1:NativeLabel(tuple(one),'Open thedoor'),2:NativeLabel(tuple(two),'Open thedoor')})
                s.memory.put('en',one[0],'Abre la puerta');s.memory.put('en',two[0],'Abre la\npuerta')
                b=one[2];w=b[1]-b[0];h=b[3]-b[2]
                reqs=[{'text':'Open thedoor','w':w,'h':h},{'text':'Open thedoor','w':5000,'h':1600},{'text':'Open thedoor','w':3333,'h':777}]
                rows=s.respond({'version':1,'static_texts':reqs})['results']
                self.assertEqual(len(rows),3)
                self.assertTrue(all(r['static_text'] for r in rows))
                self.assertEqual([(r['static_width'],r['output']) for r in rows],[(w,'Abre la puerta'),(5000,'Abre la\npuerta'),(3333,'')])
                self.assertEqual(rows[2]['static_reason'],'geometry_miss')
                self.assertEqual(s.status['static_geometry_hits'],2)
                self.assertEqual(s.visible,set())
                conflict=list(two);conflict[0]='Open thedo or'
                s.register_static_styles({3:NativeLabel(tuple(conflict),'Open thedoor')})
                row=s.respond({'version':1,'language':'en','static_texts':[reqs[1]],'after':3})['results'][0]
                self.assertEqual(row['static_reason'],'ambiguous')
            finally:s.close()
    def test_actual_timeline_prefetch_below_visible_priority(self):
        _,labels=inventory(transition_fixture(True))
        first=next(v for v in labels.values() if v[0]==SOURCE[3])
        self.assertIn(SOURCE[4],first.neighbors)
        gate=threading.Event();calls=[]
        class Model:
            def translate(self,lang,source):calls.append(source);return 'Traduccion '+source
        def factory(_):gate.wait(5);return Model()
        with tempfile.TemporaryDirectory() as d:
            s=Session(Path(d),{'backend':'AVM2','original_sha256':'a'*64},factory,lambda *a:None)
            try:
                s.register_static_styles(labels)
                s.submit('Background inventory text',urgent=True)
                s.submit(SOURCE[4],urgent=True)
                self.assertTrue(s.request_static(first.native_text,'auto'))
                self.assertEqual(s.queued[('auto',SOURCE[3])][0],0)
                self.assertEqual(s.queued[('auto',SOURCE[4])][0],1)
                self.assertTrue(s.submit('Current dialogue text',visible=True))
                self.assertEqual(s.queued[('auto','Current dialogue text')][0],0)
                gate.set();end=time.monotonic()+5
                while s.report()['status']['pending'] and time.monotonic()<end:time.sleep(.02)
                self.assertEqual(calls[:4],[SOURCE[3],'Current dialogue text',SOURCE[4],'Background inventory text'])
                self.assertEqual(s.status['scene_prefetch_admitted'],1)
                self.assertEqual(s.report()['status']['live_pending'],0)
                static=[r for r in s.deliveries if r.get('static_text')]
                self.assertEqual(len(static),1)
                self.assertEqual(static[0]['output'],'Traduccion '+SOURCE[3])
            finally:gate.set();s.close()
if __name__=='__main__':unittest.main()
