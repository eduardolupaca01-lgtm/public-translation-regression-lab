import sys, unittest, tempfile, struct, os, threading, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import reallive_runtime as r
def literal_scene(data,mask):
    c=bytearray()
    for i in range(0,len(data),8):
        block=data[i:i+8];c.append((1<<len(block))-1);c.extend(block)
    c=struct.pack("<II",len(c)+8,len(data))+c
    h=bytearray(0x1d0);struct.pack_into("<II",h,0,0x1d0,10002);struct.pack_into("<III",h,0x20,len(h),len(data),len(c))
    return h+bytes(x^mask[i%256] for i,x in enumerate(c))
class Memory:
    def __init__(self,table):self.table=table
    def get(self,k,l,s):return self.table.get(k)
    def put(self,k,l,s,t):self.table[k]=t
    def close(self):pass
class TestRealLive(unittest.TestCase):
    def test_catalogue(self):
        raw=b'"Good morning, friend."';data=b'@\x01\x00'+raw+r.SUFFIX
        mask=bytes(range(256));scene=literal_scene(data,mask);archive=bytearray(80000)
        struct.pack_into("<II",archive,414*8,len(archive),len(scene));archive+=scene
        cat=r.catalogue(archive,mask)
        self.assertEqual(cat[3:5],(1,0));self.assertEqual(cat[0][r.sha(raw)],(raw,"Good morning, friend."))
        struct.pack_into("<II",archive,415*8,80000,len(scene))
        with self.assertRaises(ValueError):r.catalogue(archive,mask)
    def test_bounds_and_escapes(self):
        raw=b'"This is a rather long sentence."'
        dst=r.slot(raw,'¡Hola, "amigo"!');self.assertEqual(len(raw),len(dst));self.assertTrue(dst.endswith(b","))
        self.assertIn(b'\\"amigo\\"',dst)
        self.assertIsNone(r.slot(b'"Hi"', "Demasiado largo"))
        self.assertIsNone(r.slot(raw,"Bad\ntext"))
        self.assertEqual(r.source(b'"A \\"quote\\"."'),'A "quote".')
    def test_extended_punctuation_and_unmarked_dialogue(self):
        raw=b'"A '+bytes.fromhex("849f") + b' song '+bytes.fromhex("81f4")+b'."'
        self.assertEqual(r.source(raw),"A — song ♪.")
        self.assertEqual(r.display("Una canción ♪."),b"Una cancion "+bytes.fromhex("81f4")+b".")
        self.assertIsNone(r.display("!?"))
        mask=bytes(range(256));scene=literal_scene(raw+r.SUFFIX,mask)
        archive=bytearray(80000);struct.pack_into("<II",archive,0,len(archive),len(scene));archive+=scene
        cat=r.catalogue(archive,mask);self.assertEqual(cat[3:5],(1,0))
    def test_literal_choices_and_extra_tails(self):
        label=b'"Choose another path"';second=b'"Keep going"'
        group=b'#\x00\x02\x01\x00\x02\x00\x00{\n\x01\x00'+label+b'\n\x02\x00'+second+b'\n\x03\x00}'
        self.assertEqual([x[1] for x in r.choices_in(group)],[label,second])
        self.assertEqual(list(r.choices_in(group[:-1])),[])
        self.assertEqual(list(r.choices_in(group.replace(second,b'###PRINT(1)'))),[])
        self.assertNotEqual(r.sha(label),r.choice_key(r.literal(label)))
        data=group+b'@\x04\x00'+b'"Another sentence."'+r.TAILS[1]
        mask=bytes(range(256));scene=literal_scene(data,mask);arc=bytearray(80000)
        struct.pack_into("<II",arc,0,len(arc),len(scene));arc+=scene
        cat=r.catalogue(arc,mask)
        self.assertEqual(cat[3],3);self.assertEqual(cat[6:],(2,1))
        self.assertEqual(cat[5],{r.choice_key(r.literal(x)) for x in (label,second)})
    def test_worker_cache_and_capacity(self):
        entries=[b'"Good morning, friend."',b'"I run."',b'"Keep going"']
        records={r.sha(x):(x,r.source(x)) for x in entries[:2]};choice=r.choice_key(r.literal(entries[2]));records[choice]=(entries[2],r.source(entries[2]));ids=list(records)
        cat=(records,{414:ids},{id:[(414,i)] for i,id in enumerate(ids)},3,0,{choice},1,0)
        class Model:
            def translate_many(self,l,t):return ["Buenos dias, amigo." if "morning" in x else "Sigue adelante" if x=="Keep going" else "Yo corro muy rapido." for x in t]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);side=root/"side";ipc=side/"test"
            for p in (ipc/"requests",ipc/"results",side/"cache"):p.mkdir(parents=True)
            mem={};quality=lambda l,s,t:None
            for warm in (False,True):
                (ipc/"stop.json").unlink(missing_ok=True);[(ipc/"results"/(id+".json")).unlink(missing_ok=True) for id in ids]
                t=threading.Thread(target=r.run_catalog,args=(root,root,side,ipc,{"pid":os.getpid()},cat,lambda _: (_ for _ in ()).throw(AssertionError("warm cache must not infer")) if warm else Model(),lambda *_:Memory(mem),quality,lambda m,t:[[] for _ in t]),daemon=True);t.start()
                try:
                    end=time.monotonic()+5
                    while time.monotonic()<end:
                        try:
                            v=r.load(side/"opus.json")
                            if v["ready"]==3 and v["choice_ready"]==1 and v["expanded_ready"]==1 and v["capacity_rejected"]==0 and v["cached"]==3*int(warm):break
                        except (OSError,ValueError):pass
                        time.sleep(.02)
                    else:self.fail("runtime did not publish expected state")
                    self.assertEqual(len(bytes.fromhex(r.load(ipc/"results"/(ids[0]+".json"))["hex"])),len(entries[0]))
                    long=r.load(ipc/"results"/(ids[1]+".json"))
                    self.assertEqual(long["hex"],"")
                    self.assertEqual(bytes.fromhex(long["text_hex"]),b"Yo corro muy rapido.")
                    choice_result=r.load(ipc/"results"/(choice+".json"))
                    self.assertEqual(choice_result["hex"],"")
                    self.assertEqual(bytes.fromhex(choice_result["text_hex"]),b"Sigue adelante")
                finally:r.save(ipc/"stop.json",{});t.join(5)
                self.assertFalse(t.is_alive())
                saved=r.load(side/"cache"/"native-ready-v4.json")
                self.assertEqual(saved["revision"],r.REVISION)
                self.assertEqual(set(saved["results"]),set(ids))
    def test_large_queue_respects_actual_opus_limit(self):
        # Replicates the full v3 failure: any seven-or-eight-item call
        # triggers the same IA_LOTE_INVALIDO raised by the real NeuralOPUS.
        rows=[(b'"Example sentence '+str(i).encode()+b'."',i>=10) for i in range(16)]
        records={};ids=[];choices=set()
        for raw,is_choice in rows:
            id=r.choice_key(r.literal(raw)) if is_choice else r.sha(raw)
            records[id]=(raw,r.source(raw));ids.append(id)
            if is_choice:choices.add(id)
        cat=(records,{414:ids},{id:[(414,i)] for i,id in enumerate(ids)},16,0,choices,6,0)
        sizes=[];mem={}
        class StrictModel:
            def translate_many(self,l,t):
                sizes.append(len(t))
                if not 1<=len(t)<=6:raise ValueError("IA_LOTE_INVALIDO")
                return [x.replace("Example sentence","Frase de ejemplo") for x in t]
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp)/"side";ipc=side/"test"
            for p in (ipc/"requests",ipc/"results",side/"cache"):p.mkdir(parents=True)
            # Four actual requests plus ahead, choices, and backlog at once.
            for n,id in enumerate(ids[:4]):r.save(ipc/"requests"/(id+".json"),{"id":id,"seq":n+1})
            t=threading.Thread(target=r.run_catalog,args=(Path(tmp),Path(tmp),side,ipc,{"pid":os.getpid()},cat,lambda _:StrictModel(),lambda *_:Memory(mem),lambda *_:None,lambda m,t:[[] for _ in t]),daemon=True);t.start()
            try:
                end=time.monotonic()+6
                while time.monotonic()<end:
                    try:
                        v=r.load(side/"opus.json")
                        if v["ready"]==16:break
                    except (OSError,ValueError):pass
                    time.sleep(.02)
                else:self.fail("full queue did not translate")
                self.assertGreaterEqual(len(sizes),3)
                self.assertEqual(max(sizes),6)
                self.assertEqual(v["max_batch"],6)
                self.assertEqual(v["errors"],0)
                self.assertEqual(v["choice_ready"],6)
                self.assertEqual(v["captured_ready"],4)
                self.assertEqual(v["rejected"],0)
            finally:r.save(ipc/"stop.json",{});t.join(5)
            self.assertFalse(t.is_alive())
    def test_transient_model_failure_is_not_permanent_rejection(self):
        raw=b'"Please wait here."';id=r.sha(raw)
        cat=({id:(raw,r.source(raw))},{414:[id]},{id:[(414,0)]},1,0)
        attempts=[]
        class Flaky:
            def translate_many(self,l,t):
                attempts.append(len(t))
                if len(attempts)==1:raise RuntimeError("IA_MODEL_TEMPORARIO")
                return ["Por favor espera aqui."]
        with tempfile.TemporaryDirectory() as tmp:
            side=Path(tmp)/"side";ipc=side/"test"
            for p in (ipc/"requests",ipc/"results",side/"cache"):p.mkdir(parents=True)
            r.save(ipc/"requests"/(id+".json"),{"id":id,"seq":1})
            t=threading.Thread(target=r.run_catalog,args=(Path(tmp),Path(tmp),side,ipc,{"pid":os.getpid()},cat,lambda _:Flaky(),lambda *_:Memory({}),lambda *_:None,lambda m,t:[[] for _ in t]),daemon=True);t.start()
            try:
                end=time.monotonic()+7
                while time.monotonic()<end:
                    try:
                        v=r.load(side/"opus.json")
                        if v["ready"]==1:break
                    except (OSError,ValueError):pass
                    time.sleep(.02)
                else:self.fail("temporary error did not recover")
                self.assertEqual(len(attempts),2)
                self.assertEqual(v["rejected"],0)
                self.assertEqual(v["captured_ready"],1)
                self.assertEqual(v["last_error"],"OPUS_BATCH_IA_MODEL_TEMPORARIO")
            finally:r.save(ipc/"stop.json",{});t.join(5)
            self.assertFalse(t.is_alive())
if __name__=="__main__":unittest.main()
