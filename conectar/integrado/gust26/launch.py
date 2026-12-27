"""GUST ENGINE V0.1: verified, native ENG message resource snapshots."""
from pathlib import Path
import ctypes,hashlib,json,os,stat,subprocess,sys,time
import translate as opus
import resources,codec,transaction as tx
REV=tx.REV
BUNDLE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
CODEC=BUNDLE/('gust_enc.exe' if os.name=='nt' else 'gust_enc')
FLAG=0x08000000 if os.name=='nt' else 0
# Common UI labels are available immediately even with a cold OPUS cache.
LOCAL={'Magic':'Magia','MAGIC':'MAGIA','Defend':'Defender','DEFEND':'DEFENDER','Attack':'Atacar','ATTACK':'ATACAR','Item':'Objeto','ITEM':'OBJETO','Items':'Objetos','Equipment':'Equipo','EQUIPMENT':'EQUIPO','Escape':'Huir','ESCAPE':'HUIR','Weak':'Debilidad','WEAK':'DEBILIDAD','Resist':'Resiste','RESIST':'RESISTE','Range':'Alcance','RANGE':'ALCANCE','Power':'Potencia','POWER':'POTENCIA','Select':'Seleccionar','Confirm':'Confirmar','Return':'Volver','Close':'Cerrar','Help':'Ayuda','Status':'Estado','Next':'Siguiente','Back':'Atrás','System':'Sistema','Main Menu':'Menú principal','Battle':'Combate','Request':'Misión','Requests':'Misiones','Skill':'Habilidad','Skills':'Habilidades','Tutorial':'Tutorial','New Game':'Nueva partida','Load Game':'Cargar partida','Save Game':'Guardar partida','No additional effects.':'Sin efectos adicionales.','Position Change':'Cambiar posición','Difficulty':'Dificultad','Normal':'Normal','Easy':'Fácil','Hard':'Difícil','Options':'Opciones','Settings':'Configuración','Language':'Idioma','HP':'HP','MP':'MP','Level':'Nivel','Inventory':'Inventario','Map':'Mapa','Story':'Historia','Guild':'Gremio','Shop':'Tienda','Team':'Equipo','Cancel':'Cancelar','Yes':'Sí','No':'No'}
opus.DICTIONARY.update(LOCAL)
def report(side,name,**data):tx.atomic_json(side/name,dict(revision=REV,**data))
def verify():
    self=Path(sys.executable).resolve();root=self.parent
    r=tx.read_json(root/tx.RECEIPT,65536)
    if r.get('schema')!=tx.SCHEMA or r.get('motor')!=26 or r.get('revision')!=REV or r.get('launcher_sha256')!=tx.filehash(self):raise ValueError('GUST_RECIBO_NO_VERIFICADO')
    name=r.get('game')
    if not isinstance(name,str) or Path(name).name!=name or any(x in name for x in '/\\:') or not name.lower().endswith('.exe'):raise ValueError('GUST_EXE_PATH')
    exe=root/name;msg,side=tx.paths(root)
    if tx.filehash(exe)!=r.get('game_sha256'):raise ValueError('GUST_EXE_CAMBIO_REINSTALAR')
    pin=r.get('original_sha256')
    if not tx.HEX.fullmatch(str(pin)):raise ValueError('GUST_PIN')
    tx.original(side,pin)
    return root,exe,side,r
def worker(side,pins):
    if not isinstance(pins,dict) or 'siglus/IATraductoraSiglus.exe' not in pins or len(pins)<11:raise ValueError('GUST_OPUS_PINS')
    engine=side/'engine'
    for n,h in pins.items():
        if n=='siglus/IATraductoraSiglus.exe':p=engine/'IATraductoraSiglus.exe'
        elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(c in n for c in '\\:') and '..' not in n.split('/'):p=engine/n
        else:raise ValueError('GUST_OPUS_PATH')
        if tx.filehash(p)!=h:raise ValueError('GUST_OPUS_HASH')
    return engine/'IATraductoraSiglus.exe'
