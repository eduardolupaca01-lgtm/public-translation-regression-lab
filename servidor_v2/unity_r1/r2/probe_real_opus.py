"""Real OPUS probe through the Servidor HTTP contract and Unity queue.
Only public neutral fixture text. No model, token or unencrypted artifact output.
"""
import argparse, collections, re, secrets, sys, tempfile, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from unity_pipeline import Queue, valid
from unity_worker_client import WorkerClient, run_one

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"worker"))
from IATraductora import NeuralOPUS, native_quality_reason, make_handler

class UnityNeuralService:
    def __init__(self,neural):
        self.neural=neural;self.token=secrets.token_hex(32)
        self.cache=collections.OrderedDict();self.translations=0;self.failures=0;self.quality_rejected=0
        self.lock=threading.RLock()
    def translate(self,lang,text):
        if lang not in ("en","ja") or not isinstance(text,str) or not 0<len(text)<=1800:
            raise ValueError("request")
        with self.lock:
            key=(lang,text)
            if key in self.cache:return self.cache[key]
            try:
                result=self.neural.translate(lang,text)
                reason=native_quality_reason(lang,text,result)
                if reason:raise RuntimeError(reason)
            except RuntimeError:
                self.quality_rejected+=1;raise
            self.cache[key]=result
            if len(self.cache)>3000:self.cache.popitem(last=False)
            self.translations+=1
            return result
    def translate_batch(self,lang,texts):
        if not isinstance(texts,list) or not 1<=len(texts)<=6:raise ValueError("batch")
        return [{"translated":self.translate(lang,text)} for text in texts]

def probe(engine):
    neural=NeuralOPUS(engine,pilot_threads=2)
    neural.check_all()
    neural.check_inference()
    service=UnityNeuralService(neural)
    cases=[
        ("dialogue","en","<color=#f00>Thank you for your help.</color>",r"gracias|agradezco|agradecemos|ayuda|asistencia"),
        ("notification","ja","<b>おはようございます。</b> [Enter]",r"buenos|buen|días|día|hola"),
    ]
    with tempfile.TemporaryDirectory(prefix="unity-neural-probe-") as directory:
        root=Path(directory)
        sentinel=root/"original-save.dat";sentinel.write_bytes(b"original")
        with ThreadingHTTPServer(("127.0.0.1",0),make_handler(service)) as server:
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            client=WorkerClient(server.server_port,service.token,timeout=60)
            try:
                q=Queue(root)
                try:
                    keys=[q.enqueue(ctx,lang,text,model="r46-verified-opus",priority=0) for ctx,lang,text,_ in cases]
                    for _ in cases:
                        if run_one(q,client)!="done":raise RuntimeError("UNITY_REAL_NEURAL_JOB_REJECTED")
                    for key,(_,lang,source,pattern) in zip(keys,cases):
                        answer=q.get(key)
                        if not valid(source,answer) or not re.search(pattern,answer,re.I):raise RuntimeError("UNITY_REAL_NEURAL_OUTPUT_INVALID_"+lang)
                    if service.translations!=2:raise RuntimeError("UNITY_REAL_NEURAL_CALL_COUNT")
                finally:q.close()
                q=Queue(root)
                try:
                    for key,(ctx,lang,source,_) in zip(keys,cases):
                        if q.enqueue(ctx,lang,source,model="r46-verified-opus",priority=0)!=key or q.get(key) is None:
                            raise RuntimeError("UNITY_REAL_MEMORY_REOPEN")
                    if run_one(q,client)!="idle" or service.translations!=2 or sentinel.read_bytes()!=b"original":
                        raise RuntimeError("UNITY_REAL_MEMORY_OR_SAVE")
                finally:q.close()
            finally:server.shutdown();worker.join(timeout=10)
    print("UNITY_REAL_OPUS_EN_JA_PASS: 2 genuine inferences, native control bytes, complete memory and reopen")
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--engine",required=True,type=Path)
    probe(parser.parse_args().engine)
