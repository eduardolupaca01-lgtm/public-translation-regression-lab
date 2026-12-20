"""Comprobar los controles del exe final, sin abrir ningún juego del usuario."""
import os,time,subprocess,ctypes
from pathlib import Path
import win32gui as gui,win32process
import win32con
exe=Path(os.environ['RUNNER_TEMP'])/'Servidor.exe'
proc=subprocess.Popen([str(exe)])
def texto(h):
    buf=ctypes.create_unicode_buffer(600)
    ctypes.windll.user32.SendMessageW(h,13,600,buf)
    return buf.value
try:
    for _ in range(300):
        h=gui.FindWindow('SERVIDOR_INDEPENDIENTE_RPG_V2',None)
        if h and gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1]==proc.pid:break
        time.sleep(.1)
    else:raise RuntimeError("SERVIDOR_NO_VISIBLE")
    children=[]
    gui.EnumChildWindows(h,lambda w,p:children.append(w) or True,None)
    def ver():
        return [texto(c) for c in children if gui.IsWindowVisible(c)]
    for id in [*range(300,308),*range(309,321),317,318,319,320]:
        b=gui.GetDlgItem(h,id)
        assert b and gui.IsWindowEnabled(b) and gui.IsWindowVisible(b),id
        gui.SendMessage(b,0x00f5,0,0)
        if id>=317:
            label=['NEXAS','WOLF RPG','RPG BAKIN','JAVASCRIPT'][id-317]
            assert label in ver() and 'INSTALAR IA TRADUCTORA' in ver() and 'Estado / Diagnóstico' in ver(),label
            assert not gui.IsWindowEnabled(gui.GetDlgItem(h,187)),label
    print('MENU_20_OK · sin juego seleccionado no se activa Instalar')
finally:
    if proc.poll() is None:proc.terminate()
    proc.wait(timeout=10)
