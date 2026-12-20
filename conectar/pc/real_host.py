"""Windows integration with the approved host and a synthetic tag fixture."""
import os,time,json
from pathlib import Path
from session import Game,game_window
from core import un64
from PIL import Image
import io
def main():
    d=Path(os.environ['CN_DATA'])
    g=Game(d/'TYRANO IA.exe',d,os.urandom(32),lambda *_:True)
    print('REGISTERED_TYRANO_V4',flush=True)
    g.start()
    live=g.rpg/'tyrano-live-v1.json'
    end=time.time()+140
    last={}
    while time.time()<end:
        time.sleep(1)
        if not live.is_file():continue
        try:last=json.loads(live.read_bytes().decode('utf-8-sig'))
        except (OSError,ValueError):continue
        if last.get('state')=='error':break
        if last.get('dialogs',0)>0 and last.get('choices',0)>0:break
    print('HOST', {k:last.get(k) for k in ('state','code','hooks','catalog','ready','dialogs','choices','failures')},flush=True)
    assert last.get('dialogs',0)>0 and last.get('choices',0)>0
    p=g.current()
    def snapshot():
        r=g.handle('frame',{})
        im=Image.open(io.BytesIO(un64(r['jpeg'])))
        print('WINDOW',im.size,im.getextrema(),flush=True)
        return im
    im=snapshot()
    assert sum(hi-lo for lo,hi in im.getextrema())>20
    g.release()
    g.start()
    assert p and p==g.current()
    print('REJOIN_SAME_CHILD_OK',flush=True)
    g.handle('close',{})
    g.proc.wait(timeout=45)
    time.sleep(3)
    print('PROFILE_FOUND',g.folder.is_dir(),flush=True)
    b=g.export()
    g.restore(b)
    print('RECOVERY_OK',len(b),flush=True)
if __name__=='__main__':main()
