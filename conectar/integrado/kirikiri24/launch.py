"""KIRIKIRI IA V0.17 — native KAG text and menu resources."""
import os,sys,ctypes,time,json,hashlib,subprocess,threading
from pathlib import Path
import resources as res
from kag import candidate
import translate as opus
from option_catalog import option_key
REV='kirikiri-v0.17'
RECEIPT='.ia-kirikiri-install-v1'

def verify(self,root,side):
    rec=root/RECEIPT
    if not res.safe(rec) or not rec.is_file() or rec.stat().st_size>65536:raise ValueError('RECIBO')
    r=json.loads(rec.read_text('utf-8'))
    if r.get('schema')!='ia-kirikiri-install-v1' or r.get('motor')!=24 or r.get('revision')!=REV or r.get('launcher_sha256')!=res.digest(self):raise ValueError('RECIBO_NO_VERIFICADO')
    game=r.get('game','')
    if not isinstance(game,str) or Path(game).name!=game or not game.lower().endswith('.exe') or ':' in game or '/' in game or '\\' in game:raise ValueError('EXE_PATH')
    exe=root/game
    if not res.inside_regular(exe,root) or res.digest(exe)!=r.get('game_sha256'):raise ValueError('EXE_CAMBIO')
    pins=r.get('opus')
    if not isinstance(pins,dict) or 'siglus/IATraductoraSiglus.exe' not in pins or len(pins)<11:raise ValueError('OPUS_PINS')
    return exe,pins

def verify_worker(side,pins):
    engine=side/'engine'
    for n,h in pins.items():
        p=engine/'IATraductoraSiglus.exe' if n=='siglus/IATraductoraSiglus.exe' else engine/n
        if n!='siglus/IATraductoraSiglus.exe' and (not n.startswith(('models/opus_en_es/','models/opus_ja_es/')) or '..' in n.split('/') or '\\' in n or ':' in n):raise ValueError('OPUS_PATH')
        if not res.inside_regular(p,side) or res.digest(p)!=h:raise ValueError('OPUS_HASH')
    return engine/'IATraductoraSiglus.exe'

def lock(root):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE
    h=k.CreateMutexW(None,True,'Local\\IAKirikiri-'+hashlib.sha256(str(root).lower().encode()).hexdigest())
    if not h:raise OSError(ctypes.get_last_error(),'No se pudo comprobar la sesión de KIRIKIRI.')
    if ctypes.get_last_error()==183:
        k.CloseHandle(ctypes.c_void_p(h))
        raise ValueError('KiriKiri IA ya está abierto. Vuelve al juego con Alt + Tab. Si acabas de cerrarlo, espera unos segundos.')
    return h

def show_error(s):
    ctypes.windll.user32.MessageBoxW(None,str(s),'IA Traductora | KIRIKIRI',0x10)

class InteractiveStop(threading.Event):
    """Wake only the worker's documented idle poll, not its cancel state."""
    def __init__(self):
        super().__init__();self.activity=threading.Event()
    def set(self):
        super().set();self.activity.set()
    def wait(self,timeout=None):
        if timeout==.15:
            self.activity.wait(timeout);self.activity.clear()
            return self.is_set()
        return super().wait(timeout)

class InteractiveWork(opus.Work):
    """Motor 24 only: avoid waiting up to 150 ms for an idle OPUS worker."""
    def __init__(self,side,worker):
        super().__init__(side,worker);self.stop=InteractiveStop()
    def add(self,text,origin,high=False,urgent=False):
        super().add(text,origin,high,urgent)
        self.stop.activity.set()

class LiveWork:
    """Interactive requests always take priority over the offline catalogue."""
    def __init__(self):
        self.guard=threading.RLock();self.work=None;self.buffer={};self.urgent={};self.targets=set();self.cached={};self.option_hints={};self.status='starting';self.stop=threading.Event()
    def attach(self,work):
        with self.guard:
            if self.stop.is_set():return False
            self.work=work
            self.targets={t for t in work.mem.values() if isinstance(t,str)}
            for s,(origin,high,urgent) in reversed(list(self.buffer.items())):work.add(s,origin,high=high,urgent=urgent)
            self.buffer.clear();work.start();return True
    def register_options(self,labels):
        with self.guard:
            for source in sorted(labels):
                k=option_key(source)
                if not k:continue
                if k in self.option_hints and self.option_hints[k]!=source:self.option_hints[k]=None
                else:self.option_hints[k]=source
            for source in sorted(labels,reverse=True):self.add(source,'choice-prefetch',high=True,urgent=True)
    def known_choice(self,s):
        with self.guard:return bool(self.option_hints.get(option_key(s)))
    def choice_source(self,s):
        # Only exact punctuation/case-normalized matches from a proven display
        # table; no guess from arbitrary script, name or command.
        return self.option_hints.get(option_key(s)) or s
    def add(self,s,origin,high=False,urgent=False,force=False):
        with self.guard:
            if self.stop.is_set():return
            if urgent:
                if s in self.targets and not origin.startswith(("kag-","choice-")) and s not in self.option_hints.values():return
                now=time.monotonic()
                if not force and now-self.urgent.get(s,-100)<5:return
                self.urgent[s]=now
                if len(self.urgent)>8000:self.urgent={k:v for k,v in self.urgent.items() if now-v<60}
            if self.work:self.work.add(s,origin,high,urgent)
            elif (high or urgent) and (s in self.buffer or len(self.buffer)<8192):
                if not self.buffer.get(s,(None,False,False))[2] or urgent:self.buffer[s]=(origin,high,urgent)
    def lookup(self,s):
        with self.guard:
            src=self.choice_source(s)
            if src in self.targets and src not in self.option_hints.values():return None
            return self.lookup_native(src)
    def lookup_native(self,s):
        with self.guard:
            if not self.work:return None
            t=self.work.lookup(s)
            if t:return t
            t=self.work.complete(s)
            return t if t!=s else None
    def count(self):
        with self.guard:
            if not self.work:return {'opus':self.status,'ready':0,'indexed':len(self.buffer),'pending':len(self.buffer),'new':0,'rejected':0,'cached':0}
            c=self.work.count()
            with self.work.lock:self.targets={t for t in self.work.mem.values() if isinstance(t,str)}
            return c
    def close(self):
        self.stop.set()
        with self.guard:w=self.work
        if w:w.close()

