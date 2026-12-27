"""ANIM V0.1: prepare native scenario/image resources, swap only before launch."""
from pathlib import Path
import sys,os,time,hashlib,json,ctypes,subprocess,threading,stat
import transaction as tx
from scenario import Scenario,MENU
import translate as opus
from anim_codec import is_encrypted
BUNDLE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
FLAG=0x08000000 if os.name=='nt' else 0
def verify():
    self=Path(sys.executable).resolve();root=self.parent;side=tx.sidepath(root)
    r=tx.read_json(root/tx.RECEIPT,65536)
    if r.get('schema')!=tx.SCHEMA or r.get('revision')!=tx.REV or r.get('motor')!=27 or r.get('launcher_sha256')!=tx.filehash(self):raise ValueError('ANIM_RECIBO')
    name=r.get('game','')
    if not isinstance(name,str) or Path(name).name!=name or any(c in name for c in '\\/:') or not name.lower().endswith('.exe'):raise ValueError('ANIM_EXE')
    exe=tx.target(root,name);rel=Path(name).stem+'_sce.dat'
    if rel!=r.get('scenario') or tx.filehash(exe)!=r.get('game_sha256'):raise ValueError('ANIM_REINSTALAR')
    tx.target(root,rel);tx.load(side,'original',r['original_sha256'])
    return root,exe,side,r
def worker(side,pins):
    if not isinstance(pins,dict) or 'siglus/IATraductoraSiglus.exe' not in pins or len(pins)<11:raise ValueError('ANIM_OPUS_PINS')
    engine=side/'engine'
    for n,h in pins.items():
        if n=='siglus/IATraductoraSiglus.exe':p=engine/'IATraductoraSiglus.exe'
        elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(c in n for c in '\\:') and '..' not in n.split('/'):p=engine/n
        else:raise ValueError('ANIM_OPUS_PATH')
        if tx.filehash(p)!=h:raise ValueError('ANIM_OPUS_HASH')
    return engine/'IATraductoraSiglus.exe'
def acquire(root,prep=False):
    from ctypes import wintypes as wt
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.argtypes=[ctypes.c_void_p,wt.BOOL,wt.LPCWSTR];k.CreateMutexW.restype=wt.HANDLE
    h=k.CreateMutexW(None,True,'Local\\IAAnim'+('Prepare' if prep else '')+'-'+hashlib.sha256(str(root).lower().encode()).hexdigest())
    if not h:raise OSError(ctypes.get_last_error())
    if ctypes.get_last_error()==183:k.CloseHandle(ctypes.c_void_p(h));return None
    return h
def release(h):
    if h:
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(h));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(h))
def current(side,name='diagnostico-prep.json'):
    try:return tx.read_json(side/name)
    except (OSError,ValueError,TypeError):return {}
