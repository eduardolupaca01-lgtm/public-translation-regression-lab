"""Open final server and exercise 21 real controls, including the new page."""
import ctypes,os,subprocess,time
from pathlib import Path
import win32gui as gui,win32process
exe=Path(os.environ["RUNNER_TEMP"])/"Servidor.exe"
proc=subprocess.Popen([str(exe)])
def text(h):
    b=ctypes.create_unicode_buffer(2000)
    ctypes.windll.user32.SendMessageW(h,13,len(b),b)
    return b.value
try:
    for _ in range(300):
        h=gui.FindWindow("SERVIDOR_INDEPENDIENTE_RPG_V2",None)
        if h and gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1]==proc.pid:break
        time.sleep(.1)
    else:raise RuntimeError("CHIME21_SERVER_NO_WINDOW")
    ids=[*range(300,308),*range(309,331)]
    buttons=[gui.GetDlgItem(h,i) for i in ids]
    assert len(buttons)==30 and len(set(buttons))==30 and all(buttons)
    rects=[gui.GetWindowRect(b) for b in buttons]
    assert len(set(x[0] for x in rects))==3
    for i,a in enumerate(rects):
        for b in rects[i+1:]:
            assert a[2]<=b[0] or b[2]<=a[0] or a[3]<=b[1] or b[3]<=a[1],(a,b)
    children=[]
    gui.EnumChildWindows(h,lambda w,p:children.append(w) or True,None)
    def visible():return [text(c) for c in children if gui.IsWindowVisible(c)]
    for i,b in zip(ids,buttons):
        assert gui.IsWindowEnabled(b) and gui.IsWindowVisible(b),i
        gui.SendMessage(b,0x00f5,0,0)
        if i>=317:
            label=["NEXAS","WOLF RPG","RPG BAKIN","JAVASCRIPT","CHIME CFSI","UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE","ANIM","CONSTRUCT","DXLIB","GSWIN"][i-317]
            assert label in visible() and "INSTALAR IA TRADUCTORA" in visible() and "Estado / Diagnóstico" in visible(),label
            assert not gui.IsWindowEnabled(gui.GetDlgItem(h,187)),label
            if i==320:assert any("YOFU V1" in t for t in visible()),visible()
            if i==321:assert any("Chime IA.exe" in t for t in visible()),visible()
            if i==322:assert any("Unreal IA.exe" in t for t in visible()),visible()
            if i==323:assert any("Lancarse IA.exe" in t for t in visible()),visible()
            if i==324:assert any("KiriKiri IA.exe" in t for t in visible()),visible()
            if i==325:assert any("Game Maker IA.exe" in t for t in visible()),visible()
            if i==326:assert any("Gust Engine IA.exe" in t for t in visible()),visible()
            if i==327:assert any("Anim IA.exe" in t for t in visible()),visible()
            if i==328:assert any("Construct IA.exe" in t for t in visible()),visible()
            if i==329:assert any("DxLib IA.exe" in t for t in visible()),visible()
            if i==330:assert any("GsWin IA.exe" in t for t in visible()),visible()
    assert rects[-1][0]==sorted(set(r[0] for r in rects))[2] and rects[-1][1]==rects[-2][1]
    print("MENU_30_WIN32_3_COLUMNAS_OK")
finally:
    if proc.poll() is None:proc.terminate()
    proc.wait(timeout=10)




