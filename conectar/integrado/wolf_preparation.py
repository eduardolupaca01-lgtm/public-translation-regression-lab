"""Short-lived preparation status window; never shown over or inside the game."""
import threading
import win32api as api,win32gui as gui,win32con as wc,win32process
TITLE='Preparando WOLF RPG - IA Traductora'

def focus_preparation(pid):
    def visit(hwnd,_):
        try:
            if win32process.GetWindowThreadProcessId(hwnd)[1]==pid and gui.GetWindowText(hwnd)==TITLE:
                gui.ShowWindow(hwnd,wc.SW_RESTORE)
                try:gui.SetForegroundWindow(hwnd)
                except Exception:pass
        except Exception:pass
        return True
    try:gui.EnumWindows(visit,None)
    except Exception:pass

class PreparationWindow:
    def __init__(self,session):
        self.session=session;self.stop=threading.Event()
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def close(self):
        self.stop.set();self.thread.join(2)
    def run(self):
        hwnd=None
        if self.stop.wait(.7):return
        try:
            cls=gui.WNDCLASS();cls.hInstance=api.GetModuleHandle(None)
            cls.lpszClassName='IA_WOLF_Preparacion_v21'
            def proc(h,m,w,l):
                if m==wc.WM_CLOSE:gui.ShowWindow(h,wc.SW_HIDE);return 0
                if m==wc.WM_COMMAND and (w&0xffff)==1001:
                    self.session.preparation_early.set();return 0
                if m==wc.WM_COMMAND and (w&0xffff)==1002:
                    self.session.preparation_full.set();return 0
                return gui.DefWindowProc(h,m,w,l)
            cls.lpfnWndProc=proc;gui.RegisterClass(cls)
            width,height=475,210
            x=max(0,(api.GetSystemMetrics(0)-width)//2);y=max(0,(api.GetSystemMetrics(1)-height)//2)
            hwnd=gui.CreateWindow(cls.lpszClassName,TITLE,wc.WS_OVERLAPPED|wc.WS_CAPTION|wc.WS_SYSMENU|wc.WS_MINIMIZEBOX,
                                  x,y,width,height,0,0,cls.hInstance,None)
            label=gui.CreateWindow('STATIC','Preparando recursos...',wc.WS_CHILD|wc.WS_VISIBLE,
                                   16,12,width-45,106,hwnd,0,cls.hInstance,None)
            button=gui.CreateWindow('BUTTON','Jugar con lo preparado',wc.WS_CHILD|wc.WS_VISIBLE|wc.WS_DISABLED,
                                    16,120,205,32,hwnd,1001,cls.hInstance,None)
            full=gui.CreateWindow('BUTTON','Preparar todos los textos',wc.WS_CHILD|wc.WS_VISIBLE|wc.WS_DISABLED,
                                  236,120,208,32,hwnd,1002,cls.hInstance,None)
            # SS_LEFT and default GUI font constants differ between pywin32 builds.
            self.session.session['preparation_ui_ready']=True
            gui.ShowWindow(hwnd,wc.SW_SHOW);gui.UpdateWindow(hwnd)
            while not self.stop.is_set():
                gui.PumpWaitingMessages()
                w=self.session.worker;o=self.session.opus
                if w.get('state')=='archive_import':
                    msg='Leyendo el paquete en una copia privada.\r\nNo se modificará tu juego original.'
                elif w.get('indexed',0):
                    mode=w.get('startup_policy','auto')
                    gui.EnableWindow(button,not self.session.preparation_early.is_set())
                    gui.EnableWindow(full,mode!='full' and not self.session.preparation_early.is_set())
                    last='Priorizando guiones Evtext (hasta 20 s de traduccion).' if mode=='evtext' else 'Priorizando el inicio (hasta 15 segundos de traducción).' if mode=='opening' else 'Priorizando bases (hasta 15 s de traducción).' if mode=='static' else 'Preparando todos los textos; puedes jugar antes.' if mode=='full' else 'Abrirá con los textos preparados; los demás quedarán en memoria.' if mode in ('30s','manual-early','cached') or self.session.preparation_early.is_set() else 'Preparando recursos antes de abrir.'
                    msg=f"OPUS y memoria: {o.get('translated',0)+o.get('cached',0)} textos\r\nEn cola: {w.get('pending',0)} · sin resultado: {w.get('unresolved_keys',w.get('pending',0))}\r\n{last}\r\nNo pulses nuevamente el lanzador."
                else:msg='Comprobando la copia privada y leyendo los textos.\r\nNo pulses nuevamente el lanzador.'
                gui.SetWindowText(label,msg)
                self.stop.wait(.25)
        except Exception as e:self.session.session['preparation_ui_error']=type(e).__name__
        finally:
            if hwnd:
                try:gui.DestroyWindow(hwnd)
                except Exception:pass

