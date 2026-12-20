import collections,os,unittest,threading,socket,ssl,tempfile,time,secrets,sys
from pathlib import Path
from core import *
from profiles import *
from session import verify

class Fake:
    def info(self):return {'engine':'demo','title':'test','pc':'lab'}
    def handle(self,op,msg):return {'received':op}
    def release(self):pass
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name).resolve()
        self.folder=self.d/'slot';self.folder.mkdir()
        self.f=self.folder/'slot.json';self.f.write_bytes(b'{"step":4}')
        self.k=secrets.token_bytes(32)
        self.v=Vault(self.folder,{'profile':'demo','id':'one'},'1',self.k,lambda:None)
    def test_backup_conflict(self):
        data=self.v.export()
        self.f.write_bytes(b'{"step":7}')
        with self.assertRaises(ValueError):self.v.restore(data,lambda *_:False)
        self.assertEqual(self.f.read_bytes(),b'{"step":7}')
        old=self.v.restore(data,lambda *_:True)
        self.assertEqual(self.f.read_bytes(),b'{"step":4}')
        self.assertEqual((old/self.f.name).read_bytes(),b'{"step":7}')
    def test_reject(self):
        blob=self.v.export()
        for x in (blob[:-1],blob+b'0',b'x'):
            with self.assertRaises(ValueError):self.v.decode(x)
        self.v.identity['id']='other'
        with self.assertRaises(ValueError):self.v.decode(blob)
        for bad in ('../../bad','file.exe','CACHE','path:stream','../CURRENT'):
            with self.assertRaises(ValueError):validate_files({bad:b''},'tyrano-v4')
    def test_leveldb(self):
        self.f.unlink()
        for n,b in [('CURRENT',b'MANIFEST-000001\n'),('MANIFEST-000001',b'm'),('000023.ldb',b'a'),('LOCK',b'')]:
            (self.folder/n).write_bytes(b)
        self.v.identity={'id':'lab','port':4201,'profile':'tyrano-v4'}
        blob=self.v.export()
        (self.folder/'000023.ldb').write_bytes(b'b')
        self.v.edition='2'
        self.v.restore(blob,lambda t,a,b:a=='1' and b=='2')
        self.assertEqual((self.folder/'000023.ldb').read_bytes(),b'a')
        self.v.identity['port']=4202
        with self.assertRaises(ValueError):self.v.decode(blob)
    def test_change_during_confirmation(self):
        blob=self.v.export()
        def race(*_):
            self.f.write_bytes(b'{"step":6}')
            return True
        with self.assertRaises(ValueError):self.v.restore(blob,race)
        self.assertEqual(self.f.read_bytes(),b'{"step":6}')
    def test_links(self):
        os.link(self.f,self.d/'outside')
        with self.assertRaises(ValueError):self.v.export()
    def test_tokens(self):
        original='Welcome, {player_name}! You received %d items.'
        ok='¡Bienvenido, {player_name}! Recibiste %d objetos.'
        convert=lambda s,role='dialogue':safe_translation(original,s,role,'A','A')
        self.assertEqual(convert(ok),ok)
        for s in [ok.replace('%d','%s'),ok.replace('{player_name}',''),ok+'\\c[9]',ok+' <b>']:
            self.assertEqual(convert(s),original)
        self.assertEqual(convert(ok,'name'),original)
        self.assertEqual(safe_translation(original,ok,'dialogue','a','b'),original)
        self.assertEqual(safe_translation('Hello Lily','Hola Lila','dialogue',1,1,['Lily']),'Hello Lily')
        for src in ['jump(scene)','../data/file','file.ext','[act]','a = 3','x.js','key_id','\\foo[6]']:
            self.assertFalse(candidate(src,'dialogue'))
    def test_detection(self):
        p=self.d/'index.html';p.write_text('<script src="phaser.js"></script>')
        (self.d/'phaser.js').write_bytes(b'/* Phaser v3.85 */')
        self.assertEqual(scan(p)[0],'JAVASCRIPT')
        (self.d/'js').mkdir();(self.d/'js/rmmz_core.js').touch()
        self.assertEqual(scan(p)[0],'RPG')
        self.assertEqual(scan(self.d/'phaser.js')[0],'SIN CONFIRMAR')
        self.assertEqual(len(ENGINES),20)
        self.assertEqual(sum(bool(x) for x in ENTRY),13)
        self.assertEqual([control_id(i) for i in range(17)],list(range(300,308))+list(range(309,318)))
        with self.assertRaises(ValueError):common_events(b'\0W')
    def test_identity(self):
        exe=self.d/ENTRY[15];home=self.d/'IA Traductora'/'TYRANO';rpg=home/'IA Traductora'/'.local'/'Rpg'
        engine=rpg/'engine';engine.mkdir(parents=True)
        hosts={};files={}
        for name in [exe.name,exe.name+'.config','Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll','WebView2-LICENSE.txt']:
            (home/name).write_bytes(b'test');hosts[name]=sha(b'test')
        for name in ('IATraductora.exe','models/opus_ja_es/model.bin','models/opus_en_es/model.bin'):
            (engine/name).parent.mkdir(exist_ok=True,parents=True);(engine/name).write_bytes(b'x');files[name]=sha(b'x')
        for name in ('index.html','tyrano-assets-v2.json'):(home/name).write_bytes(b'abc')
        exe.write_bytes(b'test')
        (home/'web-copy-v1.json').write_bytes(pack(dict(schema='ia-tyrano-desktop-v1',port=4444,
            tyrano_install_mode='private-inplace-v4',host_sha256=hosts,engine_sha256=files,
            index_sha256=sha(b'abc'),tyrano_assets_sha256=sha(b'abc'))))
        self.assertEqual(verify(exe)[0],home)
        exe.write_bytes(b'changed')
        with self.assertRaises(ValueError):verify(exe)
    def test_lan(self):
        server=Server('127.0.0.1',Fake(),lambda text:None)
        self.addCleanup(server.stop)
        qr=json.loads(server.qr)
        def connect(auth):
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname=False
            ctx.verify_mode=ssl.CERT_NONE
            with ctx.wrap_socket(socket.create_connection((qr['ip'],qr['port']),timeout=4)) as c:
                self.assertEqual(sha(c.getpeercert(binary_form=True)),qr['pin'])
                self.assertEqual(c.version(),'TLSv1.3')
                send(c,dict(auth=auth,v=1))
                token=receive(c)['token']
                send(c,{'op':'start'});self.assertEqual(receive(c)['received'],'start')
                send(c,{'op':'shell'});self.assertIn('error',receive(c))
                return token
        token=connect(qr['auth'])
        with self.assertRaises((EOFError,OSError)):connect(qr['auth'])
        self.assertEqual(connect(token),token)
        server.stop()
        with self.assertRaises(ValueError):server.access.authorize({'v':1,'auth':token})
    def test_timeout(self):
        a=Access();a.until=0
        with self.assertRaises(ValueError):a.authorize({'v':1,'auth':a.code})
if __name__=='__main__':unittest.main()
