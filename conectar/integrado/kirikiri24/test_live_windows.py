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
if __name__=='__main__':run()
