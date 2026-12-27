"""Use the pinned local OPUS worker with a native TJS test in Japanese locale."""
import os,sys,tempfile,json,zipfile,shutil,time
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent/'unreal22'))
from launch import LiveWork,InteractiveWork,verify_worker
from winlaunch import reset_dll_directory
from locale_compat import Locale
from test_parser_windows import run
def prepare(side):
    with zipfile.ZipFile(os.environ['CN_SERVER']) as z:
        files=json.loads(z.read('manifest.json'))['files']
        pins={n:h for n,h in files.items() if n=='siglus/IATraductoraSiglus.exe' or n.startswith(('models/opus_en_es/','models/opus_ja_es/'))}
        for n in pins:
            assert '..' not in n.split('/') and '\\' not in n and ':' not in n
            path=side/'engine'/(Path(n).name if n.startswith('siglus/') else n)
            path.parent.mkdir(exist_ok=True,parents=True)
            with z.open(n) as src,path.open('wb') as dst:shutil.copyfileobj(src,dst)
    return verify_worker(side,pins)

if __name__=='__main__':
    reset_dll_directory()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        side=Path(d)
        worker=prepare(side)
        live=LiveWork()
        locale=Locale(Path(os.environ['KIRIKIRI_LOCALE_ZIP']))
        try:
            live.attach(InteractiveWork(side,worker))
            assert not live.lookup_native('A quiet river.')
            # No preloaded game dialogue. Native fixture's actual lookahead
            # supplies only other lines; the first displayed line is cold.
            run(Path(os.environ['KIRIKIRI_TEST_EXE']),live,locale,archive=True)
            assert live.count()['new']>=3
            print('KIRI_NATIVE_OPUS_LOCALE_OK',live.count(),flush=True)
        finally:
            live.close()
            locale.close()