def acquire(root,prep=False):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE
    h=k.CreateMutexW(None,True,'Local\\IAGust'+('Prepare' if prep else '')+'-'+hashlib.sha256(str(root).lower().encode()).hexdigest())
    if not h:raise OSError(ctypes.get_last_error())
    if ctypes.get_last_error()==183:k.CloseHandle(ctypes.c_void_p(h));return None
    return h
def release(h):
    if h:
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(h));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(h))
def ascii_mode(side):
    try:return tx.read_json(side/'preferencias-v1.json',4096).get('ascii') is True
    except (OSError,ValueError,TypeError):return False
def prep(root,side,r):
    h=acquire(root,True)
    if not h:return
    w=None;pin=r['original_sha256']
    try:
        report(side,'diagnostico-prep.json',state='descodificando')
        raw=codec.decode(CODEC,tx.original(side,pin))
        labels,rows=resources.digest_structure(raw)
        w=opus.Work(side,worker(side,r['opus']))
        for row in sorted(rows,key=resources.priority):
            if not resources.protected(row):
                for f in resources.source_fragments(row):w.add(f,row.group)
        last=None;last_count=None;last_at=0
        w.start()
        while True:
            n=w.count();mode=ascii_mode(side);key=(n['ready'],n['rejected'],mode)
            done=not n['pending'] or n['opus'].startswith('worker-error')
            if key!=last_count and (time.monotonic()-last_at>=7 or done or last_count is None):
                data,stats,groups=resources.rebuild(raw,labels,rows,w.lookup,mode)
                sha=tx.digest(data)
                meta={'original_sha256':pin,'ascii':mode,'labels':len(labels),'messages':len(rows),'translated':stats.get('translated',0),'resolved':stats.get('resolved',0),'preserved':stats.get('preserved',0),'pending_rows':stats.get('pending',0),'rejected_rows':stats.get('rejected',0),'groups':groups}
                # Only validated, round-tripped data can reach the game.
                if (sha,mode)!=last:
                    if data!=raw:tx.publish(side,codec.encode(CODEC,data),meta)
                    else:tx.publish(side,tx.original(side,pin),meta)
                    last=(sha,mode)
                last_count=key;last_at=time.monotonic()
            report(side,'diagnostico-prep.json',state='listo' if done and not n['pending'] else 'error-opus' if n['opus'].startswith('worker-error') else 'preparando',labels=len(labels),messages=len(rows),stats=stats if 'stats' in locals() else {},groups=groups if 'groups' in locals() else {},opus=n,ascii=mode)
            if done:return
            time.sleep(.5)
    except Exception as e:report(side,'diagnostico-prep.json',state='error',error=str(e)[:160])
    finally:
        if w:w.close()
        release(h)
def show_error(e):
    ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | GUST ENGINE',0x10)
def current_prep(side):
    try:return tx.read_json(side/'diagnostico-prep.json')
    except (OSError,ValueError):return {}
