"""Compile the genuine R17 IL2CPP adapter, without rebuilding previous profiles."""
import os,sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path("tools").resolve()))
from build_unity_ra10_il2cpp import compile_il2cpp
from pinned_github import prefetch_github

def main():
    out=Path(os.environ["RUNNER_TEMP"])/"unity-r17"
    out.mkdir()
    prefetch_github()
    pin=compile_il2cpp(out)
    assert pin["ID"]=="ra08-il2cpp-x64-r17"
    archive=out/"archives"/(pin["ID"]+".zip")
    evidence=out/"experimental-builds"/(pin["ID"]+".json")
    assert hashlib.file_digest(archive.open("rb"),"sha256").hexdigest()==pin["ArchiveSHA256"]
    assert hashlib.file_digest(evidence.open("rb"),"sha256").hexdigest()==pin["BuildEvidenceSHA256"]
    (out/"pin.json").write_text(json.dumps(pin,separators=(",",":")),encoding="utf8")
    print("UNITY_417_GENUINE_IL2CPP_BUILT_NOT_GAME_CERTIFIED",flush=True)
if __name__=="__main__":main()
