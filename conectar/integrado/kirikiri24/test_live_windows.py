"""Neutral Windows regression: actual layered output, focus and persistent OCR."""
import ctypes as C,os,time,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from visual import OCR,render,region_lines,group_lines,signature,same
from layered import Layer
from winlaunch import clean_environment,reset_dll_directory,fg_pid

def run():
    import tkinter as tk
    from hud import U,ancestor,foreground,visible
    root=tk.Tk();root.title('IA neutral window');root.geometry('680x300+40+40')
    label=tk.Label(root,text='Explore the garden',font=('Segoe UI',28));label.pack(pady=30)
    root.update();root.lift();root.focus_force();root.update()
    hwnd=ancestor(root.winfo_id(),2)
    U.SetForegroundWindow(hwnd);root.update();time.sleep(.25)
    before=foreground()
    layer=Layer()
    try:
        assert before==hwnd,('TEST_FOREGROUND',before,hwnd)
        im=Image.new('RGB',(640,150),'#202020')
        f=ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'segoeui.ttf'),32)
        ImageDraw.Draw(im).text((20,40),'Explore the garden',font=f,fill='white')
        groups=[[('Explore the garden',20,40,310,40)]]
        out,n,fail,_=render(im,groups,lambda s:'Explorar el jardin')
        assert n==1 and fail==0 and out.getpixel((0,0))==(0,0,0,0)
        assert layer.paint(out,(50,70,690,220))
        assert foreground()==before and visible(layer.hwnd),'LAYER_FOCUS_OR_VISIBILITY'
        layer.hide();assert not visible(layer.hwnd) and foreground()==before
        print('KIRIKIRI_LAYERED_WIN32_NO_FOCUS_STEAL_OK',n,flush=True)
        # Verify both images are recognized by the same process.
        reset_dll_directory();ocr=OCR('en-US')
        try:
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/'neutral.png';im.save(p)
                a=ocr.read(p);pid=ocr.proc.pid;b=ocr.read(p)
                assert pid==ocr.proc.pid
                assert all(any('garden' in l['text'].lower() for l in r['lines']) for r in (a,b))
                print('KIRIKIRI_PERSISTENT_OCR_TWO_FRAMES_OK',flush=True)
        finally:ocr.close()
    finally:layer.close();root.destroy()
if __name__=='__main__':run()
