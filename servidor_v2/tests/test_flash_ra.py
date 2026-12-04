from __future__ import annotations
import io,json,os,struct,sys,tempfile,threading,time,unittest,urllib.request,urllib.error,zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
from flash_ra_format import swf_bytes,inspect,natural
from flash_ra_runtime import Session,Memory,BridgeServer,translate_complete,ordinary,FlashError

def fixture(as3=True):
    bits='01111'+''.join(format(x&32767,'015b') for x in (0,16000,0,12000));bits+='0'*((-len(bits))%8)
    rect=int(bits,2).to_bytes(len(bits)//8,'big')
    body=rect+struct.pack('<HH',30*256,1)+struct.pack('<H',69<<6|4)+struct.pack('<I',8 if as3 else 0)+b'\0\0'
    return b'FWS\x0b'+struct.pack('<I',8+len(body))+body
class Neural:
    def __init__(self):self.calls=[]
    def translate(self,lang,text):self.calls.append((lang,text));return {'Open the door, please.':'Abre la puerta, por favor.','Thank you very much.':'Muchas gracias.'}.get(text,'Texto de prueba traducido.')
class FlashTests(unittest.TestCase):
    def test_fws_cws_and_avm_families(self):
        b=fixture();r=inspect(b);self.assertEqual((r['backend'],r['width'],r['height']),('AVM2',800,600))
        self.assertEqual(inspect(fixture(False))['backend'],'AVM1')
        c=b'CWS'+b[3:8]+zlib.compress(b[8:]);self.assertEqual(swf_bytes(c),b)
    def test_projector_strict_footer(self):
        b=fixture();pe=bytearray(512);pe[:2]=b'MZ';struct.pack_into('<I',pe,60,128);pe[128:132]=b'PE\0\0'
        original=bytes(pe)+b+b'\x56\x34\x12\xfa'+struct.pack('<I',len(b))
        self.assertEqual(swf_bytes(original),b)
        with self.assertRaises(ValueError):swf_bytes(original[:-1])
    def test_truncated_and_oversized(self):
        b=fixture()
        for n in range(len(b)):
            with self.subTest(n=n),self.assertRaises(ValueError):inspect(b[:n])
        with self.assertRaises(ValueError):inspect(b+b'x')
        c=b'CWS'+b[3:8]+zlib.compress(b[8:])
        with self.assertRaises(ValueError):inspect(c+b'x')
        bad=b[:4]+struct.pack('<I',129*1024*1024)+b[8:]
        with self.assertRaises(ValueError):inspect(bad)
    def test_safe_candidate_language(self):
        self.assertEqual(natural('Open the door, please.'),'en');self.assertEqual(natural('こんにちは。'),'ja')
        for s in ('C:\\private\\file.swf','assets/picture.png','score_value','127 / 200'):
            self.assertIsNone(natural(s))
    def test_full_sentences_no_partial_commit(self):
        n=Neural();result=translate_complete(n,lambda *x:None,'en','Open the door, please.\nThank you very much.')
        self.assertEqual(result,'Abre la puerta, por favor.\nMuchas gracias.');self.assertEqual(len(n.calls),2)
        with self.assertRaises(FlashError):translate_complete(n,lambda *x:'reject','en','Open the door, please.')
    def test_memory_identity_and_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);m=Memory(p,'a'*64);m.put('en','Open the door, please.','Abre la puerta, por favor.');m.close()
            m=Memory(p,'a'*64);self.assertIsNotNone(m.get('en','Open the door, please.'));m.close()
            m=Memory(p,'b'*64);self.assertIsNone(m.get('en','Open the door, please.'));m.close()
    def test_runtime_real_loopback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'game.swf').write_bytes(fixture());n=Neural();s=Session(root,{'original_sha256':'a'*64},lambda _:n,lambda *x:None)
            srv=BridgeServer(s,root,'game.swf',b'FWS-test','b'*64);threading.Thread(target=srv.serve_forever,daemon=True).start()
            url=f'http://127.0.0.1:{srv.server_port}/'+('b'*64)+'/api'
            try:
                def req(texts,after=0):
                    data=json.dumps({'version':1,'texts':texts,'after':after,'language':'auto','telemetry':{'applied':1,'secret':'hidden'}}).encode()
                    return json.load(urllib.request.urlopen(urllib.request.Request(url,data=data,headers={'Content-Type':'application/json'}),timeout=2))
                req(['Open the door, please.']);response={}
                for _ in range(40):
                    response=req([])
                    if response['results']:break
                    time.sleep(.02)
                self.assertEqual(response['results'][0]['output'],'Abre la puerta, por favor.')
                self.assertNotIn('secret',s.report()['presentation']);self.assertEqual(len(n.calls),1)
                self.assertEqual(req([],response['results'][-1]['id'])['results'],[])
                req(['Open the door, please.']);self.assertEqual(len(n.calls),1)
                with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(url.replace('b'*64,'c'*64))
                with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(f'http://127.0.0.1:{srv.server_port}/'+('b'*64)+'/game/%2e%2e/secret.txt')
            finally:srv.shutdown();srv.server_close();s.close()
    def test_links_refused(self):
        if os.name=='nt':self.skipTest('Windows symlink creation requires privileges; native reparse tests are separate')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'file').write_text('secret');(root/'link').symlink_to(root/'file')
            with self.assertRaises(FlashError):ordinary(root/'link')
    def test_exclusive_new_port_does_not_steal_existing_listener(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'game.swf').write_bytes(fixture());n=Neural()
            session=Session(root,{'original_sha256':'a'*64},lambda _:n,lambda *x:None)
            old=BridgeServer(session,root,'game.swf',b'FWS','b'*64)
            fresh=None
            try:
                with self.assertRaises(OSError):
                    BridgeServer(session,root,'game.swf',b'FWS','b'*64,old.server_port)
                fresh=BridgeServer(session,root,'game.swf',b'FWS','b'*64,0)
                self.assertNotEqual(old.server_port,fresh.server_port)
                self.assertEqual(old.entry,fresh.entry)
                self.assertEqual(old.ticket,fresh.ticket)
            finally:
                if fresh:fresh.server_close()
                old.server_close();session.close()
    def test_empty_candidate_no_translation(self):
        with tempfile.TemporaryDirectory() as d:
            n=Neural();s=Session(Path(d),{'original_sha256':'a'*64},lambda _:n,lambda *x:None)
            try:s.submit('score_value',visible=True);time.sleep(.05);self.assertEqual(len(n.calls),0)
            finally:s.close()
if __name__=='__main__':unittest.main()
