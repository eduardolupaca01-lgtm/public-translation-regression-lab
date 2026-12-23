"""Short-lived preparation status window; never shown over or inside the game."""
import threading,time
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
        if self.stop.wait(.1):return
        try:
            cls=gui.WNDCLASS();cls.hInstance=api.GetModuleHandle(None)
            cls.lpszClassName='IA_WOLF_Preparacion_v21_'+str(id(self))
            def proc(h,m,w,l):
                if m==wc.WM_CLOSE:gui.ShowWindow(h,wc.SW_HIDE);return 0
                return gui.DefWindowProc(h,m,w,l)
            cls.lpfnWndProc=proc;gui.RegisterClass(cls)
            width,height=540,190
            x=max(0,(api.GetSystemMetrics(0)-width)//2);y=max(0,(api.GetSystemMetrics(1)-height)//2)
            hwnd=gui.CreateWindow(cls.lpszClassName,TITLE,wc.WS_OVERLAPPED|wc.WS_CAPTION|wc.WS_SYSMENU|wc.WS_MINIMIZEBOX,
                                  x,y,width,height,0,0,cls.hInstance,None)
            label=gui.CreateWindow('STATIC','Preparando recursos...',wc.WS_CHILD|wc.WS_VISIBLE,
                                   16,12,width-45,126,hwnd,0,cls.hInstance,None)
            # SS_LEFT and default GUI font constants differ between pywin32 builds.
            self.session.session['preparation_ui_ready']=True
            gui.ShowWindow(hwnd,wc.SW_SHOW);gui.UpdateWindow(hwnd)
            while not self.stop.is_set():
                gui.PumpWaitingMessages()
                w=self.session.worker;o=self.session.opus
                elapsed=int(time.monotonic()-getattr(self.session,'t0',time.monotonic()))
                if self.session.session.get('state')=='finalizing':
                    msg='Guardando traducciones y preparando el próximo arranque.\r\nNo vuelvas a pulsar: se conservarán los cambios.\r\nSe está creando el diagnóstico sin archivos multimedia.'
                elif w.get('fast_ready_state')=='special_recovery':
                    msg='Restaurando recursos necesarios para esta copia.\r\nEsto es una recuperación excepcional, no una espera de OPUS.'
                elif w.get('fast_ready_state')=='reused' or w.get('state')=='launch_ready':
                    msg='Copia preparada. Abriendo el juego.\r\nLa traducción pendiente continuará en segundo plano.'
                elif w.get('state')=='archive_import':
                    msg='Restaurando paquete privado necesario.\r\nNo se modificará tu juego original.'
                else:
                    remaining=max(0,15-elapsed)
                    msg=f'Comprobando la copia preparada.\r\nArranque normal: máximo 15 segundos de preparación.\r\nRestante: {remaining} s. No se espera a traducir toda la cola.'
                gui.SetWindowText(label,msg+f"\r\nTiempo total: {elapsed} s")
                self.stop.wait(.25)
        except Exception as e:self.session.session['preparation_ui_error']=type(e).__name__
        finally:
            if hwnd:
                try:gui.DestroyWindow(hwnd)
                except Exception:pass


