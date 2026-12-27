"""A short, independent launch-progress window; closes before game creation."""
import math
class StartupWindow:
    def __init__(self):
        self.root=None
        try:
            import tkinter as tk
            self.root=tk.Tk()
            w=self.root
            w.title('IA Traductora | GUST ENGINE')
            w.configure(bg='#21182e')
            w.resizable(False,False)
            w.protocol('WM_DELETE_WINDOW',lambda:None)
            w.attributes('-topmost',True)
            x=max(0,(w.winfo_screenwidth()-420)//2);y=max(0,(w.winfo_screenheight()-155)//2)
            w.geometry(f'420x155+{x}+{y}')
            tk.Label(w,text='Preparando textos iniciales',bg='#21182e',fg='#f0e8f8',font=('Segoe UI',14,'bold')).pack(pady=(13,3))
            self.label=tk.Label(w,text='15 segundos',bg='#21182e',fg='#ddd0ef',font=('Segoe UI',12));self.label.pack()
            self.bar=tk.Canvas(w,bg='#39274b',height=7,width=370,highlightthickness=0);self.bar.pack(pady=8)
            self.fill=self.bar.create_rectangle(0,0,0,8,fill='#ac72eb',outline='')
            self.detail=tk.Label(w,text='OPUS · preparando',bg='#21182e',fg='#ddd0ef',font=('Segoe UI',10));self.detail.pack()
            w.update()
        except Exception:self.close()
    def update(self,remaining,p):
        if self.root is None:return
        try:
            self.label.configure(text=f'{math.ceil(remaining)} segundos')
            self.bar.coords(self.fill,0,0,min(370,max(0,370*(15-remaining)/15)),8)
            self.detail.configure(text=f'Inicio: {p.get("opening_ready",0)}/{p.get("opening_rows",0)} · traducciones: {p.get("stats",{}).get("translated",0)}')
            self.root.update()
        except Exception:self.close()
    def close(self):
        if self.root is not None:
            try:self.root.destroy()
            except Exception:pass
        self.root=None
