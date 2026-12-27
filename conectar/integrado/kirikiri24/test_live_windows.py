"""Check Windows OCR only on neutral menu textures."""
import os,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from visual import OCR,region_lines,scale_rows
from winlaunch import reset_dll_directory
def run():
    reset_dll_directory()
    f=ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'segoeui.ttf'),32)
    ocr=OCR('en-US')
    try:
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'neutral.png'
            buttons=Image.new('RGB',(520,100),'#202020');d=ImageDraw.Draw(buttons)
            small=ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'segoeui.ttf'),19)
            for x,label in [(15,'SAVE'),(105,'LOAD'),(195,'CONFIG'),(325,'SKIP')]:d.text((x,35),label,font=small,fill='white')
            p2=p.with_name("menu.png");buttons.resize((1040,200),Image.Resampling.LANCZOS).save(p2)
            result=ocr.read(p2);lines=region_lines(scale_rows(result['lines'],2,2),520,100)
            assert {v[0].upper() for v in lines}>={'SAVE','LOAD','CONFIG','SKIP'},lines
            from graphic24 import GraphicWorker
            detector=GraphicWorker.__new__(GraphicWorker)
            detector.path=p.parent/'IA Traductora'/'.local'/'native-v4'/'graphics'
            detector.path.mkdir(parents=True)
            strip=Image.new('RGBA',(1728,60),(20,20,20,255))
            dr=ImageDraw.Draw(strip)
            for i in range(3):dr.text((576*i+219,8),'Continue',font=f,fill='white')
            result=detector.detect(strip,ocr)
            assert result and result[2]=='Continuar', result
            print('KIRIKIRI_REAL_GRAPHIC_WORKER_OCR_3_STATES_OK',flush=True)
    finally:ocr.close()
def modal_badge():
    import ctypes as C,time,threading,tkinter as tk
    from ctypes import wintypes as w
    from hud import HUD,U,ancestor,foreground
    root=tk.Tk();root.title('Neutral game window');root.geometry('640x360+40+40')
    root.update();root.lift();root.focus_force();root.update()
    hwnd=ancestor(root.winfo_id(),2)
    U.SetForegroundWindow(hwnd);root.update()
    hud=HUD()
    def wait_for(pred,seconds=5):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            root.update()
            if pred():return True
            time.sleep(.025)
        return False
    thread=None
    dialog=0
    try:
        hud.tick(os.getpid(),"Nativo · prueba")
        assert wait_for(lambda:hud.shown),'HUD_BASELINE'
        # An owned, real Windows error box. The badge must be hidden throughout.
        box=U.MessageBoxW;box.argtypes=[w.HWND,w.LPCWSTR,w.LPCWSTR,w.UINT]
        thread=threading.Thread(target=lambda:box(hwnd,'Neutral storage error','Neutral modal fixture',0x10000|0x10),daemon=True)
        thread.start()
        find=U.FindWindowW;find.argtypes=[w.LPCWSTR,w.LPCWSTR];find.restype=w.HWND
        assert wait_for(lambda:bool(find('#32770','Neutral modal fixture'))),'DIALOG_MISSING'
        dialog=find('#32770','Neutral modal fixture')
        assert wait_for(lambda:foreground()==dialog and not hud.shown and hud.display_mode=='dialog'),'HUD_COVERS_DIALOG'
        print('KIRIKIRI_F10_HIDDEN_DURING_MODAL_DIALOG_OK',flush=True)
    finally:
        if dialog:
            post=U.PostMessageW;post.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
            post(dialog,0x10,0,0)
        if thread:wait_for(lambda:not thread.is_alive(),3)
        hud.close();root.destroy()
if __name__=='__main__':modal_badge();run()
