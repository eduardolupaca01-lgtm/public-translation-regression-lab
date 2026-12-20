"""Prueba de integración del IA.exe final con una ventana ficticia y datos locales."""
import os,sys,time,subprocess,json,struct
from pathlib import Path
import win32gui as gui,win32process,win32api
from PIL import ImageGrab
from wolf_text import Catalog,valid
def check_index():
    def item(t):
        b=t.encode('utf-8')+b'\0'
        return struct.pack('<I',len(b))+b
    common=b'\0W\0\0OLUFC\0'+b'\xc9'
    msg=b'\x01e\0\0\0\0\x01'
    choice=b'\x02f\0\0\0\x12\0\0\0\0\x02'
    fixture=common+msg+item("Please open the door.")+b'\0'+choice+item("Continue")+item("Go back")+b'\0'+msg+item(r'Keep \V[3]')+b'\0'+msg+b'\xff'*4
    c=Catalog();c.add(fixture)
    assert c.stats["indexed"]==3 and c.stats["filtered"]==1 and c.lookup("Continue")[0]=='choice'
    assert c.lookup("Please open the door.")[0]=='dialogue'
    assert all(not valid(t) for t in ('if(x)','x = 1','call()','<tag>',r'\cself[1]','$player','%d','{name}','@1','x.js'))
    assert valid('Leo ( ... Time to go home...)')
    return fixture
def prepare():
    check_index()
    tool=Path(os.environ['SystemRoot'])/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
    exe=Path(os.environ['RUNNER_TEMP'])/'Consulta.exe'
    subprocess.run([str(tool),'/nologo','/target:winexe','/out:'+str(exe),'/r:System.Windows.Forms.dll','/r:System.Drawing.dll',str(Path(__file__).with_name('Consulta.cs'))],check=True)
    return str(exe)
def demo(launcher,slug):
    game=launcher.parent
    if slug=='WOLF':
        data=game/'Data'/'BasicData';data.mkdir(parents=True,exist_ok=True)
        (data/'CommonEvent.dat').write_bytes(check_index())
    side=game/'IA Traductora'/'.local'/slug
    proc=subprocess.Popen([str(launcher)],cwd=game)
    def read(name):
        try:return json.loads((side/(name+'.json')).read_bytes())
        except Exception:return {}
    def until(cond,n=30):
        for _ in range(n*10):
            if cond():return
            if proc.poll() is not None:break
            time.sleep(.1)
        raise AssertionError(['PLAZO',slug,proc.poll(),read('session'),read('live'),read('worker'),read('opus')])
    def mine():
        h=gui.GetForegroundWindow()
        return h and gui.GetWindowText(h)=='DialogSample' and win32process.GetWindowThreadProcessId(h)[1]==read('session').get('pid')
    def key(v):
        until(mine,4)
        win32api.keybd_event(v,0,0,0);time.sleep(.14);win32api.keybd_event(v,0,2,0)
    try:
        until(lambda:mine() and read('live').get('panel_visible'),55)
        key(121);until(lambda:read('live').get('f10_open'),5)
        until(lambda:read('live').get('overlay_visible') and read('live').get('shown'),40)
        for tag in ('Texto','F10'):
            hwnd=gui.FindWindow('IA_Lectura_'+tag,None)
            assert hwnd and gui.IsWindowVisible(hwnd) and mine()
            left,top,r,b=gui.GetWindowRect(hwnd)
            assert r-left>90 and b-top>20
            # Se cuentan únicamente los píxeles de la banda de la ventana sintética.
            pix=ImageGrab.grab((left,top,r,b),include_layered_windows=True)
            ink=sum(1 for red,g,blue in pix.getdata() if red<55 and g<65 and blue<100)
            white=sum(1 for red,g,blue in pix.getdata() if min(red,g,blue)>175)
            print('CAPA',slug,tag,r-left,b-top,ink,white,flush=True)
            assert ink>pix.width*pix.height//3 and white>30,tag
        key(121);until(lambda:read('live').get('f10')==2 and not read('live').get('f10_open'),5)
        key(120);until(lambda:read('live').get('f9')==1 and not read('live').get('overlay_visible'),5)
        key(120);until(lambda:read('live').get('f9')==2 and read('live').get('overlay_visible'),5)
        if slug=='WOLF':assert read('worker').get('choices')==2 and read('worker').get('messages')==2
        print('F10_F9_DIBUJO_OK',slug,read('live'),flush=True)
    finally:
        if mine():gui.PostMessage(gui.GetForegroundWindow(),16,0,0)
        try:proc.wait(timeout=8)
        except subprocess.TimeoutExpired:proc.terminate()
    assert read('session')['state']=='exited' and read('opus')['translated']>0
if __name__=='__main__':demo(Path(sys.argv[1]),sys.argv[2])
