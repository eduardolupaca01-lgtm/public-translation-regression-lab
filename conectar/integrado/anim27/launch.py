"""ANIM V0.2: bounded cold start, owned local worker, verified native updates."""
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
def warm(side,r):
    d=current(side,'opening-v2.json')
    return d.get('revision')==tx.REV and d.get('original_sha256')==r['original_sha256'] and d.get('prepared') is True

def wait_initial(side,w,opening,lookup,deadline):
    """A single, bounded first-start gate. Never wait for the whole scenario."""
    if time.monotonic()>=deadline:return True
    win=None;cancel=False
    try:
        import tkinter as tk
        from tkinter import ttk
        win=tk.Tk();win.title('IA Traductora | ANIM');win.configure(bg='#21182e');win.resizable(False,False)
        win.geometry('465x170');win.attributes('-topmost',True)
        tk.Label(win,text='Preparando el inicio',bg='#21182e',fg='#f0e8f8',font=('Segoe UI',15,'bold')).pack(pady=(17,6))
        lbl=tk.Label(win,text='',bg='#21182e',fg='#ddd0ef',font=('Segoe UI',11),justify='center');lbl.pack()
        bar=ttk.Progressbar(win,length=405,mode='determinate',maximum=15);bar.pack(pady=10)
        def close():
            nonlocal cancel;cancel=True
        win.protocol('WM_DELETE_WINDOW',close)
        tk.Label(win,text='El juego se abrira automaticamente.',bg='#21182e',fg='#ddd0ef',font=('Segoe UI',10)).pack()
    except Exception:win=None
    try:
        while not cancel and time.monotonic()<deadline:
            remaining=max(0,deadline-time.monotonic())
            if win:
                ready=sum(lookup(e.source) is not None for e in opening)
                lbl.configure(text=f'Textos iniciales: {ready}/{len(opening)} · {int(remaining+.999)} s')
                bar['value']=max(0,15-remaining);win.update()
            time.sleep(min(.1,max(0,remaining)))
    finally:
        if win:win.destroy()
    return not cancel

def graphics_rows(root,side):
    out=[];g=current(side,'graphics-v1.json')
    # V0.1 positively validated graphics remain usable after migration. Never
    # apply a half-built set or write live game textures.
    if current(side,'graphics-state.json').get('state')=='done':
        for row in g.get('rows',[]):
            try:
                p,_,_=tx.validate_row(root,side,row)
                if tx.filehash(p)==row['original_sha256'] and row['applied_sha256']!=row['original_sha256']:out.append(row)
            except (OSError,ValueError,KeyError):continue
    return out,g.get('labels',0) if out else 0

