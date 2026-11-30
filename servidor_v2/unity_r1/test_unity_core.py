import tempfile, unittest, csv, threading, json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from unity_core import *

class UnityContracts(unittest.TestCase):
    def test_detection_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); head=bytearray(70); head[:2]=b'MZ'; head[60:64]=(64).to_bytes(4,'little'); head[64:]=b'PE\0\0\x64\x86'
            exe=p/'Game.exe'; exe.write_bytes(head)
            data=p/'Game_Data'; data.mkdir(); (data/'globalgamemanagers').touch()
            self.assertEqual(detect(exe)['backend'],'unknown')
            (data/'Managed').mkdir(); dll=data/'Managed/Assembly-CSharp.dll'; dll.touch()
            self.assertEqual(detect(exe)['backend'],'mono'); self.assertEqual(detect(exe)['arch'],'x64')
            (p/'steam_api64.dll').touch(); self.assertTrue(detect(exe)['steam_hint'])
            (p/'GameAssembly.dll').touch(); self.assertEqual(detect(exe)['backend'],'ambiguous')
            dll.unlink(); meta=data/'il2cpp_data/Metadata'; meta.mkdir(parents=True); (meta/'global-metadata.dat').touch()
            self.assertEqual(detect(exe)['backend'],'il2cpp'); self.assertFalse(detect(exe)['installable'])
            (data/'globalgamemanagers').unlink(); self.assertEqual(detect(exe)['backend'],'not-confirmed')
            exe.write_bytes(b'bad'); self.assertRaises(ValueError,detect,exe)
    def test_long_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'strings.csv'
            with p.open('w',newline='',encoding='utf8') as f:
                w=csv.writer(f);w.writerow(['Key','en']);w.writerows((str(i),'Line '+str(i)) for i in range(100001))
            rows=inventory_csv(d,'strings.csv'); count=0
            for last in rows: count+=1
            self.assertEqual(count,100001);self.assertEqual(last,('100000','Line 100000'))
            self.assertRaises(ValueError,safe_file,d,'../escape.csv')
    def test_csv_multiline_and_schema(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv';p.write_bytes('Key,ja\na,"日本語\n次の行"\n'.encode('utf8'))
            self.assertEqual(list(inventory_csv(d,'a.csv','ja')),[('a','日本語\n次の行')])
            p.write_text('Key,en,en\na,b,c\n');self.assertRaises(ValueError,lambda:list(inventory_csv(d,'a.csv')))
    def test_windows_crlf_and_bom_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv'
            p.write_bytes('Key,ja\r\na,"日本語\r\n次の行"\r\n'.encode('utf-8-sig'))
            self.assertEqual(list(inventory_csv(d,'a.csv','ja')),[('a','日本語\r\n次の行')])
    def test_invalid_tags_and_placeholders(self):
        for a,b in [('Open {name}','Abre {other}'),('Open <b>now</b>','Abre <b>ahora'),('Open <b><i>now</b></i>','Abre <b><i>ahora</b></i>'),('Press [J]','Pulsa [K]'),('25% damage','50% de daño')]:
            with self.subTest(a=a): self.assertFalse(acceptable(a,b))
    def test_no_write_to_original(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv'; raw=b'Key,en\r\na,Start\r\n'; p.write_bytes(raw)
            self.assertEqual(list(inventory_csv(d,'a.csv')),[('a','Start')]); self.assertEqual(p.read_bytes(),raw)
    def test_formatted_dialogue(self):
        a='<color=#f00><b>Open {player} 25%</b></color> [Enter]';b='<color=#f00><b>Abre {player} 25%</b></color> [Enter]'
        self.assertTrue(acceptable(a,b)); self.assertFalse(acceptable(a,b[:-9]));self.assertFalse(acceptable(a,b.replace('25%','20%')))
        self.assertFalse(acceptable(a,b.replace('</color>','')));self.assertFalse(acceptable(a,b.replace('<b>','<i>')))
        self.assertFalse(acceptable(a,a));self.assertFalse(acceptable(a,None))
    def test_types_and_controls(self):
        cases=[('"Start!"','"¡Comenzar!"'),('New quest: 3/3','Nueva misión: 3/3'),('Press [J]','Pulsa [J]'),('Damage %s: 12','Daño %s: 12'),('Next\nScene','Siguiente\nescena'),('Save <sprite=1>','Guardar <sprite=1>')]
        for a,b in cases:
            with self.subTest(a=a): self.assertTrue(acceptable(a,b))
        self.assertFalse(acceptable('Next\nScene','Siguiente escena'))
        self.assertFalse(acceptable('Test <custom>','Prueba <custom>'))
    def test_stale_and_destroyed(self):
        p=Presentation();t=p.observe('Start');new=p.observe('Next');self.assertIsNone(p.complete(t,'Comenzar'));self.assertEqual(p.complete(new,'Siguiente'),'Siguiente');p.destroy();self.assertIsNone(p.complete(new,'Siguiente'))
    def test_long_layout(self):
        text='Una frase mucho más extensa que el original.'
        measure=lambda t,s:(len(t)*s,s)
        a=fit(text,measure,500,30,20,10);self.assertEqual(a['text'],text);self.assertEqual(a['status'],'fit')
        a=fit(text,measure,100,30,20,10);self.assertEqual(a['text'],text);self.assertEqual(a['status'],'requires-native-reflow')
    def test_identity(self):
        a=identity('a','dialogue','en','Save','v1');self.assertEqual(a,identity('a','dialogue','en','Save','v1'));self.assertNotEqual(a,identity('b','dialogue','en','Save','v1'));self.assertNotEqual(a,identity('a','menu','en','Save','v1'))
    def test_local_worker_contract(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                if self.headers.get('X-IA-Token')!='demo' or self.path!='/translate':self.send_error(403);return
                result=json.dumps({'source':body['source'],'target':body['target'],'translated':'Siguiente escena'}).encode();self.send_response(200);self.end_headers();self.wfile.write(result)
            def log_message(self,*args):pass
        with HTTPServer(('127.0.0.1',0),Handler) as srv:
            t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
            try:self.assertEqual(translate(srv.server_port,'demo','en','Next scene'),'Siguiente escena')
            finally:srv.shutdown();t.join()

if __name__=='__main__':unittest.main()
