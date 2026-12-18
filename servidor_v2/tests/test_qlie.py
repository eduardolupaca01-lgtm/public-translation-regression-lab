from pathlib import Path
import json,struct,sys,tempfile,threading,time,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import qlie_runtime as q
from IATraductora import NeuralOPUS
def pack(entries):
    data=bytearray();index=bytearray()
    for n,b in entries:
        n=n.encode("cp932");k=len(n)+250
        enc=bytes(c^((((i+1)^k)+i+1)&255) for i,c in enumerate(n))
        index+=struct.pack("<H",len(enc))+enc+struct.pack("<QIIIII",len(data),len(b),len(b),0,0,0)
        data+=b
    start=len(data)
    return bytes(data+index+b"FilePackVer1.0\0\0"+struct.pack("<IQ",len(entries),start))
class Tests(unittest.TestCase):
    def test_catalog_and_priority(self):
        p=pack([("シナリオ\\other.s",b"Later words.\r\n\r\n"),("シナリオ\\kyo_001.s","^music,noise\n\nnone,A,「Good morning､ friend.」\n\nA second\nline here.\n".encode("cp932"))])
        n,items,order=q.catalog(p)
        self.assertEqual(n,2)
        self.assertEqual([items[k] for k in order],["Good morning, friend.","A second line here.","Later words."])
        self.assertEqual(q.rendered("¡Buenos días, señor!"),"Buenos dias, senor!")
        self.assertIsNone(q.rendered("[f,0]Hola"))
    def test_reject_bad_pack(self):
        p=pack([("シナリオ\\kyo.s",b"hello")])
        for b in (p[:-1],p[:-28]+b"FilePackVer3.0\0\0"+p[-12:],pack([("../bad.s",b"hello")])):
            with self.assertRaises(ValueError):q.filepack(b)
    def test_batch_limit_and_transient_error(self):
        # Real shared API rejects eight; a fixture with more than six items
        # must therefore split, even when the full catalogue is available.
        with self.assertRaisesRegex(ValueError,"IA_LOTE_INVALIDO"):
            NeuralOPUS.translate_many(None,"en",["Hello"]*8)
        phrases=["Neutral sentence "+str(i)+"." for i in range(15)]
        class Memory:
            data={}
            def __init__(self,*a):pass
            def get(self,k,*a):return self.data.get(k)
            def put(self,k,lang,s,t):self.data[k]=t;return True
        calls=[];factory_calls=[]
        class Model:
            def translate_many(self,lang,items):
                calls.append(len(items))
                if len(items)>6:raise ValueError("IA_LOTE_INVALIDO")
                if len(calls)==1:raise RuntimeError("IA_PROBE_TRANSIENT")
                return ["Texto traducido." for _ in items]
        def factory(engine):factory_calls.append(engine);return Model()
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);side=root/"IA Traductora"/".local"/"QLIE";ipc=side/("live-"+"b"*32);ipc.mkdir(parents=True)
            texts={q.source_key(s):s for s in phrases}
            errors=[]
            def work():
                try:q.run_catalog(root,root,side,ipc,{"pid":123},1,texts,list(texts),factory,Memory,lambda *x:None)
                except Exception as e:errors.append(e)
            with patch.object(q,"owner_alive",return_value=True):
                th=threading.Thread(target=work);th.start()
                try:
                    deadline=time.monotonic()+8
                    while time.monotonic()<deadline:
                        try:progress=q.load_json(ipc/"progress.json")
                        except (ValueError,OSError):time.sleep(.03);continue
                        if progress["state"]=="model-error":break
                        time.sleep(.03)
                    else:self.fail("No stable error diagnostic")
                    self.assertEqual(progress["reason"],"INFERENCE:IA_PROBE_TRANSIENT")
                    time.sleep(.65)
                    self.assertEqual(len(calls),1)
                    self.assertEqual(q.load_json(ipc/"progress.json")["state"],"model-error")
                    # Prioritize a new uncatalogued dialogue during backoff.
                    req="The new dialogue."
                    q.save_json(ipc/"request.json",{"schema":"ia-qlie-request-v1","id":q.source_key(req),"text":req})
                    while time.monotonic()<deadline:
                        progress=q.load_json(ipc/"progress.json")
                        if progress["ready"]==len(phrases)+1:break
                        time.sleep(.04)
                    else:self.fail("Queue did not recover")
                    self.assertEqual(progress["state"],"running")
                    self.assertEqual(progress["errors"],1)
                    self.assertEqual(progress["captured"],1)
                    self.assertEqual(len(factory_calls),1)
                    self.assertTrue(all(1<=n<=6 for n in calls))
                    self.assertTrue((ipc/("out-"+q.source_key(req)+".json")).exists())
                finally:
                    q.save_json(ipc/"stop.json",{});th.join(3)
                self.assertFalse(th.is_alive());self.assertFalse(errors)
    def test_atomic_sharing_retry(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"progress.json"
            replace=q.os.replace;calls=[]
            def busy(a,b):
                calls.append(1)
                if len(calls)<=2:raise PermissionError("simulated busy Windows file")
                return replace(a,b)
            with patch.object(q.os,"replace",side_effect=busy):
                q.save_json(p,{"ready":6})
            self.assertEqual(len(calls),3)
            self.assertEqual(q.load_json(p),{"ready":6})
    def test_async_cache_and_source_unchanged(self):
        src=pack([("シナリオ\\kyo.s",b"Hello there.\r\n\r\nGood morning.\r\n")])
        class Memory:
            def __init__(self,*a):self.table={}
            def get(self,k,lang,s):return self.table.get(k)
            def put(self,k,lang,s,t):self.table[k]=t;return True
        class Model:
            def translate_many(self,lang,items):return ["Buenos dias." for _ in items]
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);side=root/"IA Traductora"/".local"/"QLIE";ipc=side/("live-"+"a"*32);ipc.mkdir(parents=True)
            (root/"GameData").mkdir();a=root/"GameData"/"data10.pack";a.write_bytes(src)
            exe=root/"game.exe";exe.write_bytes(b"neutral executable")
            q.save_json(root/".ia-qlie-install-v1",{"schema":"ia-qlie-install-v1","profile":q.PROFILE,"game_exe":"game.exe"})
            q.save_json(ipc/"owner.json",{"schema":"ia-qlie-owner-v1","pid":123})
            errors=[]
            def work():
                try:q.run(root,root,ipc.name,lambda x:Model(),Memory,lambda *x:None)
                except Exception as e:errors.append(e)
            with patch.object(q,"EXE_SHA",q.sha(exe.read_bytes())),patch.object(q,"PACK_SHA",q.sha(src)),patch.object(q,"owner_alive",return_value=True):
                th=threading.Thread(target=work);th.start()
                try:
                    for _ in range(100):
                        if (ipc/("out-"+q.source_key("Hello there.")+".json")).exists():break
                        time.sleep(.02)
                    self.assertEqual(q.load_json(ipc/("out-"+q.source_key("Hello there.")+".json"))["text"],"Buenos dias.")
                    req="New neutral dialogue."
                    q.save_json(ipc/"request.json",{"schema":"ia-qlie-request-v1","id":q.source_key(req),"text":req})
                    for _ in range(100):
                        if (ipc/("out-"+q.source_key(req)+".json")).exists():break
                        time.sleep(.02)
                    self.assertTrue((ipc/("out-"+q.source_key(req)+".json")).exists())
                    self.assertEqual(a.read_bytes(),src)
                finally:
                    (ipc/"stop.json").write_text("{}")
                    th.join(3)
                self.assertFalse(th.is_alive());self.assertFalse(errors)
if __name__=="__main__":unittest.main()
