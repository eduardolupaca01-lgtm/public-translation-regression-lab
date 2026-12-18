from pathlib import Path
import json,struct,sys,tempfile,threading,time,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import qlie_runtime as q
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
