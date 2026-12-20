"""Lectura en memoria del área cliente del juego iniciado. No usa la red."""
import ctypes,hashlib,json,os,re,sys,subprocess,threading,time,functools
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from PIL import Image,ImageDraw,ImageFont
import psutil,win32gui,win32process,win32ui
root=Path(sys.executable).resolve().parent
user=ctypes.windll.user32
def estado(msg):
    try:(root/'estado.txt').write_text('IA_LECTURA '+msg,encoding='utf8')
    except OSError:pass
@functools.lru_cache(2)
def modelo(lang):
    import ctranslate2 as ct,sentencepiece as sp
    path=root/'models'/('opus_'+lang+'_es')
    src=sp.SentencePieceProcessor(model_file=str(path/'source.spm'))
    tgt=sp.SentencePieceProcessor(model_file=str(path/'target.spm'))
    cfg=json.loads((path/'config.json').read_bytes())
    eos=[] if cfg['add_source_eos'] else [cfg['eos_token']]
    return ct.Translator(str(path),device='cpu',compute_type='int8',intra_threads=2,inter_threads=1),src,tgt,eos
def valido(t):
    return 2<=len(t)<=224 and bool(re.search('[a-zA-Zぁ-ヿ一-鿿]',t)) and not re.search(r'[\\/\[\]{}$%<>_@#=|;^:\x00-\x1f]|\w\s*\(|\w\.\w{2,5}\b',t)
@functools.lru_cache(2048)
def traducir(t):
    if not valido(t):return ''
    m,src,tgt,eos=modelo('ja' if re.search('[ぁ-ヿ一-鿿]',t) else 'en')
    r=m.translate_batch([src.encode(t,out_type=str)+eos],beam_size=3,max_decoding_length=160,no_repeat_ngram_size=3,repetition_penalty=1.12)
    ans=tgt.decode(r[0].hypotheses[0]).strip()
    return ans if valido(ans) and re.findall(r'\d+',t)==re.findall(r'\d+',ans) else ''
def ventana():
    h=win32gui.GetForegroundWindow()
    if not h or win32gui.IsIconic(h):return 0
    return h if win32process.GetWindowThreadProcessId(h)[1] in activos else 0
def cliente(h):
    _,_,w,l=win32gui.GetClientRect(h)
    if not (140<=w<=7680 and 96<=l<=4320):return
    dc=win32gui.GetDC(h);src=win32ui.CreateDCFromHandle(dc);mem=src.CreateCompatibleDC()
    bmp=win32ui.CreateBitmap();bmp.CreateCompatibleBitmap(src,w,l);old=mem.SelectObject(bmp)
    try:
        if ventana()!=h or not user.PrintWindow(h,mem.GetSafeHdc(),3) or ventana()!=h:return
        im=Image.frombuffer('RGB',(w,l),bmp.GetBitmapBits(True),'raw','BGRX',0,1).copy()
        im.thumbnail((1440,900));return im
    finally:
        mem.SelectObject(old);win32gui.DeleteObject(bmp.GetHandle());mem.DeleteDC();src.DeleteDC();win32gui.ReleaseDC(h,dc)
def lector():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
def leer(im,ocr):
    rows,_=ocr(im,use_cls=False)
    return [t.strip() for _,t,c in (rows or []) if float(c)>=.78 and valido(t.strip())][:12]
def prueba():
    im=Image.new('RGB',(720,170),'white')
    ImageDraw.Draw(im).text((35,42),'Please open the door.',font=ImageFont.truetype('arial.ttf',45),fill='black')
    found=leer(im,lector())
    if not found or 'door' not in ' '.join(found).lower():raise ValueError('OCR')
    if not traducir(found[0]) or not traducir('ゲームを始めましょう。'):raise ValueError('OPUS')
    if any(traducir(x) for x in ['Heal {name}',r'Go \V[1]','a=2','f(x)','Click %d']):raise ValueError('CODE')
    estado('PRUEBA_OCR_OPUS_OK')