def prep(root,side,r):
    mutex=acquire(root,True)
    if not mutex:return
    w=None;stop=threading.Event();gt=None
    try:
        tx.report(side,'diagnostico-prep.json',state='descodificando')
        original=tx.load(side,'original',r['original_sha256']);s=Scenario(original)
        w=opus.Work(side,worker(side,r['opus']))
        # Prioritize opening dialogue and every distinct native choice candidate.
        entries=s.entries;opening=[e for e in entries if e.kind=='dialogue'][:180]
        options={e.text.strip().casefold():e.text for e in entries if e.kind=='choice_candidate'}
        def lookup(t):
            direct=MENU.get(t.strip().casefold())
            if direct:return direct
            fs=list(opus.fragments(t))
            return w.complete(t) if fs and all(w.lookup(f) is not None for f in fs) else None
        for e in entries:
            if e.text.strip().casefold() not in MENU:w.add(e.text,e.kind,high=e.kind=='choice_candidate' or e in opening)
        w.start()
        # Only scan graphics while no game session has started and only from
        # known resource inventory. Never replace the active game files here.
        def prepare_graphics():
            try:
                from graphics import prepare
                prepare(root,side,BUNDLE/'ocr.ps1',options,lookup,stop)
            except Exception:
                tx.report(side,'graphics-v1.json',rows=[],errors=1)
            finally:
                tx.report(side,'graphics-state.json',state='done')
        tx.report(side,'graphics-state.json',state='working')
        # Wait for choice queue briefly before OCR so option labels can use memory.
        def delayed_graphics():
            until=time.monotonic()+8
            while time.monotonic()<until and not stop.is_set():
                if all(lookup(t) is not None for t in options.values()):break
                stop.wait(.2)
            if not stop.is_set():prepare_graphics()
        gt=threading.Thread(target=delayed_graphics,daemon=True);gt.start()
        last=None;last_at=0;stats={};created=[];last_row=None
        while True:
            n=w.count();key=(n['ready'],n['rejected']);done=not n['pending'] or n['opus'].startswith('worker-error')
            if key!=last and (last is None or done or time.monotonic()-last_at>=10):
                data,stats=s.rebuild(lookup);last=key;last_at=time.monotonic()
                rr=tx.row(side,r['scenario'],original,data)
                tx.report(side,'snapshot-v1.json',row=rr,stats=stats,profile=s.profile)
                sh=rr['applied_sha256']
                if sh not in created:created.append(sh)
                # Leave current and recent snapshots, as well as any active
                # snapshot protected by the recovery journal.
                active={x.get('applied_sha256') for x in current(side,tx.JOURNAL).get('rows',[])}
                for h in created[:-5]:
                    if h not in active and h!=r['original_sha256']:
                        p=tx.owned(side,'snapshot',h)
                        try:
                            if tx.regular(p):p.unlink()
                        except OSError:pass
                created=created[-5:]
            gd=current(side,'graphics-state.json');gs=current(side,'graphics-v1.json')
            tx.report(side,'diagnostico-prep.json',state=('error-opus' if n['opus'].startswith('worker-error') else 'listo' if done and gd.get('state')=='done' else 'preparando'),profile=s.profile,strings=len(s.strings),labels=s.labels,candidates=len(entries),choice_candidates=len(options),opening_rows=len(opening),opening_ready=sum(lookup(e.text) is not None for e in opening),stats=stats,opus=n,graphics={k:v for k,v in gs.items() if k!='rows'},graphics_state=gd.get('state'))
            if done and gd.get('state')=='done':return
            time.sleep(.5)
    except Exception as e:tx.report(side,'diagnostico-prep.json',state='error',error=type(e).__name__+':'+str(e)[:120])
    finally:
        stop.set()
        if gt:gt.join(2)
        if w:w.close()
        release(mutex)
def preparation_window(side):
    """Full preparation by default; the user may explicitly enter a partial snapshot."""
    import tkinter as tk
    start=time.monotonic();choice={'value':None};win=tk.Tk()
    win.title('IA Traductora | ANIM');win.configure(bg='#21182e');win.resizable(False,False)
    win.geometry('495x224');win.attributes('-topmost',True)
    tk.Label(win,text='Preparando los recursos nativos',bg='#21182e',fg='#f0e8f8',font=('Segoe UI',15,'bold')).pack(pady=(17,6))
    lbl=tk.Label(win,text='Iniciando OPUS...',bg='#21182e',fg='#ddd0ef',font=('Segoe UI',11),justify='center');lbl.pack()
    from tkinter import ttk
    bar=ttk.Progressbar(win,length=425,mode='determinate',maximum=100);bar.pack(pady=8)
    tk.Label(win,text='Se abrirá cuando termine. Puedes entrar antes con los textos listos.',bg='#21182e',fg='#ddd0ef',font=('Segoe UI',10),wraplength=440).pack()
    btn=tk.Button(win,text='Jugar con lo preparado',command=lambda:choice.update(value='partial'),state='disabled',bg='#78349e',fg='white');btn.pack(pady=7)
    win.protocol('WM_DELETE_WINDOW',lambda:choice.update(value='cancel'))
    try:
        while choice['value'] is None:
            p=current(side);o=p.get('opus',{});st=p.get('stats',{})
            total=o.get('indexed',0);ready=o.get('ready',0);pending=o.get('pending',0);elapsed=time.monotonic()-start
            bar['value']=min(100,100*ready/max(1,total))
            lbl.configure(text=f'Listos {ready}/{total} · Pendientes {pending}\nAplicables {st.get("translated",0)} · Opciones {st.get("choice_candidate",0)} · {int(elapsed)} s')
            if elapsed>=15:
                btn.configure(state='normal')
                if p.get('state')=='listo':choice['value']='complete'
                elif p.get('state') in ('error','error-opus'):
                    lbl.configure(text='OPUS no completó la preparación. Revisa F10 o entra con lo preparado.')
            win.update();time.sleep(.15)
    finally:win.destroy()
    return choice['value'],round(time.monotonic()-start,2)
