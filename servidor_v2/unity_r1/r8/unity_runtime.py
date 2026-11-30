"""R8 installed worker: owner starts exact executable, stdin EOF ends session.
No external process discovery, game launching, game code patching or global files.
"""
import argparse,json,os,sys
from pathlib import Path
from installer import verify_installed,sidecar,operation_lock,model_identity
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r5"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r2"))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"worker"))
from unity_bridge import Bridge
from unity_worker_client import PermanentError

class NeuralClient:
    def __init__(self,engine):
        from IATraductora import NeuralOPUS,native_quality_reason
        self.quality=native_quality_reason
        self.neural=NeuralOPUS(engine,pilot_threads=2)
        self.neural.check_all()
        self.neural.check_inference()
    def infer(self,lang,text):
        try:answer=self.neural.translate(lang,text)
        except RuntimeError:raise PermanentError("neural-rejected") from None
        if self.quality(lang,text,answer):raise PermanentError("neural-quality")
        return answer

def run_session(exe,approval_sha,manifest_sha,input_stream,output_stream,client_factory=NeuralClient,require_frozen=False):
    exe=Path(exe).absolute();side=sidecar(exe.parent)
    with operation_lock(side):
        engine,_=verify_installed(exe,approval_sha,manifest_sha)
        if require_frozen and (not getattr(sys,"frozen",False) or Path(sys.executable).resolve()!= (engine/"UnityRuntime.exe").resolve()):
            raise ValueError("runtime-location")
        # Parent pipe is the sole session lifetime. Never trust a recyclable PID.
        # Parent must send a first line and keep its pipe open.
        if input_stream.readline(128)!="IA_UNITY_START_V1\n":raise ValueError("session-start")
        client=client_factory(engine)
        bridge=Bridge(exe.parent,client,model_identity(engine))
        try:
            port=bridge.start()
            output_stream.write(json.dumps({"schema":"ia-unity-mailbox-v1","port":port,"token":bridge.token},separators=(",",":"))+"\n");output_stream.flush()
            # No commands accepted; only an EOF on the owned pipe ends the session.
            if input_stream.read(1)!="":raise ValueError("session-command")
        finally:bridge.close(timeout=90)
    return 0

def main():
    p=argparse.ArgumentParser();p.add_argument("--exe",required=True,type=Path);p.add_argument("--approval-sha",required=True);p.add_argument("--manifest-sha",required=True)
    a=p.parse_args()
    try:return run_session(a.exe,a.approval_sha,a.manifest_sha,sys.stdin,sys.stdout,require_frozen=True)
    except Exception:
        # No token, local paths or text in diagnostics.
        print("IA_UNITY_RUNTIME_HOLD",file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
