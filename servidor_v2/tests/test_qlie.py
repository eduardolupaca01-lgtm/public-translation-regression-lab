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
    def test_physical_lines_and_context_burst(self):
        # The verified edition stores long dialogue as separate physical
        # lines. Their full translation must be available under each exact
        # native key, with contextual delivery for a shared suffix.
        first="A thoughtful visitor walks slowly through the sunny garden."
        second="A different visitor enters the quiet library."
        suffix="At last."
        third="The weather is very pleasant and the sky is clear."
        fourth="We can go outside."
        groups=[(first,suffix),(second,suffix),(third,fourth)]
        blob=("\r\n\r\n".join("\r\n".join(g) for g in groups)+"\r\n").encode("cp932")
        src=pack([("シナリオ\\kyo.s",blob)])
        scenes,texts,order,layouts=q.catalogue_details(src)
        originals=[" ".join(g) for g in groups]
        translations=["Un visitante reflexivo camina despacio por el jardin. Finalmente.",
                      "Otro visitante entra en la biblioteca silenciosa. Por fin.",
                      "El clima es agradable y el cielo esta despejado. Podemos salir."]
        prepared={q.cache_key(o):t for o,t in zip(originals,translations)}
        calls=[]
        class Memory:
            def __init__(self,*a):pass
            def get(self,k,*a):return prepared.get(k)
            def put(self,k,lang,s,t):prepared[k]=t;return True
        class Model:
            def translate_many(self,lang,items):
                calls.extend(items)
                return ["Al fin." for s in items]
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);side=root/"IA Traductora"/".local"/"QLIE";ipc=side/("live-"+"f"*32);ipc.mkdir(parents=True)
            # Four quick captures, including the same suffix from two
            # different paragraphs. All must survive one OPUS iteration.
            for line,previous in [(first,""),(suffix,first),(second,suffix),(suffix,second)]:
                key=q.source_key(line);prev=q.source_key(previous) if previous else ""
                q.save_json(ipc/("req-"+key+("-"+prev if prev else "")+".json"),{"schema":"ia-qlie-request-v1","id":key,"previous":prev,"text":line})
            errors=[]
            def work():
                try:q.run_catalog(root,root,side,ipc,{"pid":123},scenes,texts,order,lambda _:Model(),Memory,lambda *x:None,layouts)
                except Exception as e:errors.append(e)
            with patch.object(q,"owner_alive",return_value=True):
                th=threading.Thread(target=work);th.start()
                try:
                    deadline=time.monotonic()+8
                    while time.monotonic()<deadline:
                        try:progress=q.load_json(ipc/"progress.json")
                        except (ValueError,OSError):time.sleep(.02);continue
                        if progress["captured"]==4 and progress["ready"]>=len(order) and progress["context_ready"]==3:break
                        time.sleep(.02)
                    else:self.fail(f"incomplete physical queue: {progress}")
                    self.assertEqual(progress["fragments_ready"],4)
                    for i,(a,b) in enumerate(groups):
                        key1,key2=q.source_key(a),q.source_key(b)
                        p1=q.load_json(ipc/("out-"+key1+".json"))["text"]
                        p2=q.load_json(ipc/("out-"+key1+"-"+key2+".json"))["text"]
                        self.assertEqual(p1+" "+p2,translations[i])
                    self.assertEqual(calls,[suffix])
                    self.assertFalse(list(ipc.glob("req-*.json")))
                finally:
                    q.save_json(ipc/"stop.json",{});th.join(3)
                self.assertFalse(th.is_alive());self.assertFalse(errors)
    def test_physical_punctuation_normalization(self):
        self.assertEqual(q.normalize_piece("「This isn’t a problem…"),"This isn't a problem...")
        self.assertEqual(q.normalize_piece("A second line.」"),"A second line.")
        self.assertEqual(q.normalize("「This isn’t a problem… A second line.」"),"This isn't a problem... A second line.")
    def test_quote_inference_fallback(self):
        source="I don't know what 'right now' means."
        other="The train leaves soon."
        self.assertEqual(q.quote_variant(source), "I don't know what \"right now\" means.")
        self.assertEqual(q.quote_variant(source,True),"I don't know what right now means.")
        self.assertEqual(q.quote_variant("I don't know."),"I don't know.")
        calls=[]
        class Model:
            def translate_many(self,lang,items):
                calls.append(items)
                if len(calls)==1:return [None,"El tren sale pronto."]
                return ['No se que significa "ahora mismo".']
        result,retries=q.translate_quoted(Model(),[source,other],lambda *a:None)
        self.assertEqual(retries,1)
        self.assertEqual(result,["No se que significa 'ahora mismo'.","El tren sale pronto."])
        self.assertEqual(calls[1],[q.quote_variant(source)])
        class PlainModel:
            def translate_many(self,lang,items):
                return ["No se que significa ahora mismo." if s==q.quote_variant(source,True) else None for s in items]
        result,retries=q.translate_quoted(PlainModel(),[source],lambda *a:None)
        self.assertEqual(retries,2)
        self.assertEqual(result,["No se que significa ahora mismo."])
    def test_literal_quote_paragraphs_and_continuation(self):
        # Neutral examples reproduce the fan-script conventions: emphasis,
        # a brace on the first line, a continuation starting with a brace,
        # and a quote that crosses physical-line boundaries.
        groups=[
            ("none,A,「We {really} need to go.","We can return tomorrow.」"),
            ("none,A,「She said､","{Meet me tomorrow}.」"),
            ("none,A,「That {we can visit","the garden tomorrow}.」"),
            ("none,A,「What does {right now} mean?」",),
        ]
        blob=("\r\n\r\n".join("\r\n".join(group) for group in groups)+"\r\n").encode("cp932")
        scenes,texts,order,layouts=q.catalogue_details(pack([("シナリオ\\kyo_000.s",blob)]))
        records=list(q.script_records(blob))
        expected=[
            ("We 'really' need to go. We can return tomorrow.",("We 'really' need to go.","We can return tomorrow.")),
            ("She said, 'Meet me tomorrow'.",("She said,","'Meet me tomorrow'.")),
            ("That 'we can visit the garden tomorrow'.",("That 'we can visit","the garden tomorrow'.")),
            ("What does 'right now' mean?",("What does 'right now' mean?",)),
        ]
        self.assertEqual(records,expected)
        self.assertEqual(len(order),4)
        for x in ("{[unknown]Text}","{^command}","{@file}","<unknown>","{path\\file}"):
            self.assertIsNone(q.normalize(x))
        self.assertEqual(q.rendered("Dijo {ven ahora}."),"Dijo 'ven ahora'.")
        self.assertEqual(q.normalize_piece("「I」"),"I")
        self.assertEqual(q.rendered("Y."),"Y.")
        targets=["Debemos irnos de verdad. Podemos regresar manana.",
                 "Ella dijo, 'Nos vemos manana'.",
                 "Que 'podemos visitar el jardin manana'.",
                 "Que significa 'ahora mismo'?"]
        outputs=dict(zip((item[0] for item in expected),targets))
        class Memory:
            def __init__(self,*a):self.data={}
            def get(self,k,*a):return self.data.get(k)
            def put(self,k,lang,s,t):self.data[k]=t;return True
        class Model:
            def translate_many(self,lang,items):return [outputs[s] for s in items]
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);side=root/"IA Traductora"/".local"/"QLIE";ipc=side/("live-"+"c"*32);ipc.mkdir(parents=True)
            requests=0
            for _,lines in expected:
                previous=""
                for line in lines:
                    k=q.source_key(line)
                    self.assertEqual(q.normalize(line),line)
                    q.save_json(ipc/("req-"+k+("-"+previous if previous else "")+".json"),{"schema":"ia-qlie-request-v1","id":k,"previous":previous,"text":line})
                    previous=k;requests+=1
            errors=[]
            def work():
                try:q.run_catalog(root,root,side,ipc,{"pid":123},scenes,texts,order,lambda _:Model(),Memory,lambda *x:None,layouts)
                except Exception as e:errors.append(e)
            with patch.object(q,"owner_alive",return_value=True):
                th=threading.Thread(target=work);th.start()
                try:
                    deadline=time.monotonic()+8
                    while time.monotonic()<deadline:
                        try:progress=q.load_json(ipc/"progress.json")
                        except (ValueError,OSError):time.sleep(.02);continue
                        if progress["captured"]==requests and progress["ready"]==4 and progress["context_ready"]==3:break
                        time.sleep(.02)
                    else:self.fail(f"literal continuation queue incomplete: {progress}")
                    self.assertEqual(progress["fragments_ready"],6)
                    for (full,lines),target in zip(expected,targets):
                        keys=tuple(q.source_key(line) for line in lines)
                        result=[q.load_json(ipc/("out-"+k+".json"))["text"] for k in keys]
                        self.assertEqual(" ".join(result),target)
                        self.assertEqual(q.load_json(ipc/("out-"+q.source_key(full)+".json"))["text"],target)
                        if len(keys)>1:
                            self.assertEqual(q.load_json(ipc/("out-"+keys[0]+"-"+keys[1]+".json"))["text"],result[1])
                    self.assertFalse(list(ipc.glob("req-*.json")))
                finally:
                    q.save_json(ipc/"stop.json",{});th.join(3)
                self.assertFalse(th.is_alive());self.assertFalse(errors)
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
