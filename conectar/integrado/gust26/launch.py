"""GUST ENGINE V0.3: verified, native ENG message resource snapshots."""
from pathlib import Path
import ctypes,hashlib,json,os,stat,subprocess,sys,time
import translate as opus
import resources,codec,transaction as tx,live
import secrets,struct,math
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
        encounters=set()
        for chapter in (0,1):
            try:
                blob=tx.bounded(root/'MASTER'/'CMN'/'GameData'/'Scenario'/f'chapter_{chapter}.xml.e',2<<20)
                # These metadata files are SHIFT-JIS. Decode the declared
                # encoding to Unicode before XML parsing.
                xml=codec.decode(CODEC,blob).decode('cp932')
                import re
                xml=re.sub(r'^\s*<\?xml[^?]*\?>','',xml)
                encounters.update(resources.opening_encounters(xml.encode('utf8')))
            except (OSError,ValueError,UnicodeError,subprocess.SubprocessError,resources.ET.ParseError):pass
        initial=[row for row in rows if resources.priority(row,encounters)<=2 and not resources.protected(row)]
        for row in sorted(rows,key=lambda row:resources.priority(row,encounters)):
            if not resources.protected(row):
                for f in resources.source_fragments(row):w.add(f,row.group)
        live_mode=r['game_sha256']==live.PIN
        last=None;last_count=None;last_at=0;request_offset=0;requested=set()
        w.start()
        while True:
            if live_mode:
                request_offset,ids=live.read_requests(side,request_offset)
                for i in ids:
                    if 1<=i<=len(rows) and i not in requested:
                        requested.add(i)
                        for j in reversed([i-1]+resources.neighbors(rows,i-1)):
                            for f in reversed(list(resources.source_fragments(rows[j]))):w.add(f,rows[j].group,high=True,urgent=True)
            n=w.count();mode=ascii_mode(side);key=(n['ready'],n['rejected'],mode)
            done=not n['pending'] or n['opus'].startswith('worker-error')
            if key!=last_count and (time.monotonic()-last_at>=(.65 if live_mode else 7) or done or last_count is None):
                if live_mode:
                    data,stats=live.map_bytes(rows,w.lookup,mode);groups={}
                    sha=tx.digest(data)
                    if (sha,mode)!=last:
                        tx.atomic(side/live.MAP,data)
                        last=(sha,mode)
                else:
                    data,stats,groups=resources.rebuild(raw,labels,rows,w.lookup,mode)
                    sha=tx.digest(data)
                    meta={'original_sha256':pin,'ascii':mode,'labels':len(labels),'messages':len(rows),'translated':stats.get('translated',0),'resolved':stats.get('resolved',0),'preserved':stats.get('preserved',0),'pending_rows':stats.get('pending',0),'rejected_rows':stats.get('rejected',0),'groups':groups}
                    if (sha,mode)!=last:
                        if data!=raw:tx.publish(side,codec.encode(CODEC,data),meta)
                        else:tx.publish(side,tx.original(side,pin),meta)
                        last=(sha,mode)
                last_count=key;last_at=time.monotonic()
            report(side,'diagnostico-prep.json',state='listo' if done and not n['pending'] else 'error-opus' if n['opus'].startswith('worker-error') else 'preparando',labels=len(labels),messages=len(rows),native_profile=live_mode,priority_requests=len(requested),opening_rows=len(initial),opening_ready=sum(all(w.lookup(f) is not None for f in resources.source_fragments(row)) for row in initial),stats=stats if 'stats' in locals() else {},groups=groups if 'groups' in locals() else {},opus=n,ascii=mode)
            if done:return
            time.sleep(.17 if live_mode else .5)
    except Exception as e:report(side,'diagnostico-prep.json',state='error',error=str(e)[:160])
    finally:
        if w:w.close()
        release(h)
def show_error(e):
    ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | GUST ENGINE',0x10)
def current_prep(side):
    try:return tx.read_json(side/'diagnostico-prep.json')
    except (OSError,ValueError):return {}
def native_status(side,token,pid):
    try:
        n=tx.read_json(side/('native-'+token+'.json'),65536)
        if n.get('schema')=='ia-gust-native-v2' and n.get('pid')==pid:return n
    except (OSError,ValueError,TypeError):pass
    return {}
