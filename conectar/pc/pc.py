"""Optional Windows companion. Closing the link never kills the game."""
import ctypes,ipaddress,os,queue,secrets,socket,subprocess,sys,threading,time
from pathlib import Path
import tkinter as tk
from tkinter import filedialog as fd, messagebox,ttk,simpledialog
from preview import fields,translate,BASE_SHA
import json,psutil,qrcode
from PIL import ImageTk
import win32crypt,win32gui,win32process
from core import Server,ordinary,small,digest,pack,require,sha
from entries import create,NAMES
from profiles import ENGINES,ENTRY,control_id,scan
from session import Game
from registered import Registered,route,target,registered_window

DARK='#081b34';PANEL='#202836';BUTTON='#18395d';BLUE='#0865d8';TEXT='#f2f7ff';MUTED='#b9cce2';AQUA='#67e4cf'
LOCAL=Path(os.environ['LOCALAPPDATA'])/'ConectarPiloto'
def key():
    LOCAL.mkdir(exist_ok=True)
    ordinary(LOCAL,True)
    f=LOCAL/'cuenta.dpapi'
    if not f.exists():
        with f.open('xb') as out:
            out.write(win32crypt.CryptProtectData(secrets.token_bytes(32),'Conectar',None,None,None,1))
    return win32crypt.CryptUnprotectData(small(f,8192),None,None,None,1)[1]

def label(box,text,size=11,color=TEXT,**kw):
    return tk.Label(box,text=text,font=('Segoe UI',size,'bold' if size>=14 else 'normal'),
                    fg=color,bg=box['bg'],anchor='w',justify='left',**kw)
def button(box,caption,fn,primary=False):
    return tk.Button(box,text=caption,command=fn,bg=BLUE if primary else BUTTON,
        fg=TEXT,relief='flat',bd=0,activebackground='#27578a',activeforeground='white',
        font=('Segoe UI',10,'bold'),padx=10,pady=10,cursor='hand2',disabledforeground='#8494a7')

def demo(win):
    win.title('Conectar · Práctica');win.geometry('760x460');win.configure(bg=DARK)
    slot=LOCAL/'practica'/'slot.json'
    step=json.loads(small(slot,2048))['step']
    label(win,'CONECTAR    /    PRÁCTICA LOCAL',12,AQUA).pack(pady=(40,0))
    state=label(win,'',30);state.pack(pady=30)
    note=label(win,'Avanza y guarda para probar la recuperación.',12,MUTED)
    note.pack()
    def advance(delta):
        nonlocal step
        step=max(0,min(999,step+delta));state.config(text='Paso '+str(step))
    def save():
        tmp=slot.with_name('progress-'+secrets.token_hex(5))
        with tmp.open('xb') as f:f.write(pack({'step':step}))
        os.replace(tmp,slot);note.config(text='Paso '+str(step)+' guardado en Windows')
    advance(0)
    controls=tk.Frame(win,bg=DARK);controls.pack(pady=25)
    for name,fn in [('Atrás',lambda:advance(-1)),('Avanzar',lambda:advance(1)),('Guardar',save),('Cerrar',win.destroy)]:
        button(controls,name,fn,True).pack(side='left',padx=6)
    diag=label(win,'',11,AQUA);diag.pack()
    win.bind('<F10>',lambda e:diag.config(text='' if diag['text'] else 'F10 · Práctica local · Sin OPUS · 1 ranura'))
    for k in ('Return','Right','Left'):win.bind('<'+k+'>',lambda e:advance(-1 if e.keysym=='Left' else 1))
    win.focus_force()

def open_original(index):
    file=fd.askopenfilename(title='Selecciona el Servidor.exe de referencia',filetypes=[('Servidor','*.exe')])
    if not file:return
    exe=ordinary(file)
    require(digest(exe)==BASE_SHA,'SE_NECESITA_SERVIDOR_3D9515C9')
    proc=subprocess.Popen([str(exe)],cwd=exe.parent,shell=False)
    stop=time.monotonic()+12
    def locate():
        def check(hwnd,_):
            if win32process.GetWindowThreadProcessId(hwnd)[1]==proc.pid and win32gui.GetClassName(hwnd)=='SERVIDOR_INDEPENDIENTE_RPG_V2':
                btn=win32gui.GetDlgItem(hwnd,control_id(index))
                if btn:win32gui.PostMessage(btn,245,0,0);found.append(btn)
        found=[]
        win32gui.EnumWindows(check,None)
        if not found and time.monotonic()<stop:app.after(220,locate)
    locate()

