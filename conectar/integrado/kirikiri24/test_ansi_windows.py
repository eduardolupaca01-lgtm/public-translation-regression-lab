"""Exercise actual ANSI APIs and the hard-link fallback with neutral bytes."""
import ctypes,hashlib,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from winlaunch import compatible_path,spawn_game,same_file
def main():
    with tempfile.TemporaryDirectory(prefix='ia-ansi-') as d:
        root=Path(d);p=root/'ゲーム日本語.exe';shutil.copy2(sys.argv[1],p);before=hashlib.sha256(p.read_bytes()).hexdigest()
        plan=compatible_path(p,legacy=True,acp=1252,shortfn=lambda _:None)
        assert plan.mode=='ansi-hardlink' and plan.owned and same_file(plan.actual,p)
        try:
            proc=spawn_game(p,(),plan.actual)
            assert proc.wait(timeout=10)==0
            value=(root/'ansi-started.txt').read_bytes()
            assert b'IA_Kiri_' in value and b'?' not in value
            assert hashlib.sha256(p.read_bytes()).hexdigest()==before
        finally:plan.cleanup()
        assert p.exists() and not plan.actual.exists()
        print('KIRIKIRI_REAL_WIN32_ANSI_PATH_SAME_FILE_OK',flush=True)
if __name__=='__main__':main()
