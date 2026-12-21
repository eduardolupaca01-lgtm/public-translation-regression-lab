"""Packaged Java worker, real child JVM window + F10 diagnostics."""
import hashlib,json,subprocess,sys,time
from pathlib import Path
import win32api,win32gui as gui,win32process
def demo(launcher):
    home=launcher.parent;jar=home/'NeutralJava.jar';game=home/'NeutralJava.exe'
    before=(hashlib.sha256(jar.read_bytes()).hexdigest(),hashlib.sha256(game.read_bytes()).hexdigest())
    side=home/'IA Traductora'/'.local'/'JavaScript';sha=before[1]
    def read(k):
        try:return json.loads((side/(k+'.json')).read_bytes())
        except (ValueError,OSError):return {}
    proc=subprocess.Popen([str(launcher)],cwd=home)
    def hwnd():
        h=gui.GetForegroundWindow()
        return h if h and gui.GetWindowText(h)=='JavaNativeSample' else 0
    def until(fn,n=45):
        for _ in range(n*10):
            if fn():return
            if proc.poll() is not None:break
            time.sleep(.1)
        raise AssertionError((proc.poll(),read('session'),read('worker'),read('live'),read('opus')))
    def f10():
        win32api.keybd_event(121,0,0,0);time.sleep(.18);win32api.keybd_event(121,0,2,0);time.sleep(.25)
    try:
        until(lambda:hwnd() and read('session').get('java_ready') and read('live').get('connected'),60)
        until(lambda:read('live').get('native_replacements',0)>=2 and read('live').get('native_choices',0)>=1 and read('worker').get('visible_dialogues',0)>=1 and read('worker').get('typing_applied',0)>=1 and read('worker').get('textra_applied',0)>=2)
        until(lambda:read('live').get('badge_visible') and read('session').get('window_ready'))
        f10();until(lambda:read('live').get('panel_visible') and not read('live').get('badge_visible'),8)
        assert hwnd()
        f10();until(lambda:read('live').get('f10')==2 and not read('live').get('panel_visible'),8)
        assert not any(gui.FindWindow('IA_Lectura_'+t,None) for t in ('Texto','Texto1','Texto2'))
        assert not (side/'juego').exists() and not read('session').get('private_copy')
        print('JAVA_PAQUETE_NATIVO_F10_Y_SIN_COPIA_OK',read('worker'),read('live'),flush=True)
    finally:
        h=hwnd()
        if h:gui.PostMessage(h,16,0,0)
        try:proc.wait(timeout=15)
        except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=5)
    assert read('session').get('state')=='exited'
    assert (hashlib.sha256(jar.read_bytes()).hexdigest(),hashlib.sha256(game.read_bytes()).hexdigest())==before
if __name__=='__main__':demo(Path(sys.argv[1]))


