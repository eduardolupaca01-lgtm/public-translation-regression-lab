"""Adapt the project's Win32 badge at build time, without editing other engines."""
from pathlib import Path

def build(src,dest):
    s=src.read_text(encoding='utf8').replace('LANCARSE','KIRIKIRI').replace('Lancarse','Kirikiri')
    # Remain the foreground/geometry/F10 observer even while KAG draws.
    mark='            if time.monotonic()-self.stable_since<.65:'
    assert s.count(mark)==1
    s=s.replace(mark,'''            if time.monotonic()<getattr(self,"native_until",0):
                if self.shown:show(self.handle,0)
                self.shown=False;self.last_position=None;return
'''+mark)
    s=s.replace('return {"visible_win32":','return {"f10_count":self.f10_count,"expanded":self.expanded,"native":time.monotonic()<getattr(self,"native_until",0),"visible_win32":')
    dest.write_text(s,encoding='utf8')

if __name__=='__main__':build(Path('../lancarse23/hud.py'),Path('hud.py'))