def run_game(root,exe,side,r):
    from winlaunch import game_running,clean_environment,reset_dll_directory,Tracker,processes
    from hud import HUD
    from anim_worker import AnimWork
    from native import Bridge,padded_table,RINTSUMA
    from anim_codec import encrypt,decrypt
    from collections import Counter
    mutex=acquire(root)
    if not mutex:return
    oldprep=None;proc=None;hud=None;w=None;bridge=None;applied=[];stats={};mode='original';seconds=0
    stop=threading.Event();gt=None;gjob=None;labels=0;prep={};nativ={}
    try:
        # Refuse to coexist with a detached V0.1 preparation in this directory.
        oldprep=acquire(root,True)
        if not oldprep:raise ValueError('Cierra los procesos Anim IA de la version anterior y vuelve a abrir.')
        if game_running(exe):raise ValueError('Cierra el juego antes de instalar o restaurar.')
        tx.restore(root,side,r['scenario'])
        if tx.filehash(tx.target(root,r['scenario']))!=r['original_sha256']:raise ValueError('ANIM_RECURSO_CAMBIO_EXTERNO')
        if '--restaurar' in sys.argv:return
        original_mode='--original' in sys.argv or bool(ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000)
        if not original_mode:
            started=time.monotonic();is_warm=warm(side,r);deadline=started+(0 if is_warm else 15)
            mode='memoria' if is_warm else 'inicio'
            original=tx.load(side,'original',r['original_sha256']);s=Scenario(original)
            w=AnimWork(side,worker(side,r['opus']))
            def lookup(t):
                direct=MENU.get(t.strip().casefold())
                if direct:return direct
                fs=list(opus.fragments(t))
                return w.complete(t) if fs and all(w.lookup(f) is not None for f in fs) else None
            opening=[e for e in s.entries if e.kind!='choice'][:180]
            choices=[e for e in s.entries if e.kind=='choice']
            # Migrate quote-delimited cache entries without retranslation.
            with w.lock:
                for e in s.by_index.values():
                    if e.source!=e.text:
                        old=w.lookup(e.text)
                        if old is not None:
                            from scenario import unwrap
                            target=unwrap(old)[1]
                            if opus.good(e.source,target):w.mem.setdefault(opus.key(e.source),target)
            # First the opening messages, then every native choice; after
            # that all dialogue kinds in script order. No external OCR dialog.
            high=set()
            for e in opening+choices:
                if e.source not in high and e.source.strip().casefold() not in MENU:
                    high.add(e.source);w.add(e.source,e.kind,high=True)
            w.start()
            def queue_rest():
                seen=set(high)
                for e in s.entries:
                    if stop.is_set():return
                    if e.source not in seen and e.source.strip().casefold() not in MENU:
                        seen.add(e.source);w.add(e.source,e.kind)
            queue_thread=threading.Thread(target=queue_rest,daemon=True);queue_thread.start()
            if not is_warm and not wait_initial(side,w,opening,lookup,deadline):return
            seconds=round(max(0,time.monotonic()-started),2) if not is_warm else 0
            # Snapshot every currently available native row once at start.
            # For proven Rintsuma heap layout (or a previously verified
            # session of the same exact exe) only, reserve later pending rows
            # for safe in-place growth, never change indexes or engine pointers.
            table,stats=s.table(lookup)
            proof=current(side,'native-proof-v2.json')
            reserve=r['game_sha256']==RINTSUMA or (proof.get('game_sha256')==r['game_sha256'] and proof.get('original_sha256')==r['original_sha256'] and proof.get('revision')==tx.REV)
            loaded,reserved=padded_table(s,table,reserve)
            raw=s.raw[:s.z]+b'\0'.join(loaded)
            data=original if raw==s.raw else encrypt(raw,s.key)
            if decrypt(data)!=raw or len(raw)>32<<20:raise ValueError('ANIM_SNAPSHOT_VERIFY')
            if data!=original:applied.append(tx.row(side,r['scenario'],original,data))
            grows,labels=graphics_rows(root,side);applied.extend(grows)
            tx.apply(root,side,r['scenario'],applied)
            # Bound snapshot files: active journal protects exactly the file
            # used during this run; keep previous V0.1 cache for migration.
            tx.report(side,'snapshot-v2.json',stats=stats,profile=s.profile,scenario=r['scenario'])
            counts=Counter(e.kind for e in s.entries)
            prep={'profile':s.profile,'strings':len(s.strings),'messages':s.message_count,'native_candidates':dict(counts),'choice_groups':s.choice_groups,'unique_choices':len(set(e.index for e in choices)),'opening_rows':len(opening),'opening_ready':sum(lookup(e.source) is not None for e in opening),'reserved_rows':len(reserved),'warm':is_warm}
            tx.report(side,'diagnostico-prep.json',**prep,stats=stats,opus=w.count())
        before=processes();reset_dll_directory()
        proc=subprocess.Popen([str(exe)],cwd=root,env=clean_environment())
        tracker=Tracker(exe,proc,preexisting=before)
        if w and not is_warm and prep.get('opening_ready',0)>0:
            tx.report(side,'opening-v2.json',original_sha256=r['original_sha256'],prepared=True)
        # Keep image translation scoped to existing, proven UI assets. Fresh
        # results are prepared asynchronously for the next native launch.
        if w and current(side,'graphics-state.json').get('state')!='done':
            options={e.source.strip().casefold():e.source for e in choices}
            def prepare_graphics():
                try:
                    from graphics import prepare
                    prepare(root,side,BUNDLE/'ocr.ps1',options,lookup,stop)
                    if not stop.is_set():tx.report(side,'graphics-state.json',state='done')
                except Exception:pass
            gt=threading.Thread(target=prepare_graphics,daemon=True);gt.start()
        try:hud=HUD()
        except Exception:hud=None
        last_report=0
        while tracker.tick():
            if proc.poll() is not None and not tracker.live and tracker.ever:break
            if w and tracker.pid and (bridge is None or bridge.pid!=tracker.pid):
                if bridge:bridge.close()
                bridge=Bridge(tracker.pid,exe,r['game_sha256'],s,loaded,reserved,lookup)
            o=w.count() if w else {};nativ=bridge.stats() if bridge else {}
            if w and nativ.get('status')=='conectado' and not reserve:
                tx.report(side,'native-proof-v2.json',game_sha256=r['game_sha256'],original_sha256=r['original_sha256'])
                reserve=True
            live=nativ.get('applied',{})
            info=(f'ANIM V0.2 · OPUS {o.get("opus","original")}\n'
                  f'Inicio: {mode} · {seconds}s\n'
                  f'Nativo: {nativ.get("status","esperando")} · en vivo {sum(live.values())}\n'
                  f'Aplicados al entrar: {stats.get("translated",0)}\n'
                  f'Voz: {stats.get("voiced",0)+live.get("voiced",0)} · sin voz: {stats.get("named",0)+live.get("named",0)}\n'
                  f'Opciones: {stats.get("choice",0)+live.get("choice",0)} / {prep.get("unique_choices",0)} · graficos: {labels}\n'
                  f'Listos {o.get("ready",0)} · pendientes {o.get("pending",0)}\n'
                  f'Capacidad pendiente: {nativ.get("capacity_pending",0)} · errores: {nativ.get("errors",0)}\n'
                  'Texto nativo sin cuadros externos · Shift: original')
            if hud:hud.tick(tracker.pid,info)
            if time.monotonic()-last_report>1:
                last_report=time.monotonic()
                tx.report(side,'diagnostico.json',state='jugando',pid=tracker.pid,applied=stats,native=nativ,mode=mode,preparation_s=seconds,prep=prep,opus=o,graphic_labels=labels)
            time.sleep(.3)
        if proc.poll() is None:proc.wait()
    finally:
        stop.set()
        if bridge:bridge.close()
        if w:w.close()
        if gt:gt.join(3)
        if hud:
            try:hud.close()
            except Exception:pass
        try:
            if not game_running(exe) and (proc is None or proc.poll() is not None):
                restored=tx.restore(root,side,r['scenario'])
                # Remove only the exact temporary scenario snapshot of this
                # run after restoration. Durable OPUS journal is retained.
                for row in applied:
                    if row['resource']==r['scenario']:
                        p=tx.owned(side,'snapshot',row['applied_sha256'])
                        if tx.regular(p) and tx.filehash(p)==row['applied_sha256']:p.unlink()
                tx.report(side,'diagnostico.json',state='cerrado',restored=restored,applied=stats,native=nativ,mode=mode,preparation_s=seconds,prep=prep,opus=w.count() if w else {},worker_closed=True)
        finally:release(oldprep);release(mutex)

def main():
    if '--self-test' in sys.argv:
        from test_anim import selftest
        selftest();return 0
    # Old scheduled --prepare invocations must never start an orphan.
    if '--prepare' in sys.argv:return 0
    try:
        root,exe,side,r=verify()
        run_game(root,exe,side,r);return 0
    except Exception as e:
        ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | ANIM',0x10);return 1
if __name__=='__main__':sys.exit(main())
