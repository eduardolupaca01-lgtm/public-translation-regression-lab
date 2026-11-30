"""Genuine OPUS through the new Unity R5 mailbox and the existing worker HTTP API."""
import argparse,json,re,secrets,sys,tempfile,threading,time,urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from unity_bridge import Bridge
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r2"))
from probe_real_opus import UnityNeuralService
from unity_worker_client import WorkerClient
from unity_pipeline import valid
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"worker"))
from IATraductora import NeuralOPUS,make_handler

def call(port,token,route,body):
    req=urllib.request.Request("http://127.0.0.1:%d%s"%(port,route),data=json.dumps(body,ensure_ascii=False).encode(),headers={"X-IA-Token":token,"Content-Type":"application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=8) as r:return json.load(r)
def probe(engine):
    neural=NeuralOPUS(engine,pilot_threads=2);neural.check_all();neural.check_inference()
    service=UnityNeuralService(neural)
    samples=[("dialogue","en","<color=#f00>Thank you for your help.</color>",r"gracias|agradezco|agradecemos|ayuda|asistencia"),
             ("notification","ja","<b>おはようございます。</b> [Enter]",r"buenos|buen|días|día|hola")]
    with tempfile.TemporaryDirectory(prefix="unity-r5-real-") as d,ThreadingHTTPServer(("127.0.0.1",0),make_handler(service)) as upstream:
        thread=threading.Thread(target=upstream.serve_forever,daemon=True);thread.start()
        try:
            client=WorkerClient(upstream.server_port,service.token,timeout=60)
            root=Path(d);sentinel=root/"save.dat";sentinel.write_bytes(b"original")
            bodies=[{"context":"intro","line_id":ctx,"language":lang,"source":source,"priority":0} for ctx,lang,source,_ in samples]
            b=Bridge(root,client,"r46-verified-opus")
            try:
                port=b.start()
                keys=[call(port,b.token,"/v1/request",body)["id"] for body in bodies]
                for key,(_,lang,source,pattern) in zip(keys,samples):
                    deadline=time.monotonic()+120
                    while time.monotonic()<deadline:
                        result=call(port,b.token,"/v1/result",{"id":key})
                        if result["state"] in ("done","rejected"):break
                        time.sleep(.1)
                    else:raise RuntimeError("UNITY_R5_REAL_TIMEOUT")
                    if result["state"]!="done" or not valid(source,result.get("translated")) or not re.search(pattern,result["translated"],re.I):
                        raise RuntimeError("UNITY_R5_REAL_RESULT_"+lang)
                if service.translations!=2:raise RuntimeError("UNITY_R5_REAL_COUNT")
            finally:b.close(timeout=65)
            b=Bridge(root,client,"r46-verified-opus")
            try:
                port=b.start()
                if any(call(port,b.token,"/v1/request",body)["state"]!="done" for body in bodies):raise RuntimeError("UNITY_R5_REOPEN")
                if service.translations!=2 or sentinel.read_bytes()!=b"original":raise RuntimeError("UNITY_R5_PERSISTENCE")
            finally:b.close(timeout=65)
        finally:upstream.shutdown();thread.join()
    print("UNITY_R5_REAL_MAILBOX_PASS: 2 genuine neural translations; complete tagged text; persistent reopen; no new inference")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--engine",required=True,type=Path);probe(p.parse_args().engine)
