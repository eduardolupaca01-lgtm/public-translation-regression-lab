import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from test_unity_ra04 import ra, Neural, native_quality_reason, GAME, PLAN, MODEL

class TestUnityRA05(unittest.TestCase):
    def test_presentation_api_and_no_text_in_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=ra.Service(Path(tmp),GAME,PLAN,MODEL,[],lambda:Neural({}),native_quality_reason)
            server=ra.ThreadingHTTPServer(("127.0.0.1",0),ra.handler(s))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base="http://127.0.0.1:"+str(server.server_port)
            def call(path,body=None,auth=True):
                req=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,
                    headers={"X-IA-Token":s.token} if auth else {})
                with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
            data={"backend":"Mono","observed":6,"applied":3,"excluded":5,"font_rejected":1,"errors":0,"startup_released":True}
            try:
                self.assertNotIn("presentation",call("/status"))
                with self.assertRaises(urllib.error.HTTPError) as e:call("/presentation",data,False)
                self.assertEqual(e.exception.code,403)
                for bad in ({**data,"text":"Secret"},{**data,"applied":-1},{**data,"observed":True},{**data,"backend":"wrong"}):
                    with self.assertRaises(urllib.error.HTTPError) as e:call("/presentation",bad)
                    self.assertEqual(e.exception.code,400)
                self.assertEqual(call("/presentation",data),{"state":"accepted"})
                self.assertEqual(call("/status")["presentation"],data)
                with self.assertRaises(urllib.error.HTTPError) as e:call("/presentation",{**data,"applied":2})
                self.assertEqual(e.exception.code,400)
                self.assertNotIn("Secret",json.dumps(call("/status")))
                self.assertEqual(call("/status")["presentation"]["applied"],3)
            finally:
                server.shutdown();server.server_close();thread.join();s.close()
if __name__=="__main__":
    unittest.main()
