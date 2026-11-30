import tempfile, threading, json, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unity_pipeline import Queue
from unity_worker_client import WorkerClient, run_one

class WorkerTests(unittest.TestCase):
    def with_server(self,behavior,fn):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path!="/translate" or self.headers.get("X-IA-Token")!="session-test":
                    self.send_error(403);return
                result=behavior(body)
                if isinstance(result,int):self.send_error(result);return
                raw=json.dumps(result,ensure_ascii=False).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
            def log_message(self,*args):pass
        with HTTPServer(("127.0.0.1",0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:fn(WorkerClient(server.server_port,"session-test"))
            finally:server.shutdown();thread.join()
    def test_formatted_roundtrip_and_priority(self):
        seen=[]
        def behavior(body):
            seen.append(body)
            translation={"Open":"Abre","Next scene.":"Siguiente escena."}.get(body["text"],"Texto")
            return {"source":body["source"],"target":"es","translated":translation}
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);q.enqueue("future","en","Later",priority=2)
            source="<color=red>Open</color>\r\nNext scene."
            key=q.enqueue("dialogue","en",source,priority=0)
            self.with_server(behavior,lambda c:self.assertEqual(run_one(q,c),"done"))
            self.assertEqual(q.get(key),"<color=red>Abre</color>\r\nSiguiente escena.")
            self.assertEqual([x["text"] for x in seen],["Open","Next scene."])
            self.assertEqual(q.counts(),{"done":1,"pending":1});q.close()
    def test_transient_failure_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("menu","en","Open")
            self.with_server(lambda b:503,lambda c:self.assertEqual(run_one(q,c),"retry"))
            self.assertEqual(q.counts(),{"pending":1})
            self.with_server(lambda b:{"source":"en","target":"es","translated":"Abre"},lambda c:self.assertEqual(run_one(q,c),"done"))
            self.assertEqual(q.get(key),"Abre");q.close()
    def test_wrong_language_no_commit(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("menu","en","Open")
            self.with_server(lambda b:{"source":"ja","target":"es","translated":"Abre"},lambda c:self.assertEqual(run_one(q,c),"rejected"))
            self.assertIsNone(q.get(key));self.assertEqual(q.counts(),{"rejected":1});q.close()
    def test_partial_failure_never_saved(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(d);key=q.enqueue("dialogue","en","<b>Open</b> Door")
            def behavior(body):
                if body["text"]=="Open":return {"source":"en","target":"es","translated":"Abre"}
                return 422
            self.with_server(behavior,lambda c:self.assertEqual(run_one(q,c),"rejected"))
            self.assertIsNone(q.get(key));q.close()
if __name__=="__main__":unittest.main()
