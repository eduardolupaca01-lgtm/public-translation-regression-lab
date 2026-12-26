"""Try Windows OCR on a neutral generated label. OCR language packs may be unavailable on Server CI."""
import os,sys,tempfile,subprocess,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from visual import region_lines
def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'neutral.png'
        im=Image.new('RGB',(640,150),'white')
        font=ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/'segoeui.ttf'),40)
        ImageDraw.Draw(im).text((30,40),'Explore the garden',font=font,fill='black');im.save(p)
        src=Path(__file__).with_name('ocr.ps1')
        cmd=[str(Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'),'-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned','-File',str(src),'-Image',str(p),'-Language','en-US']
        try:r=subprocess.run(cmd,capture_output=True,timeout=25)
        except subprocess.TimeoutExpired:print('KIRIKIRI_OCR_WINDOWS_SMOKE_TIMEOUT');return
        if r.returncode:
            print('KIRIKIRI_OCR_WINDOWS_SMOKE_UNAVAILABLE',r.stderr.decode('utf-8','replace')[-750:]);return
        try:
            x=json.loads(r.stdout.decode('utf-8-sig'));lines=region_lines(x['lines'],640,150)
            ok=any('explore' in t.lower() and 'garden' in t.lower() for t,*_ in lines)
            print('KIRIKIRI_OCR_WINDOWS_SMOKE_OK' if ok else 'KIRIKIRI_OCR_WINDOWS_SMOKE_NO_MATCH',x.get('language',''))
        except Exception as e:print('KIRIKIRI_OCR_WINDOWS_SMOKE_INVALID',type(e).__name__)
if __name__=='__main__':main()
