"""R8 installed worker: owner starts exact executable, stdin EOF ends session.
No external process discovery, game launching, game code patching or global files.
"""
import argparse,json,os,sys
from pathlib import Path
from installer import verify_installed,sidecar,operation_lock,model_identity
import player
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

def run_session(exe,approval_sha,manifest_sha,input_stream,output_stream,client_factory=NeuralClient,require_frozen=False,prepare=False,preparation_factory=None):
    exe=Path(exe).absolute();side=sidecar(exe.parent)
    with operation_lock(side):
        engine,_=verify_installed(exe,approval_sha,manifest_sha)
        if require_frozen and (not getattr(sys,"frozen",False) or Path(sys.executable).resolve()!= (engine/"UnityRuntime.exe").resolve()):
            raise ValueError("runtime-location")
        # Parent pipe is the sole session lifetime. Never trust a recyclable PID.
        # Parent must send a first line and keep its pipe open.
        if input_stream.readline(128)!="IA_UNITY_START_V1\n":raise ValueError("session-start")
        info=None
        if prepare:
            # Reject an unsupported or ambiguous game profile before loading
            # OPUS or starting any inference-related model initialization.
            info=player.inspect(exe)
            if info.get("route")=="hold" or info.get("backend") not in ("mono","il2cpp") or not info.get("version") or info.get("arch") not in ("x86","x64","arm64"):
                raise ValueError("UNITY_R52_PROFILE_HELD")
        model=model_identity(engine)
        # Load and preflight OPUS before starting the 25-second initial gate.
        # The Unity owner displays its startup panel while this worker initializes.
        client=client_factory(engine)
        preparation=None
        if prepare:
            r52_dir=str(Path(__file__).resolve().parents[1]/"r52")
            if r52_dir not in sys.path:sys.path.insert(0,r52_dir)
            if preparation_factory is None:
                from preparation import PreparedSession
                preparation_factory=PreparedSession
            preparation=preparation_factory(
                exe.parent,info["version"],info["backend"],info["arch"],model,
                executable_sha256=player.digest(exe),
            )
        bridge=Bridge(exe.parent,client,model,preparation=preparation)
        try:
            port=bridge.start()
            output_stream.write(json.dumps({"schema":"ia-unity-mailbox-v1","port":port,"token":bridge.token},separators=(",",":"))+"\n");output_stream.flush()
            # No commands accepted; only an EOF on the owned pipe ends the session.
            if input_stream.read(1)!="":raise ValueError("session-command")
        finally:bridge.close(timeout=90)
    return 0

def main():
    p=argparse.ArgumentParser();p.add_argument("--exe",required=True,type=Path);p.add_argument("--approval-sha",required=True);p.add_argument("--manifest-sha",required=True);p.add_argument("--r52-prepare",action="store_true")
    a=p.parse_args()
    try:return run_session(a.exe,a.approval_sha,a.manifest_sha,sys.stdin,sys.stdout,require_frozen=True,prepare=a.r52_prepare)
    except Exception as error:
        # Only stable all-caps codes are exposed; never paths or source text.
        code=str(error)
        if not code or len(code)>128 or any(not (c.isupper() or c.isdigit() or c=="_") for c in code):
            code="IA_UNITY_RUNTIME_HOLD"
        print(code,file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
