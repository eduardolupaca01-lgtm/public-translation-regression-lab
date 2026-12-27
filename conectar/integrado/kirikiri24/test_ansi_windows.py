"""Exercise actual ANSI APIs and the hard-link fallback with neutral bytes."""
import ctypes,hashlib,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
from winlaunch import compatible_path,spawn_game,same_file,game_running
def confirm_running(exe,pid):
    deadline=time.monotonic()+1.8
    while time.monotonic()<deadline:
        if game_running(exe)==pid:return
        time.sleep(.04)
    raise AssertionError('RUNNING_GAME_NOT_DETECTED')

def main():
    with tempfile.TemporaryDirectory(prefix='ia-ansi-') as d:
        root=Path(d);p=root/'ゲーム日本語.exe';shutil.copy2(sys.argv[1],p);before=hashlib.sha256(p.read_bytes()).hexdigest()
        plan=compatible_path(p,legacy=True,acp=1252,shortfn=lambda _:None)
        assert plan.mode=='ansi-hardlink' and plan.owned and same_file(plan.actual,p)
        try:
            proc=spawn_game(p,(),plan.actual)
            confirm_running(p,proc.pid)
            assert proc.wait(timeout=10)==0
            value=(root/'ansi-started.txt').read_bytes()
            assert b'IA_Kiri_' in value and b'?' not in value
            assert hashlib.sha256(p.read_bytes()).hexdigest()==before
        finally:plan.cleanup()
        assert p.exists() and not plan.actual.exists()
        print('KIRIKIRI_REAL_WIN32_ANSI_PATH_SAME_FILE_OK',flush=True)
        copy=root/'second';copy.mkdir()
        original=root/'Latin Game.exe';shutil.copy2(p,original)
        clone=copy/original.name;shutil.copy2(original,clone)
        for folder in (root,copy):(folder/'data.xp3').write_bytes(b'neutral')
        proc=spawn_game(original)
        confirm_running(clone,proc.pid)
        (copy/'data.xp3').write_bytes(b'another title')
        assert not game_running(clone)
        assert proc.wait(timeout=10)==0
        print('KIRIKIRI_REAL_DUPLICATE_COPY_GUARD_OK',flush=True)
if __name__=='__main__':main()
