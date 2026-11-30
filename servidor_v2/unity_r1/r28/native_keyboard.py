"""QA-only foreground SendInput for the pinned Unity Input System fixture.

The former keybd_event(vk, 0, ...) did not provide a physical scan code.
Use the documented Win32 INPUT ABI, check accepted events and key state.
OS acceptance is not proof of a Unity action; native visual checks follow.
No DLL injection, virtual driver, process memory or change to game code.
"""
import ctypes as c
import os
import time

KEYS={0x1B:0x01,0x09:0x0F}
MODES=("scan","virtual-with-scan")
SOURCE_PROOF={
    "input_actions_blob":"b1b4a977c4429fbc6537fa9eb558653d2e1d6660",
    "input_reader_blob":"286a1758e8375e00dc79675d191d496926ca51de",
    "project_settings_blob":"ac471f4cabf798eb904e5c93bb68b1b1e064180a",
}

class MOUSEINPUT(c.Structure):
    _fields_=[("dx",c.c_int32),("dy",c.c_int32),("mouseData",c.c_uint32),
              ("dwFlags",c.c_uint32),("time",c.c_uint32),("dwExtraInfo",c.c_size_t)]

class KEYBDINPUT(c.Structure):
    _fields_=[("wVk",c.c_uint16),("wScan",c.c_uint16),("dwFlags",c.c_uint32),
              ("time",c.c_uint32),("dwExtraInfo",c.c_size_t)]

class HARDWAREINPUT(c.Structure):
    _fields_=[("uMsg",c.c_uint32),("wParamL",c.c_uint16),("wParamH",c.c_uint16)]

class UNION(c.Union):
    _fields_=[("mi",MOUSEINPUT),("ki",KEYBDINPUT),("hi",HARDWAREINPUT)]

class INPUT(c.Structure):
    _fields_=[("type",c.c_uint32),("value",UNION)]

def packet(vk,scan,mode,up=False):
    if vk not in KEYS or scan!=KEYS[vk] or mode not in MODES:
        raise ValueError("unapproved-native-key")
    item=INPUT()
    item.type=1
    item.value.ki=KEYBDINPUT(0 if mode=="scan" else vk,scan,
                            (8 if mode=="scan" else 0)|(2 if up else 0),0,0)
    return item

class Keyboard:
    def __init__(self,desktop,api=None):
        self.desktop=desktop
        if api is None:
            if os.name!="nt":
                raise RuntimeError("native-keyboard-windows-only")
            self.u=c.WinDLL("user32",use_last_error=True)
            self.u.SendInput.argtypes=[c.c_uint,c.POINTER(INPUT),c.c_int]
            self.u.SendInput.restype=c.c_uint
            self.u.MapVirtualKeyW.argtypes=[c.c_uint,c.c_uint]
            self.u.MapVirtualKeyW.restype=c.c_uint
            self.u.GetAsyncKeyState.argtypes=[c.c_int]
            self.u.GetAsyncKeyState.restype=c.c_int16
            self.map=lambda vk:self.u.MapVirtualKeyW(vk,0)
            self.down=lambda vk:bool(self.u.GetAsyncKeyState(vk)&0x8000)
            self.send=self._send
        else:
            self.map,self.down,self.send=api.map,api.down,api.send
        if c.sizeof(INPUT)!=(40 if c.sizeof(c.c_void_p)==8 else 28):
            raise RuntimeError("native-input-abi")

    def _send(self,item):
        c.set_last_error(0)
        sent=int(self.u.SendInput(1,c.byref(item),c.sizeof(INPUT)))
        if sent!=1:
            raise RuntimeError("sendinput-rejected:"+str(c.get_last_error()))
        return sent

    def press(self,hwnd,vk,mode="scan",hold=.24):
        if vk not in KEYS or mode not in MODES or not .10<=hold<=.45:
            raise ValueError("unapproved-native-key")
        self.desktop.require(hwnd)
        scan=int(self.map(vk))
        down=packet(vk,scan,mode)
        up=packet(vk,scan,mode,True)
        if self.down(vk):
            raise RuntimeError("native-key-already-down")
        start=time.monotonic()
        inserted=self.send(down)
        if inserted!=1:
            raise RuntimeError("native-keydown-not-accepted")
        observed=False
        try:
            while time.monotonic()-start<hold:
                self.desktop.require(hwnd)
                observed=observed or self.down(vk)
                time.sleep(.025)
        finally:
            # Always release our own inserted key, even on a focus loss.
            released=self.send(up)
        end=time.monotonic()+.40
        while self.down(vk) and time.monotonic()<end:
            time.sleep(.025)
        self.desktop.require(hwnd)
        if released!=1 or self.down(vk) or not observed:
            raise RuntimeError("native-key-state-unproven")
        return {"key":"Escape" if vk==0x1B else "Tab","mode":mode,
                "scan_code":scan,"down_accepted":inserted,"up_accepted":released,
                "down_observed":observed,"released":True,
                "hold_seconds":round(hold,3),"game_action_proven":False}