def run_game(root,exe,side,r,only_restore=False,original_mode=False):
    from hud import HUD
    from winlaunch import game_running,clean_environment,reset_dll_directory,Tracker,processes
    h=acquire(root)
    if not h:return
    pin=r['original_sha256'];proc=None;hud=None;m={};start_elapsed=0;prep_elapsed=0;applied=False;hud_error='';token='';child=0
    try:
        if game_running(exe):raise ValueError('Cierra el juego antes de instalar o restaurar.')
        tx.restore(root,pin)
        if only_restore:
            ctypes.windll.user32.MessageBoxW(None,'Recurso original verificado y restaurado.','GUST ENGINE',0x40)
            return
        original_mode=original_mode or bool(ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000)
        live_mode=not original_mode and r['game_sha256']==live.PIN
        native={}
        if not original_mode:
            subprocess.Popen([sys.executable,'--prepare'],cwd=root,env=clean_environment(),creationflags=FLAG)
            # Visible real countdown. The game creation call is downstream
            # of the monotonic startup gate, even with a warm cache.
            import startup
            progress=startup.StartupWindow()
            def startup_notice(remaining):
                p=current_prep(side)
                progress.update(remaining,p)
                try:report(side,'diagnostico.json',state='preparando-inicio',remaining_seconds=round(remaining,1),prep=p)
                except (OSError,ValueError):pass
            try:prep_elapsed=live.startup_preparation(notice=startup_notice)
            finally:progress.close()
            report(side,'diagnostico.json',state='inicio-preparado',preparation_elapsed_s=round(prep_elapsed,2),prep=current_prep(side))
            if not live_mode:
                snap=tx.snapshot(side,pin)
                if snap and snap[0].get('ascii')==ascii_mode(side):
                    m,blob=snap
                    if m.get('translated',0)>0:
                        if game_running(exe):raise ValueError('GUST_GAME_ALREADY_RUNNING')
                        tx.apply(root,pin,m,blob);applied=True
        before=processes();reset_dll_directory();t=time.monotonic()
        if live_mode:
            token=secrets.token_hex(16)
            env=clean_environment();env.pop('IA_GUST_FIXTURE',None);env.update(IA_GUST_SIDE=str(side),IA_GUST_TOKEN=token)
            proc=subprocess.Popen([str(BUNDLE/'gust-launch.exe'),str(exe),str(BUNDLE/'gust-native.dll')],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAG)
            # Helper launches the selected original once and reports only its
            # own child's PID. No retry or attach to unrelated processes.
            import threading
            response={}
            def read():
                try:response.update(json.loads(proc.stdout.readline(4096)))
                except (ValueError,OSError):pass
            threading.Thread(target=read,daemon=True).start()
            while not response and proc.poll() is None and time.monotonic()-t<4:time.sleep(.04)
            child=int(response.get('pid',0));attach=response.get('attach','waiting')
        else:
            proc=subprocess.Popen([str(exe)],cwd=root,env=clean_environment());attach='disabled'
        start_elapsed=round(time.monotonic()-t,2)
        tracker=Tracker(exe,proc,preexisting=before,helper=live_mode)
        try:hud=HUD()
        except Exception as e:hud_error=str(e)[:120]
        while tracker.tick():
            p=current_prep(side);o=p.get('opus',{});st=p.get('stats',{})
            if live_mode:
                native=native_status(side,token,tracker.pid or child)
                info=(f'GUST ENGINE V0.3 · OPUS {o.get("opus","preparando")}\n'
                      f'Nativo: {native.get("hook","esperando")} · attach {attach}\n'
                      f'Preparación inicial: {prep_elapsed:.1f} s reales\n'
                      f'Aplicados {native.get("applied",0)} · refrescos {native.get("refreshed",0)}\n'
                      f'Consultas {native.get("seen",0)} · esperas {native.get("missing",0)}\n'
                      f'Globos {native.get("bubble_ticks",0)} · setters {native.get("set_calls",0)}\n'
                      f'Inicio listo {p.get("opening_ready",0)}/{p.get("opening_rows",0)}\n'
                      f'Listos {st.get("translated",0)} · pendientes {o.get("pending",0)}\n'
                      f'Prioridad en vivo {p.get("priority_requests",0)} · errores {native.get("errors",0)}\n'
                      f'Texto nativo sin cuadros externos · Shift: original')
            else:
                info=(f'GUST ENGINE V0.3 · OPUS {o.get("opus","preparando")}\n'
                      f'Perfil de recursos · Inicio: {start_elapsed}s\n'
                      f'Aplicados al inicio: {m.get("translated",0) if applied else 0}\n'
                      f'Preparados: {st.get("translated",0)} · pendientes {o.get("pending",0)}\n'
                      f'Perfil sin ABI en vivo verificada · Shift: original')
            if hud:hud.tick(tracker.pid,info)
            report(side,'diagnostico.json',state='jugando',pid=tracker.pid,live_profile=live_mode,native=native,attach=attach,applied=native.get('applied',0) if live_mode else m.get('translated',0) if applied else 0,original_launch_s=start_elapsed,preparation_elapsed_s=round(prep_elapsed,2),prep=p,applied_snapshot=m,hud=hud.diagnostics() if hud else {'error':hud_error})
            time.sleep(.3)
        if proc.poll() is None:proc.wait()
    finally:
        if hud:
            try:hud.close()
            except Exception:pass
        try:
            if not game_running(exe) and (proc is None or proc.poll() is not None):
                tx.restore(root,pin)
                report(side,'diagnostico.json',state='cerrado',restored=True,applied=native.get('applied',0) if 'native' in locals() else 0,original_launch_s=start_elapsed,preparation_elapsed_s=round(prep_elapsed,2),native=native if 'native' in locals() else {})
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
