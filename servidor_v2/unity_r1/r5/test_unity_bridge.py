import tempfile,time,unittest,json,urllib.request,urllib.error,threading
from pathlib import Path
from unity_bridge import Bridge
class Fake:
    def __init__(self):self.calls=[]
    def infer(self,lang,text):
        self.calls.append((lang,text))
        return {"Open":"Abre","Next scene.":"Siguiente escena.","Save":"Guardar","おはようございます。":"Buenos días."}[text]
def post(port,token,route,body,extra=None):
    headers={"X-IA-Token":token,"Content-Type":"application/json"};headers.update(extra or {})
    req=urllib.request.Request("http://127.0.0.1:%d%s"%(port,route),data=json.dumps(body).encode(),headers=headers)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=4) as r:return json.load(r)
def request(port,bridge,context,id,text,language="en",priority=0):
    return post(port,bridge.token,"/v1/request",{"context":context,"line_id":id,"language":language,"source":text,"priority":priority})
def await_result(port,bridge,key):
    end=time.monotonic()+5
    while time.monotonic()<end:
        r=post(port,bridge.token,"/v1/result",{"id":key})
        if r["state"] in ("done","rejected"):return r
        time.sleep(.02)
    raise AssertionError("queue timeout")
class BridgeTests(unittest.TestCase):
    def test_native_mailbox_reopen_and_context(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);save=root/"save.dat";save.write_bytes(b"original")
            fake=Fake();b=Bridge(root,fake,"model1");port=b.start()
            try:
                a=request(port,b,"dialogue","one","<color=red>Open</color>\r\nNext scene.")
                r=await_result(port,b,a["id"]);self.assertEqual(r["translated"],"<color=red>Abre</color>\r\nSiguiente escena.")
                again=request(port,b,"dialogue","one","<color=red>Open</color>\r\nNext scene.")
                self.assertEqual(again["id"],a["id"]);self.assertEqual(again["state"],"done")
                x=request(port,b,"dialogue","two","おはようございます。","ja")
                self.assertEqual(await_result(port,b,x["id"])["translated"],"Buenos días.")
                self.assertEqual(len(fake.calls),3)
            finally:b.close()
            second=Fake();b=Bridge(root,second,"model1");port=b.start()
            try:
                self.assertEqual(request(port,b,"dialogue","one","<color=red>Open</color>\r\nNext scene.")["state"],"done")
                self.assertEqual(second.calls,[])
                other=request(port,b,"menu","one","Open")
                self.assertNotEqual(other["id"],a["id"]);self.assertEqual(await_result(port,b,other["id"])["translated"],"Abre")
            finally:b.close()
            self.assertEqual(save.read_bytes(),b"original")
    def test_session_and_browser_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            b=Bridge(d,Fake(),"model");port=b.start()
            try:
                for token,extra in (("wrong",{}),(b.token,{"Origin":"https://example.invalid"})):
                    with self.assertRaises(urllib.error.HTTPError) as cm:post(port,token,"/v1/result",{"id":"0"*64},extra)
                    self.assertEqual(cm.exception.code,403)
                with self.assertRaises(urllib.error.HTTPError) as cm:post(port,b.token,"/v1/result",{"id":"../x"})
                self.assertEqual(cm.exception.code,400)
                self.assertEqual(post(port,b.token,"/v1/result",{"id":"0"*64})["state"],"unknown")
                self.assertEqual(b.status()["counts"],{})
            finally:b.close()
    def test_rejected_not_counted_as_ready(self):
        class Invalid:
            def infer(self,lang,text):return text
        with tempfile.TemporaryDirectory() as d:
            b=Bridge(d,Invalid(),"model");port=b.start()
            try:
                a=request(port,b,"choice","one","Open")
                r=await_result(port,b,a["id"])
                self.assertEqual(r["state"],"rejected");self.assertNotIn("translated",r)
            finally:b.close()
    def test_old_model_jobs_are_not_translated_by_new_model(self):
        from unity_pipeline import Queue
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d)
            old=q.enqueue("context","en","Open",model="old",priority=0);q.close()
            fake=Fake();b=Bridge(d,fake,"new");port=b.start()
            try:
                self.assertEqual(post(port,b.token,"/v1/result",{"id":old})["state"],"unknown")
                self.assertEqual(b.status()["counts"],{})
                result=request(port,b,"menu","one","Save")
                self.assertEqual(await_result(port,b,result["id"])["translated"],"Guardar")
                self.assertEqual(fake.calls,[("en","Save")])
            finally:b.close()
            q=Queue(d)
            try:self.assertEqual(q.db.execute("SELECT state FROM queue WHERE id=?",(old,)).fetchone(),("pending",))
            finally:q.close()
    def test_context_policy_bypasses_only_stale_count_cache(self):
        from unity_pipeline import Queue
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d)
            source="<b>アイテム</b>：{count}"
            old=q.enqueue(json.dumps(["inventory","one"],separators=(",",":")),"ja",source,model="model",priority=0)
            other=q.enqueue(json.dumps(["menu","two"],separators=(",",":")),"en","Save",model="model",priority=0)
            for key,lease,lang,text,_ in q.claim(6):
                q.complete(key,lease,"<b>Texto anterior</b>：{count}" if key==old else "Guardar")
            q.close()
            class Count:
                def __init__(self):self.calls=[]
                def infer(self,lang,text):
                    self.calls.append(text);return "Número de objetos"
            c=Count();b=Bridge(d,c,"model");port=b.start()
            try:
                self.assertEqual(b.result({"id":old})["state"],"unknown")
                self.assertEqual(request(port,b,"menu","two","Save")["id"],other)
                current=request(port,b,"inventory","one",source,"ja")
                self.assertNotEqual(current["id"],old)
                self.assertEqual(await_result(port,b,current["id"])["translated"],"<b>Número de objetos</b>：{count}")
                self.assertEqual(c.calls,["アイテムの数"])
            finally:b.close()
            q=Queue(d)
            try:self.assertEqual(q.get(old),"<b>Texto anterior</b>：{count}")
            finally:q.close()
if __name__=="__main__":unittest.main()