def addresses():
    return sorted({v.address for group in psutil.net_if_addrs().values() for v in group
              if v.family==socket.AF_INET and any(ipaddress.ip_address(v.address) in ipaddress.ip_network(net)
              for net in ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8'))})
class Panel:
    def __init__(self,win):
        self.win=win;self.s=None;self.epoch=0;self.events=queue.Queue();self.buttons=[]
        win.title('Conectar   /   Servidor IA Traductora · Piloto 02')
        win.geometry('1080x735');win.minsize(945,675);win.configure(bg=PANEL)
        nav=tk.Frame(win,bg=DARK,padx=14,pady=12);nav.pack(side='left',fill='y')
        label(nav,'SERVIDOR    /    IA',15).grid(row=0,columnspan=2,sticky='w',padx=6,pady=(4,16))
        for i,name in enumerate(ENGINES):
            col=int(i<7 or i>=17);row=i+1 if i<7 else i-6 if i<17 else i-9
            b=button(nav,name,lambda n=i:self.page(n))
            b.configure(width=14);b.grid(row=row,column=col,padx=4,pady=4,sticky='nsew');nav.rowconfigure(row,weight=1)
            self.buttons.append(b)
        button(nav,'Vincular Android',lambda:self.page(-1),True).grid(row=11,columnspan=2,sticky='ew',pady=(16,6))
        self.main=tk.Frame(win,bg=PANEL,padx=26,pady=18);self.main.pack(fill='both',expand=True)
        self.state=tk.StringVar(value='Red desactivada');self.exe=None;self.photo=None
        self.page(-1)
        win.protocol('WM_DELETE_WINDOW',self.close);win.after(160,self.poll)
    def poll(self):
        while not self.events.empty():
            stamp,msg=self.events.get()
            if stamp!=self.epoch:continue
            self.state.set(msg)
            if msg.startswith('Teléfono') or msg.startswith('Sesión cerrada'):
                self.photo=None
                if self.index==-1:self.qr.config(image='')
        self.win.after(160,self.poll)
    def close(self):
        self.stop();self.win.destroy()
    def stop(self):
        self.epoch+=1
        if self.s:
            self.s.game.revoked=True
            self.s.stop();self.s=None
        self.photo=None;self.state.set('Red desactivada')
        if self.index==-1 and hasattr(self,'qr'):self.qr.config(image='')
    def confirm(self,msg):
        event=threading.Event();result=[];stamp=self.epoch
        def ask():
            if stamp==self.epoch:
                result.append(messagebox.askyesno('Confirmación en Windows',msg,parent=self.win,default='no'))
            event.set()
        self.win.after(0,ask)
        return event.wait(60) and stamp==self.epoch and bool(result) and result[0]
    def select(self,index=None):
        name=(ENTRY[index] or NAMES[index]) if index is not None else 'Motor IA.exe'
        path=fd.askopenfilename(title='Selecciona '+name,filetypes=[('Lanzador IA','*.exe')])
        if not path:return
        entry=Path(path)
        i=route(entry)
        require(index is None or i==index,'SELECCIONA_EL_MOTOR_CORRECTO')
        child=entry
        if i in NAMES:child=target(entry,LOCAL)
        elif i in (5,6):
            path=fd.askopenfilename(title='Elige el EXE que muestra la ventana del juego, dentro de su carpeta',initialdir=str(entry.parent),filetypes=[('Juego','*.exe')])
            if not path:return
            child=Path(path)
        elif i!=15:child=registered_window(entry)
        self.stop();self.exe=entry;self.child=child;self.page(-1)
    def enable(self):
        self.stop()
        ip=self.ip.get();require(ip in addresses(),'ELIGE_IP_LOCAL')
        game=(Game(self.exe,LOCAL,key(),self.confirm) if not self.exe or route(self.exe)==15
              else Registered(self.exe,self.child,LOCAL,key(),self.confirm))
        if self.exe:
            detail='Entrada · '+str(self.exe)+'\nVentana · '+str(game.child)+'\n'
            detail+='Copia · '+(str(game.folder) if game.vault else 'Solo guardado del juego')
            if not messagebox.askyesno('Confirma los archivos de confianza',detail+'\n¿Has comprobado la instalación y autorizas este juego?',default='no'):return
        if not messagebox.askyesno('Compartir por Wi-Fi','¿Autorizar '+game.title+' en '+ip+'?\nEl teléfono podrá iniciar, ver y controlar este juego y solicitar copias. Usa solo una red privada.',default='no'):return
        if self.exe:
            game.audio_enabled=messagebox.askyesno('Audio del juego','¿Transmitir también el sonido del proceso autorizado? Función experimental.',default='no')
        stamp=self.epoch
        self.s=Server(ip,game,lambda m:self.events.put((stamp,m)))
        qr=qrcode.QRCode(box_size=4,border=4);qr.add_data(self.s.qr);qr.make(fit=True)
        self.photo=ImageTk.PhotoImage(qr.make_image().get_image().convert('RGB'))
        self.qr.config(image=self.photo)
        self.state.set('Escanea el QR en 3 minutos · Un solo teléfono')
    def page(self,i):
        self.win.unbind('<F10>')
        self.index=i
        for c in self.main.winfo_children():c.destroy()
        for j,b in enumerate(self.buttons):b.config(bg=BLUE if i==j else BUTTON)
        box=self.main
        label(box,'PILOTO 02     /     SOLO PRUEBAS',10,AQUA).pack(fill='x')
        label(box,'Conectar' if i<0 else ENGINES[i],24).pack(fill='x',pady=(6,10))
        if i<0:
            label(box,'Abre el mismo juego en tu teléfono',14).pack(fill='x')
            label(box,'Usa el lanzador ya instalado o prueba primero la ventana de práctica.',11,MUTED,wraplength=560).pack(fill='x',pady=(4,12))
            line=tk.Frame(box,bg=PANEL);line.pack(fill='x')
            button(line,'Elegir lanzador IA.exe',self.select).pack(side='left')
            def practice():
                self.stop();self.exe=None;self.page(-1)
            button(line,'Usar práctica',practice).pack(side='left',padx=8)
            label(box,self.exe.name+'  ·  '+self.child.parent.name[:34] if self.exe else 'Paseo de prueba · sin juego comercial',12).pack(fill='x',pady=10)
            row=tk.Frame(box,bg=PANEL);row.pack(fill='x')
            ips=addresses();self.ip=ttk.Combobox(row,state='readonly',values=ips,width=16)
            if ips:self.ip.current(0)
            self.ip.pack(side='left',ipady=6)
            button(row,'Activar QR',self.enable,True).pack(side='left',padx=10)
            button(row,'Revocar',self.stop).pack(side='left')
            label(box,'',11,AQUA,textvariable=self.state).pack(fill='x',pady=10)
            self.qr=label(box,'',10)
            if self.photo:self.qr.config(image=self.photo)
            self.qr.pack()
            label(box,'Cerrar este panel revoca la conexión. El juego continúa en Windows.',10,MUTED,wraplength=535).pack(side='bottom',fill='x')
            return
        if i<17:
            entry=ENTRY[i] or ('EXE original o copia según perfil' if i==1 else 'Inicio original según el perfil')
            label(box,'Entrada de juego   ·   '+entry,13,AQUA,wraplength=550).pack(fill='x')
            label(box,'La instalación, el diagnóstico y la restauración se mantienen en el Servidor verificado de 17 motores. Selecciona su ejecutable para abrir esta sección.',12,MUTED,wraplength=530).pack(fill='x',pady=22)
            button(box,'Abrir sección en Servidor.exe',lambda:open_original(i),True).pack(anchor='w')
            if i in NAMES:
                def register():
                    selected=fd.askopenfilename(title='Selecciona el juego con IA ya instalada',filetypes=[('Juego','*.exe')])
                    if not selected:return
                    if not messagebox.askyesno('Entrada local de prueba','¿Crear '+NAMES[i]+' en la carpeta de Conectar para este juego?\n'+selected+'\nNo se cambia la carpeta del juego. Verifica primero su diagnóstico en Servidor.',default='no'):return
                    key()
                    new=create(i,Path(selected),LOCAL)
                    os.startfile(str(new.parent))
                label(box,'Piloto de entrada local · '+{0:'RenPy moderno',1:'RPG MV / MZ',3:'Godot con PCK integrado',4:'Unity RA08 Mono'}[i],11,AQUA).pack(fill='x',pady=(24,8))
                button(box,'Crear '+NAMES[i]+' en Conectar',register).pack(anchor='w')
                label(box,'El lanzador local revisa el recibo y las huellas antes de abrir el juego. Guarda la ubicación para vincular Android.',11,MUTED,wraplength=510).pack(fill='x',pady=12)
            button(box,'Vincular Android',lambda:self.select(i)).pack(anchor='w',pady=12)
            return
        label(box,'Inspección de solo lectura · Motor '+str(i+1),12,AQUA).pack(fill='x')
        report=tk.Text(box,bg=DARK,fg=TEXT,wrap='word',height=10,padx=14,pady=12,relief='flat',font=('Segoe UI',11))
        def show(msg):
            report.config(state='normal');report.delete('1.0','end');report.insert('end',msg);report.config(state='disabled')
        def inspect():
            path=fd.askopenfilename(title='Selecciona el juego descomprimido',filetypes=[('Entrada','index.html' if i==19 else '*.exe')])
            if not path:return
            try:
                name,detail=scan(Path(path))
                show('Motor detectado · '+name+'\n'+detail+'\n\n'+('Perfil en investigación.' if name==ENGINES[i] else 'El archivo no confirma esta familia.')+'\nSin adaptador de instalación validado. No se escribió en el juego.')
            except Exception:show('No se confirmó el formato. No se modificó ningún archivo.')
        def copy():
            self.win.clipboard_clear();self.win.clipboard_append(report.get('1.0','end-1c'))
        label(box,'Selecciona index.html.' if i==19 else 'Selecciona el ejecutable del juego.',12,MUTED).pack(fill='x',pady=12)
        row=tk.Frame(box,bg=PANEL);row.pack(fill='x')
        button(row,'Estado / Diagnóstico',inspect,True).pack(side='left')
        button(row,'Instalar IA Traductora',lambda:None).pack(side='left',padx=8)
        row.winfo_children()[-1].config(state='disabled')
        report.pack(fill='x',pady=15)
        show('Selecciona un archivo para iniciar el diagnóstico.\nLa instalación queda en pausa hasta validar la traducción nativa.')
        def preview():
            import itertools
            options=None
            if i==18:
                path=fd.askopenfilename(title='Hoja exportada por el autor · solo lectura',filetypes=[('Excel','*.xlsx')])
                if not path:return
                ask=simpledialog.askstring('Solo texto visible','Primera hoja. Indica columna numérica, primera y última fila de diálogos. Máx. 100 filas.',initialvalue='2,2,20')
                if not ask:return
                col,first,last=map(int,ask.split(','))
                options=('dialogue',col,(first,last))
            else:
                path=fd.askopenfilename(title='Selecciona el juego',filetypes=[('Juego','index.html' if i==19 else '*.exe')])
                if not path:return
                require(scan(Path(path))[0]==ENGINES[i],'OTRO_MOTOR')
            server=fd.askopenfilename(title='Servidor.exe de referencia · modelos locales',filetypes=[('Servidor','*.exe')])
            if not server:return
            show('Leyendo una muestra en memoria. Los originales se mantienen intactos.')
            def worker():
                try:
                    items=list(itertools.islice(fields(i,Path(path),options),12))
                    require(items,'SIN_MUESTRA_COMPATIBLE')
                    result=translate(Path(server),items)
                    lines=['Revisión OPUS · Hasta 12 campos · Sin aplicar al juego']
                    for (key,role,value),out in zip(items,result):
                        lines.append(key+'  ·  '+role+'\n'+value+'\n→ '+(out if out!=value else 'Se conserva el original'))
                    msg='\n\n'.join(lines)
                except Exception as e:msg='Sin vista previa compatible · '+(str(e) if isinstance(e,ValueError) else type(e).__name__)[:100]
                self.win.after(0,lambda:show(msg) if report.winfo_exists() else None)
            threading.Thread(target=worker,daemon=True).start()
        tools=tk.Frame(box,bg=PANEL);tools.pack(fill='x')
        button(tools,'Copiar diagnóstico',copy).pack(side='left')
        button(tools,'Vista previa OPUS',preview).pack(side='left',padx=8)
        def f10(event):
            if report.winfo_ismapped():report.pack_forget()
            else:report.pack(fill='x',pady=15,before=tools)
        self.win.bind('<F10>',f10)
        label(box,'F10 muestra u oculta este diagnóstico. La vista previa no instala cambios.',10,MUTED,wraplength=530).pack(fill='x',pady=10)

if __name__=='__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    app=tk.Tk()
    def report(t,v,tb):
        code=str(v) if isinstance(v,ValueError) else type(v).__name__
        messagebox.showerror('Conectar','Operación detenida. '+code[:120],parent=app)
    app.report_callback_exception=report
    if sys.argv[1:]==['--demo']:demo(app)
    else:panel=Panel(app)
    app.mainloop()
