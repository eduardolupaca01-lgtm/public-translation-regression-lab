import tempfile, time, json, unittest
from pathlib import Path
from unity_pipeline import *

class PipelineTests(unittest.TestCase):
    def test_historical_versions(self):
        examples={"1.0.0f1":"legacy","2.6.1f1":"legacy","3.5.7f1":"legacy","4.5.5f1":"legacy","4.6.3f1":"classic","5.6.7f1":"classic","2017.4.40f1":"transitional","2018.4.36f1":"transitional","2019.4.40f1":"transitional","2020.3.48f1":"transitional","2021.3.45f1":"modern","2022.3.62f1":"modern","2023.2.20f1":"modern","6000.6.11f1":"modern","7000.0.0a22":"preview"}
        for v,group in examples.items():
            with self.subTest(v=v):
                p=version_profile(v);self.assertEqual(p["group"],group);self.assertFalse(p["native_certified"])
        self.assertEqual(version_profile("8000.0.0f1")["group"],"unclassified")
        self.assertRaises(ValueError,version_profile,"Unity 6")
    def test_bundle_headers_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"asset"
            for sig in (b"UnityFS",b"UnityRaw",b"UnityWeb"):
                with self.subTest(sig=sig):
                    p.write_bytes(sig+b"\0"+(6).to_bytes(4,"big")+b"5.x.x\0"+b"2022.3.62f1\0"+b"\xff\x00")
                    before=p.read_bytes()
                    report=bundle_header(p)
                    self.assertEqual(report["version"],"2022.3.62f1")
                    self.assertFalse(report["payload_read"]);self.assertEqual(p.read_bytes(),before)
            p.write_bytes(b"UnityFS\0");self.assertRaises(ValueError,bundle_header,p)
    def test_catalog_context_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"strings.json"
            data={"schema":"unity-ia-catalog-v1","entries":[{"context":"menu","key":"save","en":"Save"},{"context":"dialogue","key":"save","en":"Save"}]}
            p.write_text(json.dumps(data))
            self.assertEqual(len(list(catalog_entries(p,"en"))),2)
            data["entries"].append(data["entries"][0]);p.write_text(json.dumps(data))
            self.assertRaises(ValueError,lambda:list(catalog_entries(p,"en")))
            p.write_text('{"schema":"unity-ia-catalog-v1","schema":"other","entries":[]}')
            self.assertRaises(ValueError,lambda:list(catalog_entries(p,"en")))
    def test_rich_text_preserves_controls(self):
        s='<#FF0000><b>Open</b></color> {player} [Enter] 25% <sprite=1>\r\n[Quest started]'
        t='<#FF0000><b>Abre</b></color> {player} [Enter] 25% <sprite=1>\r\n[Misión iniciada]'
        self.assertTrue(valid(s,t))
        self.assertFalse(valid(s,t.replace("[Enter]","[Escape]")))
        self.assertFalse(valid(s,t.replace("</b>","")))
        self.assertFalse(valid(s,t.replace("25%","30%")))
        self.assertFalse(valid(s,t.replace("\r\n","\n")))
    def test_long_translation_reconstructs_all(self):
        source='<color=red>'+('Open the door. '*120)+'</color>\r\nNext scene.'
        seen=[]
        def infer(lang,text):
            seen.append(text);return text.replace("Open the door.","Abre la puerta principal.").replace("Next scene.","Siguiente escena.")
        output=translate_complete(source,"en",infer)
        self.assertGreater(len(seen),1)
        self.assertTrue(all(len(x)<=400 for x in seen))
        self.assertEqual(output.count("Abre la puerta principal."),120)
        self.assertTrue(output.endswith("\r\nSiguiente escena."))
        self.assertTrue(valid(source,output));self.assertGreater(len(output),len(source))
    def test_untranslatable_piece_rejects_complete(self):
        self.assertRaises(ValueError,translate_complete,"<b>Open</b> Door","en",lambda l,s:"Abre" if s=="Open" else s)
        self.assertRaises(ValueError,lambda:list(chunks("x"*401)))
        self.assertRaises(ValueError,translate_complete,"Open","en",lambda l,s:"<b>Abre</b>")
    def test_japanese_and_notification(self):
        self.assertTrue(valid("任務を開始。 ２５%","Inicia la misión. 25%"))
        self.assertTrue(valid('"Quest started"','"Misión iniciada"'))
        self.assertTrue(valid("Damage 46: {enemy}","Daño 46: {enemy}"))
        self.assertFalse(valid("Damage 46: {enemy}","Daño 47: {enemy}"))
    def test_priority_dedup_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d)
            key=q.enqueue("scene","en","Open");other=q.enqueue("menu","en","Save")
            self.assertEqual(key,q.enqueue("scene","en","Open",priority=0))
            first=q.claim(1)[0]
            self.assertEqual(first[0],key);self.assertEqual(first[4],0)
            self.assertFalse(q.complete(key,"wrong","Abre"))
            self.assertTrue(q.complete(key,first[1],"Abre"))
            q.close();q=Queue(d)
            self.assertEqual(q.get(key),"Abre")
            self.assertEqual(q.claim(1)[0][0],other)
            q.close()
    def test_retry_and_late_reply(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("menu","en","Open")
            old=q.claim(1)[0];q.db.execute("UPDATE queue SET expires=0");q.db.commit()
            current=q.claim(1)[0]
            self.assertFalse(q.complete(key,old[1],"Abre"));self.assertFalse(q.complete(key,current[1],"Open"))
            self.assertTrue(q.fail(key,current[1],"temporary",retry=True))
            last=q.claim(1)[0];self.assertTrue(q.fail(key,last[1],"temporary",retry=True))
            self.assertEqual(q.counts(),{"rejected":1});self.assertIsNone(q.get(key));q.close()
    def test_game_memory_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"one";b=Path(d)/"two";a.mkdir();b.mkdir()
            sentinel=a/"save.dat";sentinel.write_bytes(b"original")
            q=Queue(a);key=q.enqueue("menu","en","Open");claim=q.claim(1)[0];q.complete(key,claim[1],"Abre");q.close()
            q=Queue(b);self.assertIsNone(q.get(key));q.close()
            self.assertEqual(sentinel.read_bytes(),b"original")
    def test_parallel_leases_distinct(self):
        with tempfile.TemporaryDirectory() as d:
            a=Queue(d);b=Queue(d)
            for i in range(13):a.enqueue("scene","en","Open "+str(i))
            first={j[0] for j in a.claim()};second={j[0] for j in b.claim()}
            self.assertEqual(len(first),6);self.assertEqual(len(second),6);self.assertFalse(first&second)
            self.assertEqual(len(a.claim()),1)
            a.close();b.close()
    def test_complete_rejects_stale_after_expiry(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("scene","en","Open");ticket=q.claim(1)[0]
            q.db.execute("UPDATE queue SET expires=0");q.db.commit()
            self.assertFalse(q.complete(key,ticket[1],"Abre"));self.assertIsNone(q.get(key));q.close()

if __name__=="__main__":unittest.main()
