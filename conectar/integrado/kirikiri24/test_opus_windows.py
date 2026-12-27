"""Exercise the real local worker, Windows OCR and both display owners.
Uses only an original synthetic window and the verified translator payload.
"""
import os,sys,time,tempfile,json,zipfile,shutil,subprocess,faulthandler
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
sys.path.append(str(Path(__file__).resolve().parent.parent/'unreal22'))
from launch import LiveWork,verify_worker
from translate import Work
from visual import Visual
from hud import HUD,ancestor,foreground,U,visible
from winlaunch import reset_dll_directory,fg_pid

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

def fixture(side):
    root=tk.Tk();root.title('Neutral test');root.geometry('800x450+40+40')
    cv=tk.Canvas(root,bg='#232329',borderwidth=0,highlightthickness=0)
    cv.pack(fill='both',expand=True)
    def label(x,y,txt):
        return cv.create_text(x,y,text=txt,font=('Segoe UI',-21),fill='#ffffde',anchor='nw')
    label(90,120,'A sign beside the road')
    label(340,202,'X')
    label(95,323,'???')
    first=label(95,352,'The garden is open and the path is clear')
    second=label(90,383,'until sunset.')
    root.update();root.lift();root.focus_force();root.update()
    hwnd=ancestor(root.winfo_id(),2)
    U.SetForegroundWindow(hwnd);root.update()
    def monitor():
        if (side/'finish').exists():root.destroy();return
        if (side/'next').exists():
            cv.itemconfigure(first,text='The blue house is near the river.')
            cv.itemconfigure(second,text='')
            (side/'next').unlink()
        root.after(50,monitor)
    (side/'window').write_text(str(hwnd),'ascii')
    root.after(50,monitor)
    root.after(100000,root.destroy)
    root.mainloop()

def exercise(side,pid,worker):
    tracker=SimpleNamespace(pid=pid,live={pid})
    for _ in range(200):
        if (side/'window').is_file() and fg_pid()==pid:break
        time.sleep(.05)
    hwnd=int((side/'window').read_text('ascii'))
    assert foreground()==hwnd, 'NEUTRAL_FOREGROUND'
    print('KIRIKIRI_NEUTRAL_WINDOW_READY',flush=True)
    live=LiveWork();hud=HUD();v=Visual(tracker,live,hud)
    try:
        live.attach(Work(side,worker))
        def pump():
            hud.tick(pid,'Ready');v.tick();time.sleep(.03)
        def wait_for(check,timeout):
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                pump()
                if check():return
            raise AssertionError((v.diagnostics(),hud.diagnostics(),live.count()))
        wait_for(lambda:v.dialogue_visible and v.confirmed>=1 and hud.shown,45)
        assert v.last_method=='GDI' and v.layer.caption.paints>0, v.diagnostics()
        assert not visible(v.layer.hwnd), 'UNNECESSARY_FULLSCREEN_WINDOW'
        assert visible(hud.handle) and visible(v.layer.caption.handle) and foreground()==hwnd
        assert len(v.render_key[1])==1
        role,region,translated=v.render_key[1][0]
        assert role=='dialogue' and 'garden' in region[0].lower() and 'sunset' in region[0].lower(),region
        assert 'jard' in translated.casefold(),translated
        start=time.monotonic()
        while time.monotonic()-start<1.8:
            pump()
            assert v.dialogue_visible and hud.shown and visible(v.layer.caption.handle),v.diagnostics()
        assert v.dialogue_total==1 and live.count()['indexed']==1
        print('KIRIKIRI_REAL_WINDOWS_OCR_OPUS_STABLE_HUD_OK',v.dialogue_total,v.echoes,flush=True)
        print('KIRIKIRI_REAL_DESKTOP_GLYPHS_VERIFIED',v.confirmed,v.last_method,flush=True)
        (side/'next').touch()
        wait_for(lambda:v.dialogue_visible and v.confirmed>=2 and v.dialogue_total>=2,15)
        assert 'casa' in v.render_key[1][0][2].casefold(),v.diagnostics()
        # Inject a handshake marker, not a game. A late OCR result must
        # disappear on handover, even if the text is still visible.
        (side/'bridge.ok').touch()
        v.session=SimpleNamespace(path=side)
        wait_for(lambda:v.native and not v.dialogue_visible,2)
        assert not visible(v.layer.hwnd) and not visible(v.layer.caption.handle) and hud.shown
        print('KIRIKIRI_REAL_OPUS_SECOND_MESSAGE_AND_NATIVE_HANDOVER_OK',flush=True)
    finally:
        v.close();hud.close();live.close()

if __name__=='__main__':
    if len(sys.argv)>1:
        fixture(Path(sys.argv[1]))
    else:
        faulthandler.dump_traceback_later(98,exit=True)
        reset_dll_directory()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            side=Path(d)
            worker=prepare(side)
            print('KIRIKIRI_OPUS_CHECKED',flush=True)
            proc=subprocess.Popen([sys.executable,__file__,str(side)])
            try:exercise(side,proc.pid,worker)
            finally:
                (side/'finish').touch()
                proc.wait(timeout=8)
        faulthandler.cancel_dump_traceback_later()
