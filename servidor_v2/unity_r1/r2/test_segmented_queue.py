import tempfile,unittest
from pathlib import Path
from unity_pipeline import Queue,valid
from unity_worker_client import TemporaryError
from segmented_queue import plan,assemble,run_slice,count_context
class Client:
    def __init__(self):self.calls=[]
    def infer(self,lang,text):
        self.calls.append(text)
        return {"Open the door.":"Abre la puerta.","Next scene.":"Siguiente escena.","Save":"Guardar","Quest started":"Misión iniciada","おはようございます。":"Buenos días.","Thank you.":"Gracias.","Open 25 doors.":"Abre 25 puertas."}[text]
class SliceTests(unittest.TestCase):
    def test_foreground_preempts_background_at_fragment_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);c=Client()
            slow=q.enqueue("inventory","en","<b>Open the door.</b>\r\nNext scene.",priority=2)
            self.assertEqual(run_slice(q,c),"partial");self.assertIsNone(q.get(slow))
            fast=q.enqueue("notification","en","Save",priority=0)
            self.assertEqual(run_slice(q,c),"done");self.assertEqual(q.get(fast),"Guardar")
            self.assertEqual(run_slice(q,c),"done");self.assertEqual(q.get(slow),"<b>Abre la puerta.</b>\r\nSiguiente escena.")
            self.assertEqual(c.calls,["Open the door.","Save","Next scene."])
            self.assertEqual(q.db.execute("SELECT max(attempts) FROM queue").fetchone(),(1,));q.close()
    def test_restart_resumes_without_reinference(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);c=Client();key=q.enqueue("story","en","Open the door.\nNext scene.\nOpen the door.")
            self.assertEqual(run_slice(q,c),"partial");q.close()
            q=Queue(d);c=Client()
            self.assertIsNone(q.get(key));self.assertEqual(run_slice(q,c),"partial")
            self.assertEqual(run_slice(q,c),"done")
            self.assertEqual(c.calls,["Next scene."])
            self.assertEqual(q.get(key),"Abre la puerta.\nSiguiente escena.\nAbre la puerta.")
            self.assertEqual(q.db.execute("SELECT count(*) FROM unity_segment_progress").fetchone(),(0,));q.close()
    def test_balanced_wrappers_and_invariant_label(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);c=Client()
            source='[Quest started]\r\n<color=red>No</color>\n"Thank you." [Enter]'
            key=q.enqueue("menu","en",source)
            self.assertEqual(run_slice(q,c),"partial");self.assertEqual(run_slice(q,c),"done")
            self.assertEqual(q.get(key),'[Misión iniciada]\r\n<color=red>No</color>\n"Gracias." [Enter]')
            self.assertEqual(c.calls,["Quest started","Thank you."])
            ja=q.enqueue("dialogue","ja","「おはようございます。」")
            self.assertEqual(run_slice(q,c),"done");self.assertEqual(q.get(ja),"「Buenos días.」");q.close()
    def test_partial_error_never_publishes(self):
        class Wrong(Client):
            def infer(self,lang,text):return "Abre 24 puertas." if text=="Open 25 doors." else super().infer(lang,text)
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("dialogue","en","Save\nOpen 25 doors.")
            self.assertEqual(run_slice(q,Wrong()),"partial")
            self.assertEqual(run_slice(q,Wrong()),"rejected");self.assertIsNone(q.get(key))
            self.assertEqual(q.counts(),{"rejected":1});q.close()
    def test_retry_preserves_completed_fragment(self):
        class Retry(Client):
            def infer(self,lang,text):raise TemporaryError("offline")
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("dialogue","en","Save\nNext scene.")
            self.assertEqual(run_slice(q,Client()),"partial")
            self.assertEqual(run_slice(q,Retry()),"retry")
            c=Client();self.assertEqual(run_slice(q,c),"done");self.assertEqual(c.calls,["Next scene."])
            self.assertEqual(q.get(key),"Guardar\nSiguiente escena.");q.close()
    def test_expired_lease_does_not_commit_progress(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("dialogue","en","Save\nNext scene.")
            class Late(Client):
                def infer(self,lang,text):
                    q.db.execute("UPDATE queue SET expires=0");q.db.commit();return "Guardar"
            self.assertEqual(run_slice(q,Late()),"not-committed")
            self.assertEqual(q.db.execute("SELECT count(*) FROM unity_segment_progress").fetchone(),(0,))
            self.assertIsNone(q.get(key));q.close()
    def test_large_source_plan_exact(self):
        source="<b>"+("Open the door. "*6000)+"</b>\r\nNext scene."
        pieces=plan(source,"en")
        self.assertEqual("".join(x for _,x in pieces),source)
        tasks=[x for role,x in pieces if role=="translate"]
        self.assertGreater(len(tasks),100);self.assertTrue(all(len(x)<=400 for x in tasks))
        answer=assemble(pieces,["Abre la puerta." if t=="Open the door." else "Siguiente escena." for t in tasks],"en")
        self.assertEqual(answer.count("Abre la puerta."),6000);self.assertTrue(valid(source,answer))
    def test_nested_edges_byte_exact(self):
        s='[ ("Quest started") ]'
        self.assertEqual("".join(t for _,t in plan(s,"en")),s)
    def test_model_filter_keeps_other_pending(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);old=q.enqueue("x","en","Save",model="old",priority=0)
            new=q.enqueue("x","en","Save",model="new",priority=2)
            self.assertEqual(run_slice(q,Client(),model="new"),"done")
            self.assertIsNone(q.get(old));self.assertEqual(q.get(new),"Guardar");q.close()
    def test_contextual_count_labels_preserve_source_and_controls(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d)
            class Contextual:
                def __init__(self):self.calls=[]
                def infer(self,lang,text):
                    self.calls.append((lang,text));return "Número de objetos"
            c=Contextual()
            for source in ("<b>アイテム</b>：{count}","アイテム: {count}"):
                key=q.enqueue("hud","ja",source)
                self.assertEqual("".join(x for _,x in plan(source,"ja")),source)
                self.assertEqual(run_slice(q,c),"done")
                self.assertEqual(q.get(key),source.replace("アイテム","Número de objetos"))
                self.assertTrue(valid(source,q.get(key)))
            self.assertEqual(c.calls,[("ja","アイテムの数"),("ja","アイテムの数")])
            for s,lang in [("アイテム","ja"),("アイテム: {player}","ja"),("アイテム: {count}\n続く","ja"),("Coins: {count}","en")]:
                self.assertIsNone(count_context(s,lang))
            q.close()
if __name__=="__main__":unittest.main()
