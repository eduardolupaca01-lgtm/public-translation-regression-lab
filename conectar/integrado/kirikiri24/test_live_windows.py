"""Neutral Windows regression: actual layered output, focus and persistent OCR."""
import ctypes as C,os,time,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from visual import OCR,render,region_lines,group_lines,signature,same,scale_rows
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
                # Small bitmap buttons rendered on one horizontal line; OCR
                # words are split and each translation stays inside its box.
                buttons=Image.new('RGB',(520,100),'#202020');d=ImageDraw.Draw(buttons)
                small=ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'segoeui.ttf'),19)
                for x,label in [(15,'SAVE'),(105,'LOAD'),(195,'CONFIG'),(325,'SKIP')]:d.text((x,35),label,font=small,fill='white')
                p2=p.with_name("menu.png");buttons.resize((1040,200),Image.Resampling.LANCZOS).save(p2)
                result=ocr.read(p2);lines=region_lines(scale_rows(result['lines'],2,2),520,100)
                assert {v[0].upper() for v in lines}>={'SAVE','LOAD','CONFIG','SKIP'},lines
                patch,n,nofit,rects=render(buttons,group_lines(lines),lambda _:None)
                assert n>=4 and nofit==0,(n,nofit,lines)
                assert all(not (a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]) for i,a in enumerate(rects) for b in rects[i+1:])
                print('KIRIKIRI_REAL_OCR_BITMAP_MENU_FOUR_SEPARATE_LABELS_OK',flush=True)
                from visual import ui_label,bounds
                from screen24 import read_controls,read_message
                graphic=Image.new('RGB',(1600,900),'#655340');draw=ImageDraw.Draw(graphic)
                italic=ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'segoeuii.ttf'),44)
                for yy,label in [(245,'Keep going'),(445,'Go back')]:
                    draw.rounded_rectangle((430,yy-16,1170,yy+80),radius=10,fill='#1b1921')
                    draw.text((600,yy),label,font=italic,fill='white',stroke_width=1,stroke_fill='black')
                known=lambda s:False
                focused=read_controls(ocr,graphic,p.parent,known,[])
                assert len(focused)>=2,focused
                values=[bounds(g)[0].lower() for g in focused]
                assert any('keep going' in v for v in values) and any('go back' in v for v in values),values
                _,n,_,rects=render(graphic,focused,lambda _:None)
                assert n>=2
                print('KIRIKIRI_REAL_FILTERED_ITALIC_OPTIONS_OK',n,flush=True)
                scene=Image.new('RGB',(1280,720),'#18242a');draw=ImageDraw.Draw(scene)
                draw.text((75,230),'A sign beside the road',font=f,fill='white')
                draw.text((120,540),'???',font=f,fill='white')
                draw.text((140,574),'The garden is open and the path is clear',font=f,fill='#ffffcd')
                draw.text((128,618),'until sunset.',font=f,fill='#ffffcd')
                draw.text((1140,574),'SAVE',font=small,fill='white')
                draw.text((1140,616),'LOAD',font=small,fill='white')
                block,_=read_message(ocr,scene,p.parent,known)
                msg=bounds(block)[0].lower() if block else ''
                assert 'garden' in msg and 'sunset' in msg and 'save' not in msg and 'sign' not in msg,msg
                patch,n,fail,areas=render(scene,[block],lambda s:'El jardín está abierto y el camino está despejado hasta el atardecer.')
                assert n==1 and fail==0 and areas[0][1]>550 and areas[0][2]<1100,areas
                print('KIRIKIRI_REAL_OCR_DIALOGUE_BAND_TWO_ROWS_OK',n,flush=True)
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
    finally:layer.close();root.destroy()
if __name__=='__main__':run()