def motor():
    global log,frase
    try:
        log='Preparando OPUS y lectura local';ocr=lector()
        modelo('en');modelo('ja');estado('OPUS_OK · OCR_OK')
        log='OPUS listo · esperando ventana';prev=None
        while True:
            time.sleep(.65)
            h=ventana()
            if not h:continue
            im=cliente(h)
            if im is None or im.getextrema()==((0,0),(0,0),(0,0)):
                log='OPUS listo · sin imagen. Prueba modo ventana.';frase='';continue
            token=hash(im.resize((120,75)).tobytes())
            if token==prev:continue
            prev=token;lines=leer(im,ocr);out=list(filter(None,map(traducir,lines)))
            if ventana()!=h:prev=None;continue
            frase='\n'.join(out)
            log=f'OPUS activo · lectura visual · textos {len(lines)} · traducciones {len(out)}'
            estado('OPUS_OK · OCR '+str(len(lines))+' · ES '+str(len(out)))
    except Exception as e:
        log='Error de lectura · '+type(e).__name__;estado('FALLO '+type(e).__name__)
def sesion(nombre,sha,perfil):
    global log,frase,activos
    if Path(nombre).name!=nombre or ':' in nombre or not nombre.lower().endswith('.exe') or nombre.lower().endswith('ia.exe'):raise ValueError('EXE')
    if perfil not in ('WOLF RPG','RPG Bakin','JavaScript'):raise ValueError('MOTOR')
    juego=root.parent/nombre
    with juego.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=sha:raise ValueError('CAMBIO')
    user.SetProcessDPIAware()
    p=subprocess.Popen([str(juego)],cwd=root.parent,shell=False)
    vivos={psutil.Process(p.pid)};activos={p.pid};log='Iniciando';frase=''
    threading.Thread(target=motor,daemon=True).start()
    win=tk.Tk();win.withdraw();win.overrideredirect(True);win.attributes('-topmost',True)
    label=tk.Label(win,bg='#071a34',fg='#f3f8ff',font=('Segoe UI',13),justify='left',padx=10,pady=5)
    label.pack()
    win.update_idletasks();hwnd=user.GetParent(win.winfo_id())
    user.SetWindowLongW(hwnd,-20,user.GetWindowLongW(hwnd,-20)|0x08000000|0x80000|0x20|0x80)
    user.SetLayeredWindowAttributes(hwnd,0,240,2)
    flags={121:False,120:False};visible=True;detalle=False
    def update():
        nonlocal detalle,visible
        global activos
        for q in list(vivos):
            try:
                if not q.is_running():vivos.discard(q);continue
                for ch in q.children(recursive=True):
                    try:
                        if Path(ch.exe()).is_relative_to(root.parent):vivos.add(ch)
                    except (OSError,psutil.Error):pass
            except psutil.Error:vivos.discard(q)
        if not vivos:win.destroy();return
        activos={q.pid for q in vivos};h=ventana()
        if h:
            for k in flags:
                down=bool(user.GetAsyncKeyState(k)&0x8000)
                if down and not flags[k]:
                    if k==121:detalle=not detalle
                    else:visible=not visible
                flags[k]=down
        text=(perfil+' · '+log+' · F9 texto / F10 cerrar' if detalle else (frase if visible else ''))
        if h and text:
            left,top=win32gui.ClientToScreen(h,(0,0));_,_,w,l=win32gui.GetClientRect(h)
            label.config(text=text,wraplength=max(100,w-38));win.update_idletasks()
            height=min(max(40,l//2),label.winfo_reqheight())
            user.SetWindowPos(hwnd,-1,left+8,top+(8 if detalle else l-height-8),min(w-16,label.winfo_reqwidth()),height,0x50)
        else:user.ShowWindow(hwnd,0)
        win.after(70,update)
    update();win.mainloop()
if __name__=='__main__':
    try:
        if sys.argv[1:]==['--prueba']:prueba()
        elif len(sys.argv)==4:sesion(*sys.argv[1:])
        else:raise ValueError('INICIO')
    except Exception as e:
        estado('FALLO '+type(e).__name__+' '+str(e)[:80] if sys.argv[1:]==['--prueba'] else 'FALLO '+type(e).__name__)
        if sys.argv[1:]!=['--prueba']:messagebox.showerror('IA Traductora','No se pudo iniciar. Revisa Estado / Diagnóstico.')
        sys.exit(1)
