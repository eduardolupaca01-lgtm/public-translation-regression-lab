"""Windows GUI probe with neutral data. No desktop or external applications."""
import time,os,sys,subprocess,tempfile
from pathlib import Path
from session import Game,frame,game_window
from PIL import Image
import io
import win32gui
def probe(exe):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        os.environ['LOCALAPPDATA']=d
        local=root/'ConectarPiloto';local.mkdir()
        g=Game(None,local,b'a'*32,lambda msg:True)
        p=subprocess.Popen([str(exe),'--demo'])
        g.proc=p
        try:
            for x in range(80):
                time.sleep(.25)
                if p.poll() is not None:raise RuntimeError('demo closed')
                try:
                    hwnd=game_window(p.pid,'Conectar · Práctica')
                    break
                except ValueError:continue
            else:raise RuntimeError('no demo window')
            time.sleep(1)
            im=Image.open(io.BytesIO(frame(hwnd,p.pid)))
            assert im.width>300 and sum(hi-lo for lo,hi in im.getextrema())>10
            print('DEMO_FRAME_OK',im.size)
            try:g.export()
            except ValueError:pass
            else:raise RuntimeError('backup while running')
            g.handle('close',{})
            assert p.wait(timeout=15)==0
            blob=g.export()
            g.restore(blob)
            print('DEMO_CLOSE_RESTORE_OK')
        finally:
            if p.poll() is None:p.terminate()
if __name__=='__main__':probe(Path(sys.argv[1]).resolve())