def rows_for_launch(root,side,r):
    out=[];s=current(side,'snapshot-v1.json');row=s.get('row',{})
    if row.get('resource')==r['scenario'] and row.get('original_sha256')==r['original_sha256'] and row.get('applied_sha256')!=row.get('original_sha256'):
        tx.validate_row(root,side,row);out.append(row)
    # No in-flight graphical scan may be applied: take only a completed set.
    g=current(side,'graphics-v1.json');graphics_count=0
    if current(side,'graphics-state.json').get('state')=='done':
        for row in g.get('rows',[]):
            p,_,_=tx.validate_row(root,side,row)
            if tx.filehash(p)==row['original_sha256'] and row['applied_sha256']!=row['original_sha256']:out.append(row);graphics_count+=1
    return out,s.get('stats',{}),g.get('labels',0) if graphics_count else 0
def run_game(root,exe,side,r):
    from winlaunch import game_running,clean_environment,reset_dll_directory,Tracker,processes
    from hud import HUD
    mutex=acquire(root)
    if not mutex:return
    proc=None;hud=None;applied=[];stats={};mode='original';seconds=0
    try:
        if game_running(exe):raise ValueError('Cierra el juego antes de instalar o restaurar.')
        tx.restore(root,side,r['scenario'])
        if tx.filehash(tx.target(root,r['scenario']))!=r['original_sha256']:raise ValueError('ANIM_RECURSO_CAMBIO_EXTERNO')
        if '--restaurar' in sys.argv:return
        original_mode='--original' in sys.argv or bool(ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000)
        if not original_mode:
            if current(side).get('state')!='listo' or not current(side,'snapshot-v1.json'):
                subprocess.Popen([sys.executable,'--prepare'],cwd=root,env=clean_environment(),creationflags=FLAG)
            try:mode,seconds=preparation_window(side)
            except Exception:
                time.sleep(15)
                answer=ctypes.windll.user32.MessageBoxW(None,'No se pudo abrir el preparador. ¿Entrar con los recursos listos?','IA Traductora | ANIM',0x24)
                mode,seconds=('partial' if answer==6 else 'cancel'),15
            if mode=='cancel':return
            if game_running(exe):raise ValueError('ANIM_JUEGO_ABIERTO')
            applied,stats,labels=rows_for_launch(root,side,r)
            tx.apply(root,side,r['scenario'],applied)
        else:labels=0
        before=processes();reset_dll_directory()
        proc=subprocess.Popen([str(exe)],cwd=root,env=clean_environment())
        tracker=Tracker(exe,proc,preexisting=before)
        try:hud=HUD()
        except Exception:hud=None
        while tracker.tick():
            p=current(side);o=p.get('opus',{})
            info=(f'ANIM V0.1 · OPUS {o.get("opus","preparando")}\n'
                  f'Perfil: {p.get("profile","original")} · inicio {seconds}s\n'
                  f'Aplicados al entrar: {stats.get("translated",0)}\n'
                  f'Opciones candidatas: {stats.get("choice_candidate",0)} · graficos: {labels}\n'
                  f'Listos {o.get("ready",0)} · pendientes {o.get("pending",0)}\n'
                  f'Modo: {mode} · recursos nativos\n'
                  'Sin cuadros de dialogo externos · Shift: original\n'
                  'Nuevos textos preparados para el siguiente inicio')
            if hud:hud.tick(tracker.pid,info)
            tx.report(side,'diagnostico.json',state='jugando',pid=tracker.pid,applied=stats,graphic_resources=max(0,len(applied)-1),graphic_labels=labels,mode=mode,preparation_s=seconds,prep=p,hud=hud.diagnostics() if hud else {})
            time.sleep(.4)
        if proc.poll() is None:proc.wait()
    finally:
        if hud:
            try:hud.close()
            except Exception:pass
        try:
            if not game_running(exe) and (proc is None or proc.poll() is not None):
                restored=tx.restore(root,side,r['scenario'])
                tx.report(side,'diagnostico.json',state='cerrado',restored=restored,applied=stats,mode=mode)
        finally:release(mutex)
def main():
    if '--self-test' in sys.argv:
        from test_anim import selftest
        selftest();return 0
    try:
        root,exe,side,r=verify()
        if '--prepare' in sys.argv:prep(root,side,r)
        else:run_game(root,exe,side,r)
        return 0
    except Exception as e:
        if '--prepare' not in sys.argv:ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | ANIM',0x10)
        return 1
if __name__=='__main__':sys.exit(main())