def run_game(root,exe,side,r,only_restore=False,original_mode=False):
    from hud import HUD
    from winlaunch import game_running,clean_environment,reset_dll_directory,Tracker,processes
    h=acquire(root)
    if not h:return
    pin=r['original_sha256'];proc=None;hud=None;m={};start_elapsed=0;applied=False;hud_error=''
    try:
        if game_running(exe):raise ValueError('Cierra FAIRY TAIL antes de instalar o restaurar.')
        tx.restore(root,pin)
        if only_restore:
            ctypes.windll.user32.MessageBoxW(None,'Recurso original verificado y restaurado.','GUST ENGINE',0x40)
            return
        original_mode=original_mode or bool(ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000)
        if not original_mode:
            subprocess.Popen([sys.executable,'--prepare'],cwd=root,env=clean_environment(),creationflags=FLAG)
            until=time.monotonic()+8
            snap=tx.snapshot(side,pin)
            while (snap is None or snap[0].get('ascii')!=ascii_mode(side)) and time.monotonic()<until:
                time.sleep(.15);snap=tx.snapshot(side,pin)
            if snap and snap[0].get('ascii')==ascii_mode(side):
                m,blob=snap
                if m.get('translated',0)>0:
                    if game_running(exe):raise ValueError('GUST_GAME_ALREADY_RUNNING')
                    tx.apply(root,pin,m,blob);applied=True
        # Launch only the selected original game executable. No loaders,
        # emulators, license or Steam modifications.
        before=processes();reset_dll_directory();t=time.monotonic()
        proc=subprocess.Popen([str(exe)],cwd=root,env=clean_environment())
        start_elapsed=round(time.monotonic()-t,2)
        tracker=Tracker(exe,proc,preexisting=before)
        try:hud=HUD()
        except Exception as e:hud_error=str(e)[:120]
        while tracker.tick():
            p=current_prep(side);o=p.get('opus',{});st=p.get('stats',{})
            info=(f'GUST ENGINE V0.1 · OPUS {o.get("opus","preparando")}\n'
                  f'Inicio original: {start_elapsed}s · x64 · tabla ENG\n'
                  f'Aplicados al inicio: {m.get("translated",0) if applied else 0}/{m.get("messages",p.get("messages",0))}\n'
                  f'Preparados: {st.get("translated",0)} · pendientes {o.get("pending",0)}\n'
                  f'IDs {p.get("labels",0)} · nombres/creditos {st.get("preserved",0)}\n'
                  f'Control XML verificado · sin cuadros externos\n'
                  f'Fuente: {"compatible ASCII" if m.get("ascii") else "UTF-8 original"}\n'
                  f'Lo nuevo se aplica al proximo inicio. Shift: original.')
            if hud:hud.tick(tracker.pid,info)
            report(side,'diagnostico.json',state='jugando',pid=tracker.pid,applied=m.get('translated',0) if applied else 0,labels=m.get('labels',0),original_launch_s=start_elapsed,prep=p,applied_snapshot=m,hud=hud.diagnostics() if hud else {'error':hud_error})
            time.sleep(.4)
        if proc.poll() is None:proc.wait()
    finally:
        if hud:
            try:hud.close()
            except Exception:pass
        # Do not restore while the original game is still using resources.
        try:
            if not game_running(exe) and (proc is None or proc.poll() is not None):
                tx.restore(root,pin)
                report(side,'diagnostico.json',state='cerrado',restored=True,applied=m.get('translated',0) if applied else 0,original_launch_s=start_elapsed)
        finally:release(h)
def selftest():
    raw=b'\xef\xbb\xbf<?xml version="1.0" encoding="UTF-8"?>\r\n<Root>\r\n  <elem NAME_LABEL="EXAMPLE" MESSAGE="Go &#x1B;C3now&#x1B;C1&#xA;Next" />\r\n</Root>\r\n'
    labels,rows=resources.digest_structure(raw)
    assert codec.decode(CODEC,codec.encode(CODEC,raw))==raw and len(labels)==1
    return 0
def main():
    if '--self-test' in sys.argv:
        try:return selftest()
        except Exception:return 2
    try:
        root,exe,side,r=verify()
        if '--prepare' in sys.argv:prep(root,side,r)
        elif '--sin-tildes' in sys.argv or '--con-tildes' in sys.argv:
            tx.atomic_json(side/'preferencias-v1.json',{'ascii':'--sin-tildes' in sys.argv})
            prep(root,side,r)
        else:run_game(root,exe,side,r,'--restaurar' in sys.argv,'--original' in sys.argv)
        return 0
    except Exception as e:
        if '--prepare' not in sys.argv:show_error(e)
        return 1
if __name__=='__main__':sys.exit(main())
