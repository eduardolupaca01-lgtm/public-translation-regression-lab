"""Native window pixel/OCR validation, exclusively for the neutral Windows lab.
Never imported by the installer. The OCR model is a test-only dependency.
No screen recording, desktop capture archive, or game assets are exported.
"""
import hashlib
import re
import time


def normalized(value):
    return re.sub(r'[^A-Z0-9]', '', str(value).upper())


def text_present(rows, phrase, score=.65):
    needle=normalized(phrase)
    return any(needle in normalized(row[1]) and float(row[2])>=score
               for row in (rows or []) if len(row)==3)


class NativeWindowLab:
    def __init__(self):
        import numpy as np
        import win32gui,win32process,win32con,win32api
        from PIL import ImageGrab,Image
        from rapidocr_onnxruntime import RapidOCR
        self.np=np;self.gui=win32gui;self.proc=win32process;self.con=win32con;self.api=win32api
        self.grab=ImageGrab;self.Image=Image;self.ocr=RapidOCR()

    def window(self,process):
        windows=[]
        def check(hwnd,_):
            if not self.gui.IsWindowVisible(hwnd):return
            if self.proc.GetWindowThreadProcessId(hwnd)[1]!=process.pid:return
            x,y,w,h=self.gui.GetClientRect(hwnd)
            if w>=200 and h>=150:windows.append((w*h,hwnd))
        self.gui.EnumWindows(check,None)
        return max(windows,default=(0,0))[1]

    def frames(self,hwnd):
        # Only capture the exact window created by the laboratory. When
        # PrintWindow is blank for a DirectX surface, try the foreground
        # client rectangle, but never read an unrelated window.
        try:
            im=self.grab.grab(window=hwnd).convert('RGB')
            if im.width>=200 and im.height>=150:yield 'window',im
        except (OSError,ValueError):pass
        try:
            if self.gui.GetForegroundWindow()!=hwnd:
                self.gui.SetForegroundWindow(hwnd)
            if self.gui.GetForegroundWindow()!=hwnd:return
            x,y,w,h=self.gui.GetClientRect(hwnd)
            a=self.gui.ClientToScreen(hwnd,(x,y));b=self.gui.ClientToScreen(hwnd,(w,h))
            if b[0]>a[0] and b[1]>a[1]:
                im=self.grab.grab(bbox=(*a,*b),all_screens=True).convert('RGB')
                if self.gui.GetForegroundWindow()==hwnd:yield 'client',im
        except (OSError,ValueError, self.gui.error):pass

    def visible(self,process,wanted,unwanted='',timeout=25):
        deadline=time.monotonic()+timeout;attempts=0;matches=0;nonblank=0;old_visible=0;seen_window=False
        while process.poll() is None and time.monotonic()<deadline:
            try:hwnd=self.window(process)
            except (OSError,self.gui.error):hwnd=0
            if hwnd:
                seen_window=True
                for method,im in self.frames(hwnd):
                    attempts+=1
                    if max(b-a for a,b in im.getextrema())<15:continue
                    nonblank+=1
                    # WOLF 2.x often renders on 320x240/640x480 surfaces.
                    if im.width<1000:im=im.resize((im.width*2,im.height*2),self.Image.Resampling.LANCZOS)
                    arr=self.np.ascontiguousarray(self.np.asarray(im)[:,:,::-1])
                    rows,_=self.ocr(arr)
                    old=bool(unwanted and text_present(rows,unwanted))
                    if old:old_visible+=1
                    if text_present(rows,wanted) and not old:
                        matches+=1
                        print('WOLF_LEGACY_VISUAL_MATCH',method,normalized(wanted),
                              'frame_sha256',hashlib.sha256(im.tobytes()).hexdigest(),flush=True)
                        if matches>=2:return True
                        break
            time.sleep(.3)
        print('WOLF_LEGACY_VISUAL_UNCONFIRMED',normalized(wanted),'window',seen_window,
              'frames',attempts,'nonblank',nonblank,'matches',matches,'old_visible',old_visible,flush=True)
        return False

    def advance(self,process,key):
        # Input solely to the foreground window of the authored sandbox
        # process, never to the desktop or any other process.
        hwnd=self.window(process)
        if not hwnd or key not in (0x5a,0x0d,0x20):return False
        try:
            if self.gui.GetForegroundWindow()!=hwnd:self.gui.SetForegroundWindow(hwnd)
            if self.gui.GetForegroundWindow()!=hwnd:return False
            scan=self.api.MapVirtualKey(key,0)
            self.api.keybd_event(key,scan,0,0)
            time.sleep(.25)
            self.api.keybd_event(key,scan,self.con.KEYEVENTF_KEYUP,0)
            time.sleep(.15)
            return True
        except (OSError,self.gui.error):return False
