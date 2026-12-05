import json,sys,tempfile,unittest
from pathlib import Path
from urllib.parse import unquote
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
from srpg_ra_runtime import candidates,translate_text,Memory,snapshot,Preparation,SCHEMA,CATEGORY
class Neural:
    def __init__(self):self.calls=[]
    def translate(self,lang,text):
        self.calls.append((lang,text))
        return {'Open the door':'Abre la puerta','Thank you':'Gracias','こんにちは':'Hola'}.get(text,'Texto traducido')
class SRPGTests(unittest.TestCase):
    def test_schema_and_controls(self):
        v={'players':[{'id':1,'name':'Guardian','description':'Open the door','custom':{'text':'Never translate this'},'filename':'a.png'}],'events':[{'message':'Thank you','code':'Hidden code'}],'choices':['Continue','Back']}
        self.assertEqual(list(candidates(v)),['Guardian','Open the door','Thank you','Continue','Back'])
        n=Neural();q=lambda *a:None
        self.assertEqual(translate_text(n,q,'Open the door\\v[2]\nThank you'),'Abre la puerta\\v[2]\nGracias')
        self.assertEqual(translate_text(n,q,'こんにちは'),'Hola')
        self.assertEqual(n.calls[-1][0],'ja')
        self.assertIsNone(translate_text(n,lambda *a:'reject','Open the door'))
    def test_memory_isolation_and_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);m=Memory(p,'game-a');m.put('en','Thank you','Gracias');m.close()
            m=Memory(p,'game-a');self.assertEqual(m.get('en','Thank you'),'Gracias');m.close()
            m=Memory(p,'game-b');self.assertIsNone(m.get('en','Thank you'));m.close()
            raw,n=snapshot({'Thank you':'Gracias','こんにちは':'Hola'})
            self.assertEqual(n,2);self.assertEqual(raw.splitlines()[0],b'SERVIDOR_SRPG_RA01\t2')
            self.assertEqual(unquote(raw.decode().splitlines()[2].split('\t')[0]),'こんにちは')
    def test_cold_warm_preserve_source(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d);root=game/'IA Traductora'/'SRPG';root.mkdir(parents=True)
            cache=game/CATEGORY;cache.mkdir(parents=True);(cache/'cache.txt').write_text('SERVIDOR_SRPG_RA01\t0\n')
            loc=game/'Localization'/'English';loc.mkdir(parents=True)
            original=b'[{"id":1,"description":"Open the door"},{"id":2,"message":"Thank you"}]'
            f=loc/'players.json';f.write_bytes(original)
            receipt={'original_sha256':'a'*64,'data_sha256':'b'*64,'source':'English'}
            for warm in (False,True):
                n=Neural();p=Preparation(game,root,receipt,lambda _:n,lambda *a:None);p.run()
                self.assertEqual(p.counts['published'],2)
                self.assertEqual(p.counts['memory'],2 if warm else 0)
                self.assertEqual(len(n.calls),0 if warm else 2)
                self.assertEqual(f.read_bytes(),original)
                self.assertEqual(json.loads((root/'status.json').read_text())['runtime_certified'],False)
if __name__=='__main__':unittest.main()
