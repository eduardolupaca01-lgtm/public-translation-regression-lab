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
    # Keep one Win32 badge attached during moves. Losing focus still hides
    # it immediately. Reassert Z-order without activation when the game draws.
    s=s.replace("            if not pid:return", """            if not pid:
                if self.shown:show(self.handle,0)
                self.shown=False;self.window=0;self.foreground_pid=0;self.last_position=None;return""")
    s=s.replace(mark, "            if not self.shown and time.monotonic()-self.stable_since<.12:")
    s=s.replace("if placement!=self.last_position or not self.shown:", """if placement!=self.last_position or not self.shown or time.monotonic()>=getattr(self,'raise_at',0):
                self.raise_at=time.monotonic()+.55
                moved=placement!=self.last_position or not self.shown""")
    s=s.replace("                self.last_text=None\n            text=", "                if moved:self.last_text=None\n            text=")
    dest.write_text(s,encoding='utf8')

if __name__=='__main__':build(Path('../lancarse23/hud.py'),Path('hud.py'))
