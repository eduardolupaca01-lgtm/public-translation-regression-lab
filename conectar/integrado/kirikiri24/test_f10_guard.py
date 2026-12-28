"""Exercise the generated keyboard event handler without sending real keystrokes."""
import ctypes as C
from types import SimpleNamespace
import hud
owner=123
hud.foreground=lambda:1
def pidof(handle,p):
    p._obj.value=owner
hud.pidof=pidof
hud.next_hook=lambda *args:77
state=SimpleNamespace(request=(123,''),f10_hook=1,f10_captured=False,expanded=False,f10_count=0,f10_error=0)
def key(v,msg):
    k=hud.IA24KEY();k.vkCode=v
    return hud.HUD.f10_event(state,0,msg,C.addressof(k))
assert key(0x41,0x100)==77
assert key(0x79,0x104)==1 and state.expanded and state.f10_count==1
assert key(0x79,0x104)==1 and state.f10_count==1
assert key(0x79,0x105)==1 and not state.f10_captured
owner=124
assert key(0x79,0x100)==77 and state.f10_count==1
owner=123
assert key(0x79,0x100)==1 and not state.expanded and state.f10_count==2
owner=124
assert key(0x79,0x101)==1 and not state.f10_captured
assert key(0x79,0x100)==77
print("KIRIKIRI_F10_FOREGROUND_ONLY_REPEAT_AND_KEYUP_OK")