def main():
    start=time.monotonic()
    from hud import HUD
    from parser11 import supports_startup
    from native import Session,profile,sync_hud
    from graphic24 import GraphicWorker
    from winlaunch import reset_dll_directory,spawn_game,Tracker,game_running,processes,compatible_path
    from locale_compat import Locale,locale_reason
    try:ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:pass
    self=Path(sys.executable).absolute();root=self.parent;side=root/'IA Traductora'/'.local'/'KIRIKIRI'
    if not all(res.safe(d) and d.is_dir() for d in (root,root/'IA Traductora',side.parent,side)):raise ValueError('DIRECTORIO_NO_VERIFICADO')
    mutex=lock(root);live=LiveWork();hud=None;proc=None;catalog_info={};worker_thread=None;session=None;prof={};profiles={};launchpath=None;tracker=None;locale=None;graphics=None
    state={'schema':'ia-kirikiri-live-v8','motor':24,'revision':REV,'copia':False,'native':{'fragmentos':0,'opciones':0},'modo':'native-only'}
    def report(**kwargs):
        state.update(kwargs)
        try:res.jwrite(side/'diagnostico.json',state)
        except OSError:pass
    try:
        exe,pins=verify(self,root,side)
        def check_instance(rows=None):
            pid=game_running(exe,rows)
            if pid:
                report(existing_game_pid=pid)
                raise ValueError(f'El juego ya está abierto (PID {pid}). Cierra esa partida desde el juego y abre solo KiriKiri IA.exe.')
        check_instance()
        reset_dll_directory()
        # Bounded, read-only inspection of startup options; do not wait for the
        # translation catalogue or OPUS. An unknown profile can probe the
        # documented extension, but it will not use the KAG retry mechanism.
        def inspect():
            try:profiles.update(profile(root))
            except Exception:pass
        pth=threading.Thread(target=inspect,daemon=True);pth.start();pth.join(3.5)
        prof=dict(profiles)
        safe_mode=bool(ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000) or '--safe-original' in sys.argv
        # For a profile that uses a script to relaunch itself, apply only the
        # literal, allowlisted options already required by that game.
        flags=list(prof.get('flags',[]))
        acp=int(ctypes.windll.kernel32.GetACP())
        if 'has_xp3' not in prof:prof['has_xp3']=any(p.suffix.casefold()=='.xp3' and res.inside_regular(p,root) for p in root.iterdir())
        disabled=bool(ctypes.windll.user32.GetAsyncKeyState(0x11)&0x8000) or '--system-locale' in sys.argv
        raw=exe.read_bytes()
        direct=supports_startup(prof,raw)
        reason=locale_reason(exe,raw,acp,prof,'--japanese-locale' in sys.argv,disabled)
        use_locale=bool(reason)
        report(state='preparando',system_acp=acp,locale_reason=reason or ('sistema-manual' if disabled else 'sistema'),profile=prof)
        if use_locale:
            launchpath=compatible_path(exe,legacy=True,acp=932)
            locale=Locale()
        if not safe_mode:
            try:
                session=Session(side,live,wait_enabled=bool(prof.get('native_verified')))
                arg=session.startup_arg() if direct else session.argument(compact=use_locale)
                session.start()
                flags.append(arg)
            except Exception as e:
                report(native_init_error=type(e).__name__)
                if session:session.close()
                session=None
            if session and not direct:
                try:graphics=GraphicWorker(root,session,live);session.graphics=graphics
                except Exception as e:report(graphics_init_error=type(e).__name__)
        def prepare():
            try:
                worker=verify_worker(side,pins);w=InteractiveWork(side,worker)
                if live.stop.is_set():return
                if not live.attach(w):return
                catalog_info['estado']='indexando'
                catalog=res.Catalog(root,prefetch_only=True)
                live.register_options(catalog.option_labels)
                if graphics:
                    for scene in catalog.scenes:graphics.add(scene.graphics)
                    graphics.add(catalog.graphics)
                catalog_info.update({'estado':'prefetch','catalog':dict(catalog.stats),'signed':catalog.signed,'choice_labels':len(catalog.option_labels)})
                for i,scene in enumerate(catalog.scenes):
                    if live.stop.is_set():return
                    for span in scene.spans:
                        if live.stop.is_set():return
                        live.add(span.text,str(i),high=(i<3 or span.choice and i<10))
                catalog_info['estado']='indexado'
            except Exception as e:live.status='worker-error:'+type(e).__name__;catalog_info['estado']='error:'+type(e).__name__
        worker_thread=threading.Thread(target=prepare,daemon=True);worker_thread.start()
        # Catch a manual launch during profile inspection, before either
        # the Japanese helper or the ordinary launch path starts the game.
        snapshot=processes()
        check_instance(snapshot)
        preexisting=set(snapshot)
        if locale:
            launchpath.mode='locale-ja-JP-'+launchpath.mode;proc=locale.spawn(launchpath.actual,flags)
        else:
            launchpath=compatible_path(exe);proc=spawn_game(exe,flags,launchpath.actual)
        elapsed=round((time.monotonic()-start)*1000)
        report(state='original_iniciado',startup_ms=elapsed,limite_ms=15000,limite_superado=elapsed>15000,original=True,path_mode=launchpath.mode,system_acp=acp,locale_ja=bool(locale),profile=prof,safe_mode=safe_mode,argv_mode='locale-profile' if locale else 'windows-argv',startup_path_has_spaces=any(v.startswith('-startup=') and ' ' in v for v in flags),launch_flags=[v for v in flags if not v.startswith(('-ovr=','-startup='))])
        tracker=Tracker(exe,proc,preexisting,launchpath.actual,session.window_hint if session else None,helper=bool(locale))
        try:hud=HUD()
        except Exception as e:report(hud_error=type(e).__name__)
        last=0;c=live.count()
        while tracker.tick():
            now=time.monotonic()
            if now-last>=.75:
                c=live.count()
                nd=session.diagnostics() if session else {}
                if hud:
                    d=hud.diagnostics()
                    route="TextRender" if nd.get("renderer_calls") else "Analizador" if direct else "KAG"
                    stage="conectado" if nd.get("handshake") else (
                        "inicio sin puente" if safe_mode else "error de inicio" if nd.get("bridge_error") or session is None
                        else "buscando analizador" if nd.get("parser_loaded") else "sin conexión")
                    info=(f'KIRIKIRI V0.17 · OPUS {c["opus"]}\n'
                          f'Inicio {elapsed/1000:.1f}s · {"JP 932" if use_locale or acp==932 else "CP "+str(acp)}\n'
                          f'Nativo · {route} · {stage}\n'
                          f'Reemplazos {nd.get("applied",0)} · opciones {nd.get("choices",0)}\n'
                          f'Originales {nd.get("fallback",0)} · errores {nd.get("errors",0)+nd.get("ipc_errors",0)}\n'
                          f'En memoria {c["ready"]}/{c["indexed"]} · pendientes {c["pending"]}\n'
                          f'Gráficos nativos {nd.get("graphics_applied",0)}\n'
                          f'Parser {nd.get("ch_tokens",0)} · render {nd.get("renderer_calls",0)}/{nd.get("renderer_applied",0)}\n'
                          f'Espera máx. {nd.get("max_wait_ms",0)} ms · tardías {nd.get("late_hits",0)}\n'
                          f'Escenas anticipadas {nd.get("storage_scenes",0)} · caché rápida {nd.get("bulk_hits",0)} / {nd.get("bulk_loaded",0)}\n'
                          f'Panel {"KAG" if d.get("native") else "Windows"} · PID {tracker.pid}')
                    hud.tick(tracker.pid,info)
                report(state='jugando',opus=c,**dict(catalog_info),native=nd,hud=hud.diagnostics() if hud else {},tracked=len(tracker.live),window_found=tracker.ever,game_pid=tracker.pid,window_hint_pid=tracker.hinted,graphics=dict(graphics.stats) if graphics else {})
                last=now
            if hud:hud.tick(tracker.pid,hud.request[1])
            if hud and session:sync_hud(hud,session,use_locale,now)
            time.sleep(.07)
        report(state='cerrado',opus=live.count(),exit_code=proc.poll(),native=session.diagnostics() if session else {},hud=hud.diagnostics() if hud else {})
    except Exception as e:
        report(state='error',reason=type(e).__name__+': '+str(e)[:160])
        # Never terminate the game if translation initialization fails.
        if proc is None:raise
    finally:
        if hud:hud.close()
        if graphics:graphics.close()
        if session:session.close()
        if locale:
            try:locale.close()
            except OSError:pass
        if launchpath and (proc is None or proc.poll() is not None and (tracker is None or not tracker.live)):launchpath.cleanup()
        live.close()
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(mutex));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(mutex))

if __name__=='__main__':
    if '--self-test' in sys.argv:
        import tests
        sys.exit(0 if tests.run() else 1)
    try:main()
    except Exception as e:show_error(str(e))

