"""Windows-only acceptance fixture. This worker is never shipped.
Uses the actual Godot service and Windows parent-process monitor, replacing
only the neural inference with deterministic responses for original lab text.
"""
import argparse
import sys
from pathlib import Path

from godot_runtime import run_godot
from IATraductora import monitor_game_lifetime, write_startup_code

class Deterministic:
    def __init__(self, engine):
        self.counter=engine.parent/"fixture-inference-count.txt"
    def translate(self, lang, source):
        with self.counter.open("a",encoding="ascii") as out:
            out.write("inference\n")
        return {
            "Thank you for your help.":"Gracias por tu ayuda.",
            "おはようございます。":"Buenos días.",
            "Continue please":"Continuar, por favor.",
            "Next scene":"Siguiente escena",
        }.get(source,source)

def main():
    if sys.platform!="win32" or not getattr(sys,"frozen",False):
        raise RuntimeError("This is a Windows CI fixture, not a production worker")
    p=argparse.ArgumentParser()
    p.add_argument("--godot-root",type=Path,required=True)
    p.add_argument("--godot-session",required=True)
    p.add_argument("--parent-pid",type=int,required=True)
    p.add_argument("--diagnostic-file",type=Path)
    args=p.parse_args()
    engine=Path(sys.executable).resolve().parent
    run_godot(args.godot_root,engine,args.godot_session,args.parent_pid,
              Deterministic,lambda *args:None,monitor_game_lifetime,
              checkpoint=lambda code:write_startup_code(args.diagnostic_file,code))
if __name__=="__main__":
    main()
