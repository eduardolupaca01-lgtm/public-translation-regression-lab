import sys,struct,tempfile,threading,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"worker"))
import mages_runtime as m
def make_raw(text):
    return b"\x01"+m.encode("Alex")+b"\x02"+m.encode(text)+b"\x03\xff"
def archive(raw):
    sc=b"SC3\0"+struct.pack("<II",16,20)+b"\0"*4+struct.pack("<I",20)+raw
    head=b"MPK\0"+struct.pack("<II",0x20000,1)+b"\0"*52
    entry=struct.pack("<IIQQQ",0,0,2048,len(sc),len(sc))+b"SG00_01.SCX".ljust(224,b"\0")
    return (head+entry).ljust(2048,b"\0")+sc
class Memory:
    data={}
    def __init__(self,*_):pass
    def get(self,k,*_):return self.data.get(k)
    def put(self,k,l,s,t):self.data[k]=t;return True
    def close(self):pass
class Model:
    def translate_many(self,lang,items):
        assert lang=="en" and len(items)<=6
        return ["Gracias por tu ayuda." for _ in items]
class TestMAGES(unittest.TestCase):
    def test_controls(self):
        raw=b"\x01"+m.encode("Alex")+b"\x02"+m.encode("Hello friend.")+b"\x0c\x00\xff"+m.encode("Good morning.")+b"\x03\xff"
        parts=m.plan(raw);dst=m.repack(raw,parts,{t:"Hola amigo." for _,t,_,_ in parts if t})
        self.assertTrue(m.valid(raw,dst));self.assertNotEqual(raw,dst)
        self.assertIn(b"\x0c\x00\xff",dst)
        self.assertFalse(m.valid(raw,dst.replace(m.encode("Alex"),m.encode("Other"))))
        self.assertIsNone(m.repack(raw,parts,{}))
    def test_mpk(self):
        raw=make_raw("Hello friend.")
        b=archive(raw)
        r,o,n=m.catalogue(b);self.assertEqual(n,1);self.assertEqual(o,[(0,0)]);self.assertEqual(r[(0,0)][1],raw)
        with self.assertRaises(ValueError):m.catalogue(b[:-1])
        with self.assertRaises(ValueError):m.tokens(b"\x04\x80")
    def test_glyphs(self):
        self.assertEqual(m.encode("ñ"),m.encode("n"))
        self.assertEqual(m.encode("é"),m.glyph(2857))
        self.assertIsNone(m.encode("漢"))
    def test_worker_and_cache(self):
        Memory.data.clear()
        m.selftest(Path("."),lambda _:Model(),Memory,lambda *args:None)
    def test_story_queue_preload_flood(self):
        records={(4,i):None for i in range(1000)}
        records.update({(12,i):None for i in range(100)})
        records.update({(15,i):None for i in range(100)})
        q=m.StoryQueue(records,sorted(records,key=lambda r:(not m.is_story(r),r)))
        for i in range(1000):q.capture((4,i))
        q.capture((12,7));q.capture((12,8));q.capture((15,83))
        used=set()
        def pop(aux=False):
            r=q.pop(aux,used.__contains__);used.add(r);return r
        self.assertEqual(pop(),(15,83))
        self.assertEqual(pop(),(15,84))
        self.assertEqual(pop(True),(4,0))
        self.assertEqual(pop(),(15,85))
        while len(used)<200:
            self.assertTrue(m.is_story(pop()))
        # Once the story is exhausted, auxiliary text still progresses.
        self.assertTrue(m.is_story(pop()))
        self.assertEqual(pop(),(4,1))

    def exercise(self,phrases,model_factory,memory_factory=Memory,requests=(),until=None):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);side=root/"MAGES";ipc=side/"live"
            for sub in ("requests","results"):(ipc/sub).mkdir(parents=True)
            records={}
            for r,t in phrases:
                raw=make_raw(t);records[r]=(m.sha(raw),raw,m.plan(raw))
            order=sorted(records,key=lambda r:(not m.is_story(r),r))
            for seq,r in enumerate(requests,1):
                id=records[r][0]
                m.save(ipc/"requests"/(id+".json"),{"id":id,"file":r[0],"index":r[1],"seq":seq})
            errors=[]
            def work():
                try:m.run_catalog(root,root,side,ipc,{"pid":m.os.getpid()},records,order,2,model_factory,memory_factory,lambda *_:None)
                except Exception as exc:errors.append(exc)
            th=threading.Thread(target=work,daemon=True);th.start()
            try:
                end=time.monotonic()+15
                while time.monotonic()<end and th.is_alive() and not errors:
                    if until and until(ipc,records):break
                    time.sleep(.025)
                self.assertFalse(errors,str(errors))
                self.assertTrue(until(ipc,records),"worker did not publish expected results")
            finally:
                m.save(ipc/"stop.json",{"normal":True});th.join(10)
            self.assertFalse(th.is_alive());self.assertFalse(errors,str(errors))
            for r,(id,raw,_) in records.items():
                p=ipc/"results"/(id+".json")
                if p.exists():self.assertTrue(m.valid(raw,bytes.fromhex(m.load(p)["hex"])))
            return m.load(ipc/"progress.json")

    def test_warm_records_before_model(self):
        Memory.data.clear()
        phrases=[((12,0),"Good morning, my friend."),((12,1),"Please close the door."),((4,0),"A useful explanation.")]
        for _,t in phrases[:2]:
            Memory.data[m.sha(("mages-sc3-en-v1\0"+t).encode())]="Buenos dias, amigo."
        started=[]
        def broken_model(_):
            started.append(True);raise RuntimeError("IA_MODELO_INCOMPLETO")
        def ready(ipc,records):
            return all((ipc/"results"/(records[r][0]+".json")).exists() for r,_ in phrases[:2]) and bool(started)
        p=self.exercise(phrases,broken_model,until=ready)
        self.assertEqual(p["restored"],2);self.assertEqual(p["story_ready"],2)
        self.assertEqual(p["new"],0);self.assertGreater(p["inference_errors"],0)

    def test_story_batches_ahead_of_aux_and_later_scene(self):
        Memory.data.clear()
        phrases=[((4,i),f"Auxiliary description number {i}.") for i in range(48)]
        phrases += [((12,i),f"Story opening sentence number {i}.") for i in range(45)]
        phrases += [((15,i),f"Later scene sentence number {i}.") for i in range(40)]
        batches=[]
        class Traced(Model):
            def translate_many(self,lang,items):
                batches.append(list(items));return super().translate_many(lang,items)
        def ready(ipc,records):
            return len(list((ipc/"results").glob("*.json")))==len(records)
        p=self.exercise(phrases,lambda _:Traced(),requests=[(4,i) for i in range(48)]+[(12,0),(15,7)],until=ready)
        self.assertEqual(batches[0][0],"Later scene sentence number 7.")
        self.assertTrue(all("Auxiliary" not in t for g in batches[:5] for t in g))
        self.assertTrue(all("Auxiliary" in t for t in batches[5]))
        self.assertEqual(p["story_ready"],85);self.assertEqual(p["aux_ready"],48)
        self.assertEqual(p["story_requests"],2);self.assertEqual(p["aux_requests"],48)

    def test_batch_error_isolates_one_input(self):
        Memory.data.clear()
        phrases=[((12,i),f"Opening story sentence {i}.") for i in range(9)]
        bad=phrases[1][1]
        class Partial(Model):
            def translate_many(self,lang,items):
                if bad in items:raise RuntimeError("probe input error")
                return super().translate_many(lang,items)
        def ready(ipc,records):
            return len(list((ipc/"results").glob("*.json")))==len(records)-1 and m.load(ipc/"progress.json").get("rejected",0)==1
        p=self.exercise(phrases,lambda _:Partial(),until=ready)
        self.assertEqual(p["ready"],8);self.assertEqual(p["rejected"],1)
        self.assertGreater(p["inference_errors"],0)

if __name__=="__main__":unittest.main()
