"""Gestor de sesión nativa de Windows. Única ventana opcional de estadísticas F10."""
import ctypes,hashlib,json,os,sys,subprocess,threading,time,tempfile,msvcrt
from pathlib import Path
import psutil,win32gui,win32process
from pantalla import Keys,Panel
from wolf_launch import session_lock,retry_start,transient,SessionActive,is_owned_launch,background_needed
from wolf_preparation import PreparationWindow,focus_preparation
from adaptadores import Adapter,digest,safe,atom,java_manifest
root=Path(sys.executable).resolve().parent
side=root.parent
game_dir=side.parents[2]
user=ctypes.windll.user32
for name in ['RegisterHotKey','UnregisterHotKey']:
    getattr(user,name).argtypes=[ctypes.c_void_p,ctypes.c_int]+([ctypes.c_uint,ctypes.c_uint] if name=='RegisterHotKey' else [])
PROFILES={'WOLF RPG':(18,'WOLF'),'RPG Bakin':(19,'Bakin'),'JavaScript':(20,'JavaScript')}
activos=set()
def ventana():
    try:
        h=win32gui.GetForegroundWindow()
        if not h or win32gui.IsIconic(h):return 0
        return h if win32process.GetWindowThreadProcessId(h)[1] in activos else 0
    except Exception:return 0
def rect(h):
    _,_,w,l=win32gui.GetClientRect(h)
    if 140<=w<=7680 and 96<=l<=4320:return (*win32gui.ClientToScreen(h,(0,0)),w,l)
def write(part,values):
    tmp=side/(part+'.'+str(os.getpid())+'.tmp')
    try:
        with tmp.open('x',encoding='utf8') as f:json.dump(values,f,ensure_ascii=False,separators=(',',':'))
        tmp.replace(side/(part+'.json'))
    except OSError:
        try:tmp.unlink(missing_ok=True)
        except OSError:pass
        return False
    return True
class Session:
    def __init__(self,perfil,sha):
        self.idx,self.slug=PROFILES[perfil];self.perfil=perfil
        self.t0=time.monotonic();self.next=0;self.done=threading.Event();self.preparation_early=threading.Event();self.preparation_full=threading.Event();self.game_exited=threading.Event()
        self.common=dict(revision='nativo-v4.37' if self.slug=='WOLF' else 'nativo-v4.13',motor=self.idx,profile=self.slug,game_sha=sha[:12],started_unix=int(time.time()))
        self.session=dict(state='starting',pid=0,duration_ms=0,exit_code='pending',window_ready=False)
        self.live=dict(connected=False,resource_replacements=0,resource_choices=0,native_replacements=0,native_choices=0,
                       skipped_fit=0,f10=0,panel_visible=False,badge_visible=False,overlay_visible=False,last_error='')
        self.worker=dict(state='starting',reason='',last_error='',messages=0,choices=0,indexed=0,pending=0)
        if self.slug=='WOLF':self.worker['build_revision']='V34-WOLF-LegacyReadPath'
        self.opus=dict(ready=False,state='standby',translated=0,cached=0,rejected=0,dictionary=0,errors=0)
        self.detail=False;self.startup_deadline=self.t0+15.0;self.wolf_persist_lock=threading.Lock()
    def persist(self,force=False):
        if self.slug!='WOLF':return self._persist(force)
        # The foreground loop and worker used the same PID temporary file;
        # serialize diagnostic writes without blocking normal frame polling.
        if not self.wolf_persist_lock.acquire(blocking=force):return
        try:self._persist(force)
        finally:self.wolf_persist_lock.release()
    def _persist(self,force=False):
        now=time.monotonic()
        if not force and now<self.next:return
        self.next=now+.5
        self.session['duration_ms']=int((now-self.t0)*1000)
        ok=True
        for key in ('live','opus','worker','session'):
            data={**self.common,**getattr(self,key),'schema':'ia-'+self.slug.lower()+'-'+key+'-v3'}
            if self.slug=='WOLF' and key=='worker':
                from wolf_inventory import compact_worker_report
                data=compact_worker_report(data)
            if not write(key,data):self.live['last_error']='DIAGNOSTICO_ESCRITURA';ok=False
        if self.slug=='WOLF' and ok and self.live.get('last_error')=='DIAGNOSTICO_ESCRITURA':self.live['last_error']=''
    def error(self,phase,e):
        code=phase+'_'+type(e).__name__
        if getattr(e,'winerror',None):code+='_WIN_'+str(e.winerror)
        elif isinstance(e,ValueError) and str(e).isascii() and str(e).replace('_','').isalnum() and len(str(e))<=48:code+='_'+str(e)
        self.worker.update(state='error',reason=code,last_error=code)
    def panel(self):
        l,o,w=self.live,self.opus,self.worker
        return '\n'.join(t for t in (
            'IA Traductora | '+self.worker.get('engine_family',self.slug)+(' V34' if self.slug=='WOLF' else '')+' | F10',
            'OPUS '+o['state']+' · '+w['state'],
            ('Bakin '+w['runtime_version']+' · '+w.get('language_hint','')+'→ES') if w.get('runtime_version') else '',
            ('JVM · '+w.get('runtime_mode','')+' · Catálogo '+str(w.get('catalog_entries',0))) if w.get('engine_family')=='Java/libGDX' else '',
            (f"Vista en cola {w.get('pending_visible',0)} · Fondo {w.get('pending_background',0)}" if w.get('engine_family')=='Java/libGDX' else f"Índice {w['indexed']} · En cola {w['pending']}"),
            f"Memoria {o['cached']} · Nuevas {o['translated']}",
            f"En recursos {l['resource_replacements']} · Opciones {l['resource_choices']}" if self.slug!='Bakin' else '',
            f"En motor {l['native_replacements']} · Opciones {l['native_choices']}",
            f"Antes de abrir {w.get('prelaunch_applied',0)} · Ajuste {l.get('skipped_fit',0)}" if self.slug=='WOLF' else '',
            f"BD {w.get('database_files',0)} · Imágenes de texto {w.get('picture_texts',0)}" if self.slug=='WOLF' else '',
            f"Mensajes por variable {w.get('variable_dialogues',0)}" if w.get('variable_dialogues') else '',
            f"TXT aplicados {w['evtext_applied']}/{w.get('verified_evtext_slots',0) or w.get('legacy_evtext_slots',0) or w.get('external_catalog_slots',0)}" if (w.get('verified_evtext_files') or w.get('legacy_evtext_files')) and 'evtext_applied' in w else '',
            f"Activo {w.get('active_resource_kind','')} · {w.get('active_resource_applied',0)} escritos · {w.get('active_resource_pending',0)} pendientes" if self.slug=='WOLF' and w.get('active_resource_kind') else '',
            ('Mayús al iniciar: preparar cola' if w.get('pending',0) else 'Cola procesada') if self.slug=='WOLF' and (w.get('legacy_evtext_files') or w.get('verified_evtext_files')) else '',
            f"Avisos indirectos {w.get('notification_dialogues',0)}" if w.get('notification_dialogues') else '',
            f"Opciones por BD {w.get('variable_choices',0)}" if w.get('variable_choices') else '',
            "Paquete · "+w.get('archive_phase','') if w.get('archive_phase') else '',
            f"Idioma preparado: {w['native_basic_folder']}" if self.slug=='WOLF' and w.get('native_basic_folder') else '',
            f"Ruta solicitada: {w['native_route_requested']}" if self.slug=='WOLF' and w.get('native_route_requested') else '',
            f"Idiomas preparados: {len(w.get('native_prepared_locales',()))}" if self.slug=='WOLF' and w.get('native_prepared_locales') else '',
            f"Cambio de ruta: {w.get('native_locale_next_boot') or w.get('native_route_requested') or '?'} · Reabrir IA" if self.slug=='WOLF' and w.get('native_locale_restart_required') else '',
            f"Bloques {w.get('page_primary_pending',0)} · Alternativas {w.get('page_alternate_pending',0)}" if self.slug=='WOLF' and w.get('page_queue_enabled') else '', 
            f"Reflujo {w.get('dialogue_wrapped',0)} · Bloques incompletos {w.get('dialogue_incomplete',0)}" if self.slug=='WOLF' else '',
            f"Rutas multimedia {w.get('legacy_asset_aliases',0)} · No resueltas {w.get('legacy_asset_unresolved',0)}" if self.slug=='WOLF' and (w.get('legacy_asset_aliases') or w.get('legacy_asset_unresolved')) else '',
            f"Catálogos {w.get('external_catalog_files',0)} · Textos {w.get('external_catalog_slots',0)}" if w.get('external_catalog_files') and not w.get('legacy_evtext_files') else '',
            f"CSV eventos {w.get('event_csv_files',0)} · Escritos {w.get('event_csv_applied',0)}" if w.get('event_csv_files') else '',
            f"Arranque IA: {w.get('process_started_ms',0)/1000:.1f}s · Ventana: {w.get('game_window_ready_ms',0)/1000:.1f}s" if self.slug=='WOLF' and 'process_started_ms' in w else '',
            f"Cola: altern. evitadas {w.get('redundant_alternatives_skipped',0)} · reparaciones {w.get('assembly_repair_batches',0)}" if self.slug=='WOLF' and w.get('indirect_display_contract')=='my-v210' else '',
            f"MY: alias mapas {w.get('my_live_alias_updates',0)} · errores {w.get('my_live_alias_errors',0)}" if self.slug=='WOLF' and w.get('indirect_display_contract')=='my-v210' else '',
            f"Avisos/diálogos indirectos {w.get('indirect_display_dialogues',0)}" if self.slug=='WOLF' and w.get('indirect_display_dialogues') else '',
            f"NPC BD: {w.get('npc_script_pages_applied',0)}/{w.get('npc_script_pages',0)} págs." if self.slug=='WOLF' and w.get('npc_script_pages') else '',
            f"Interacciones BD: {w.get('interaction_applied',0)}/{w.get('interaction_fields',0)}" if self.slug=='WOLF' and w.get('interaction_fields') else '',
            f"En segundo plano {w.get('background_applied',0)} · Diferidos {w.get('deferred_static_files',0)}" if self.slug=='WOLF' else '',
            f"Inicio: {w.get('opening_pending',0)} · BD pendientes {w.get('static_pending',0)}" if self.slug=='WOLF' else '',
            f"Ajustes: {w.get('fit_alternatives',0)+w.get('picture_fit_recovered',0)} · Reintentos {w.get('fit_retried',0)}" if self.slug=='WOLF' and (w.get('fit_retried') or w.get('picture_fit_recovered') or w.get('fit_alternatives')) else '',
            f"Imagen fija: {w.get('image_text_assets',0)} · Mem. migrada {o.get('legacy_memory_imported',0)}" if self.slug=='WOLF' and (w.get('image_text_assets',0) or o.get('legacy_memory_imported',0)) else '',
            f"RAM: original {w['native_memory_probe'].get('source',0)} · ES {w['native_memory_probe'].get('target',0)}" if self.slug=='WOLF' and 'native_memory_probe' in w else '',
            f"Sin resolver: {w.get('unresolved_keys',0)} · rechazo {w.get('rejected_keys',0)}" if self.slug=='WOLF' else '',
            f"Evtext verificado: {w.get('verified_evtext_files',0)} · Líneas aisladas {w.get('evtext_encoding_lines_isolated',0)}" if self.slug=='WOLF' and w.get('verified_evtext_reader') else '',
            f"Fallos local: {w.get('local_diagnostics_fields',0)} campos" if self.slug=='WOLF' and w.get('local_diagnostics') else '',
            f"Campos no clasificados {w.get('unclassified_text_fields',0)}" if self.slug=='WOLF' else '', 
            f"Export v1: {w.get('export_state','absent')} · {w.get('export_files',0)} JSON" if self.slug=='WOLF' and w.get('export_state') not in (None,'absent') else '',
            f"Mem. export {w.get('export_memory_keys',0)}/{w.get('export_keys',0)} · sin coincidencia {w.get('export_source_without_match',0)}" if self.slug=='WOLF' and w.get('export_files') else '', 
            f"Textra {w.get('textra_applied',0)} · Diálogos {w.get('typing_applied',0)}" if w.get('runtime_mode')=='contrato_glyph_textra' else '',
            f"Vista: {w.get('visible_dialogues',0)} diálogos · {w.get('visible_choices',0)} opciones" if w.get('engine_family')=='Java/libGDX' else '',
            f"Caché {w.get('startup_hits',0)} · Anticipo {w.get('ahead_requests',0)} · Esperas {w.get('visible_wait_timeouts',0)}" if w.get('engine_family')=='Java/libGDX' else '',
            f"Sin resultado: {w.get('unresolved_dialogue',0)} diálogos · {w.get('unresolved_choice',0)} opciones" if w.get('engine_family')=='Java/libGDX' else '', 
            f"Menús {l.get('native_ui',0)} · Vista {l.get('native_visible',0)}" if self.slug=='Bakin' else '',
            f"Antes: {w.get('pre_dialogues',0)} · Dinámicos {w.get('dynamic_applied',0)} · Nombres {w.get('names_applied',0)}" if self.slug=='Bakin' else '',
            f"Caché inicial {w.get('startup_cache',0)} · Faltas {w.get('pre_misses',0)}" if self.slug=='Bakin' else '',
            f"Escenas {w.get('catalog_scripts',0)} · Leídas {w.get('catalog_scanned',0)}" if self.slug=='Bakin' else '',  
            w.get('archive_error') or w.get('bridge_error') or w['reason'] or l['last_error']) if t)
    def run(self,game,sha,warm,exchange):
        global activos
        self.persist(True)
        if digest(game)!=sha:raise ValueError('CAMBIO')
        if self.slug=='WOLF':
            from wolf_export_runtime import WolfExportAdapter
            ad=WolfExportAdapter(self,game,side,sha,exchange)
        else:
            ad=Adapter(self,game,side,sha,exchange)
        status=None
        if self.slug=='WOLF' and not warm:
            # Sample the launch modifier once, before the progress window.
            # Old 'full'/'30s' configuration still keeps the fast path.
            from wolf_launch import requested_queue_pass
            self.worker['offline_requested']=requested_queue_pass(side,lambda: user.GetAsyncKeyState(0x10))
            self.session['state']='preparing';self.persist(True)
            status=PreparationWindow(self)
        try:
            if self.slug=='WOLF' and not warm:
                from wolf_fast_start import checkpoint
                from wolf_native_startup import PROFILE_EXE
                from wolf_storage import RECEIPT as STORAGE_RECEIPT
                # A normal installed game must open from a verified prepared
                # copy, never re-import/copy all packages or run OPUS here.
                if sha==PROFILE_EXE or (ad.copy/STORAGE_RECEIPT).exists():
                    # Explicit native CSV experiment or opt-in compact storage
                    # require recovery/restore; not the regular fast path.
                    self.worker['fast_ready_state']='special_recovery'
                    ad.prepare()
                    if self.worker['state'] not in ('unsupported','error'):
                        if sha==PROFILE_EXE:
                            ad.work(True,startup=True)
                        else:
                            self.worker['startup_policy']='cached-background'
                            ad.fast_launch=True
                    self.worker['startup_required_recovery_ms']=int((time.monotonic()-self.t0)*1000)
                else:
                    try:
                        ad.prepare_fast(self.startup_deadline)
                    except TimeoutError as exc:
                        self.worker.update(fast_ready_state='deadline_exceeded',preparation_failure='WOLF_ARRANQUE_LIMITE')
                        raise ValueError('WOLF_ARRANQUE_LIMITE') from exc
                    except (ValueError,OSError,TypeError,KeyError,IndexError) as exc:
                        code=str(exc) if isinstance(exc,ValueError) and str(exc).startswith('WOLF_LISTO_') else 'WOLF_LISTO_REINSTALAR'
                        self.worker.update(fast_ready_state='needs_installation',preparation_failure=code)
                        raise ValueError(code) from exc
                    checkpoint(self.startup_deadline)
                from wolf_launch import automatic_queue_pass
                if (not self.worker.get('offline_requested') and getattr(ad,'fast_launch',False)
                        and self.worker.get('state')=='launch_ready' and automatic_queue_pass(side,self.worker)):
                    self.worker.update(offline_requested=True,offline_automatic=True)
                    if status:status.close()
                    status=PreparationWindow(self)
                if (self.worker.get('offline_requested') and getattr(ad,'fast_launch',False)
                        and self.worker.get('state') not in ('unsupported','error')):
                    t=time.monotonic()
                    ad.prepare_all_indexed()
                    self.worker['offline_elapsed_ms']=int((time.monotonic()-t)*1000)
                    # A deliberate wait is outside the normal fast-launch
                    # clock. Still revalidate the prepared copy before play.
                    if self.worker.get('state')=='launch_ready':
                        self.startup_deadline=time.monotonic()+15.0
                        ad.prepare_fast(self.startup_deadline)
                        self.worker['startup_policy']='all-indexed'
                self.persist(True)
            else:
                ad.prepare()
                if warm:
                    ad.work(True)
                    if self.slug=='WOLF' and self.worker['state'] not in ('unsupported','error'):
                        from wolf_archive import legacy_aliases
                        from wolf_fast_start import save_ready
                        try:
                            ad.wolf_alias_sources=legacy_aliases(ad.wolf_source,ad.copy,side,self.worker,basic_folder=ad.wolf_basic_folder)
                            from wolf_archive import legacy_script_aliases
                            ad.wolf_script_alias_sources=legacy_script_aliases(ad.home,ad.copy,side,self.worker,ad.wolf_basic_folder)
                        except (ValueError,OSError,UnicodeError) as exc:self.worker['legacy_path_error']=type(exc).__name__
                        try:
                            if not save_ready(ad):self.worker['fast_ready_state']='not_eligible'
                        except (OSError,ValueError,TypeError,KeyError) as exc:
                            self.worker['fast_ready_state']='needs_installation'
                            self.worker['fast_ready_error']=str(exc) if isinstance(exc,ValueError) and str(exc).startswith('WOLF_LISTO_') else type(exc).__name__
                        from wolf_native_startup import PROFILE_EXE
                        if sha!=PROFILE_EXE and self.worker.get('fast_ready_state')!='saved':
                            raise ValueError('WOLF_LISTO_REINSTALAR')
                    self.session.update(state='prepared')
                    self.persist(True)
                    if self.worker['state']=='error':raise RuntimeError('PREPARACION')
                    return
        finally:
            if status:status.close()
        if self.slug=='WOLF' and self.worker.get('state') in ('unsupported','error'):
            self.worker['preparation_failure']=self.worker.get('reason','')
            raise ValueError(self.worker.get('reason') or 'WOLF_PREPARACION_NO_VERIFICADA')
        user.SetProcessDPIAware()
        keys=Keys();panel=Panel(keys,purple=True)
        env=os.environ.copy()
        if ad.bridge:
            env['IA_BAKIN_SESSION' if self.slug=='Bakin' else 'IA_JS_SESSION']=str(exchange)
            (exchange/'ia-session-v3').touch()
        if ad.java_profile:
            # One private session-scoped standard JVM agent; no modification of game files/JAR.
            agent=exchange/'IA.Java.Native.jar'
            bundled=Path(__file__).with_name(agent.name)
            if not bundled.is_file():raise ValueError('JAVA_AGENTE_AUSENTE')
            ad.prepare_java_presentation()
            atom(agent,bundled.read_bytes());atom(exchange/'java-manifest',java_manifest(ad.java_profile))
            env.pop('IA_JS_SESSION',None);env['IA_JAVA_SESSION']=str(exchange)
            env['JAVA_TOOL_OPTIONS']=(env.get('JAVA_TOOL_OPTIONS','')+' "-javaagent:'+str(agent)+'"').strip()
        if ad.activation:
            ad.prepare_presentation()
            for k in ('APPDOMAIN_MANAGER_ASM','APPDOMAIN_MANAGER_TYPE','IA_BAKIN_SESSION'):env.pop(k,None)
            # Fijar el conjunto inspeccionado antes de activar temporalmente el puente.
            for name,expected in ad.bakin_profile['files'].items():
                if digest(ad.home/'data'/name)!=expected:raise ValueError('BAKIN_COMPONENTE_CAMBIADO')
            if ad.bakin_profile.get('player_source')=='pak':
                player=ad.home/'data'/'bakinplayer.exe'
                if player.exists() and digest(player)!=ad.bakin_profile['player_sha']:raise ValueError('BAKIN_REPRODUCTOR_CAMBIADO')
            if digest(game)!=sha:raise ValueError('BAKIN_LANZADOR_CAMBIADO')
            ad.activation.begin(exchange)
            self.worker['activation']='config_explicita'
        try:
            args=ad.dictionary.launch(env) if ad.dictionary else [str(ad.procgame)]
            if self.slug=='WOLF' and ad.procgame!=game:
                from wolf_launch import native_launch_args
                args+=native_launch_args(ad.copy,ad.wolf_basic_folder,retained=getattr(ad,'wolf_locale_retained',False),prepared=self.worker.get('native_prepared_locales',()))
            launch=lambda:subprocess.Popen(args,cwd=ad.procgame.parent,shell=False,env=env)
            if self.slug=='WOLF':
                fast=getattr(ad,'fast_launch',False) and self.worker.get('fast_ready_state')=='reused'
                if fast:
                    from wolf_fast_start import checkpoint
                    checkpoint(self.startup_deadline)
                self.worker['prelaunch_elapsed_ms']=int((time.monotonic()-self.t0)*1000)
                p=retry_start(launch,seconds=min(8,max(0,self.startup_deadline-time.monotonic())) if fast else 8,onretry=lambda n:self.session.update(launch_retries=n))
                self.worker['process_started_ms']=int((time.monotonic()-self.t0)*1000)
                self.worker['startup_within_15s']=self.worker['process_started_ms']<=15000
            else:p=launch()
        except BaseException:
            if ad.activation:ad.activation.recover()
            raise
        self.session.update(pid=p.pid,state='running',private_copy=ad.procgame!=game)
        vivos={psutil.Process(p.pid)};activos={p.pid}
        if self.slug=='WOLF':
            ad.wolf_running=True
            if ad.procgame!=game:
                from wolf_launch import route_observation
                try:route_observation(next(iter(vivos)).cmdline(),ad.wolf_basic_folder,self.worker)
                except (OSError,psutil.Error):route_observation(None,ad.wolf_basic_folder,self.worker)
        task=None;wolf_window_event=threading.Event()
        def background():
            if self.slug=='WOLF' and getattr(ad,'fast_launch',False):
                # Avoid competing with the game while it loads hundreds of
                # resources. A bounded fallback also supports hidden windows.
                from wolf_launch import background_wait_seconds
                until=time.monotonic()+background_wait_seconds(self.worker)
                self.worker['background_start']='waiting_window'
                while not wolf_window_event.is_set() and not self.done.is_set() and time.monotonic()<until:
                    wolf_window_event.wait(.2)
                if self.done.is_set():return
                self.worker['background_start']='window_ready' if wolf_window_event.is_set() else 'bounded_fallback'
            ad.work()
        if self.slug!='WOLF' or getattr(ad,'fast_launch',False) or background_needed(self.worker):
            task=threading.Thread(target=background,daemon=True);task.start()
        elif self.worker['state']!='unsupported' and self.worker['state']!='error':self.worker['state']='resources'
        refresh=0;l=self.live;config_restored=False;child_deadline=time.monotonic()+90;wolf_probe_started=False;wolf_probe_next=0.0;wolf_probe_count=0;wolf_locale_next=0;wolf_locale_grace=0;wolf_active_pid=p.pid;wolf_f10_down=False;wolf_f10_last=0.0
        try:
            while True:
                win32gui.PumpWaitingMessages()
                if self.slug=='WOLF' and ad.procgame!=game and time.monotonic()>=wolf_locale_next:
                    from wolf_launch import locale_observation
                    locale_observation(ad.copy,ad.wolf_basic_folder,self.worker)
                    wolf_locale_next=time.monotonic()+2
                if time.monotonic()>=refresh:
                    refresh=time.monotonic()+.12
                    for q in list(vivos):
                        try:
                            if not q.is_running():vivos.discard(q);continue
                            for ch in q.children(recursive=True):
                                try:
                                    exe=Path(ch.exe()).resolve()
                                    if exe.is_relative_to(game_dir) or (ad.java_profile and exe.name.lower() in ('java.exe','javaw.exe')):
                                        vivos.add(ch)
                                        if self.slug=='Bakin' and exe.name.lower()=='bakinplayer.exe':
                                            self.session['player_ready']=True
                                except (OSError,psutil.Error):pass
                        except psutil.Error:vivos.discard(q)
                    activos={q.pid for q in vivos}
                    if self.slug=='WOLF' and ad.procgame!=game and wolf_active_pid not in activos:
                        from wolf_launch import route_observation
                        for q in list(vivos):
                            if q.pid==wolf_active_pid:continue
                            try:
                                if Path(q.exe()).resolve()!=ad.procgame.resolve() or q.create_time()<self.common['started_unix']-1:continue
                                wolf_active_pid=q.pid;self.session['pid']=q.pid;wolf_probe_started=False;wolf_locale_grace=0
                                route_observation(q.cmdline(),ad.wolf_basic_folder,self.worker)
                                self.worker['native_restarted']=True
                                try:
                                    from wolf_launch import remember_native_folder
                                    remember_native_folder(ad.home,ad.copy,side,sha,self.worker.get('native_route_requested'),self.worker.get('native_prepared_locales',()))
                                except (OSError,ValueError):self.worker['native_locale_receipt']='unavailable'
                                break
                            except (OSError,psutil.Error):continue
                    if not vivos and ad.activation and not self.session.get('player_ready'):
                        # El lanzador dura poco. Solo aceptar al reproductor de esta carpeta y esta sesión.
                        for child in psutil.process_iter():
                            try:
                                if child.name().lower()!='bakinplayer.exe' or Path(child.exe()).resolve()!=ad.procgame.parent/'data'/'bakinplayer.exe':continue
                                if ad.dictionary:
                                    if not any(str(ad.dictionary.ready).casefold() in a.casefold() for a in child.cmdline() if a.startswith('/TMP=')):continue
                                else:
                                    marker=exchange/'bridge-pid'
                                    if not marker.is_file() or marker.read_text('ascii').strip()!=str(child.pid):continue
                                vivos.add(child);activos.add(child.pid);self.session['player_ready']=True;break
                            except (OSError,psutil.Error):pass
                    if ad.java_profile and not self.session.get('java_ready'):
                        marker=exchange/'bridge-pid'
                        try:
                            pid=int(marker.read_text('ascii').strip())
                            candidate=psutil.Process(pid)
                            path=Path(candidate.exe()).resolve()
                            # Marker only comes from the class-hash-verified agent in this session.
                            if candidate.create_time()>=self.common['started_unix']-3 and (path.is_relative_to(game_dir) or path.name.lower() in ('java.exe','javaw.exe')):
                                vivos.add(candidate);activos.add(pid);self.session['java_ready']=True
                        except (OSError,ValueError,psutil.Error):pass
                    if ad.activation and not config_restored and (exchange/'bridge-boot').is_file():
                        ad.activation.restore_config();config_restored=True
                        self.worker['activation']='config_restaurada'
                    if not vivos:
                        if self.slug=='WOLF' and ad.procgame!=game:
                            from wolf_launch import locale_observation,route_observation
                            locale_observation(ad.copy,ad.wolf_basic_folder,self.worker)
                            # Native restart may already have consumed NextBoot.
                            # Wait briefly for the same exact private executable,
                            # regardless of the optional config's current value.
                            if not wolf_locale_grace:wolf_locale_grace=time.monotonic()+2
                            for child in psutil.process_iter(['name']):
                                if (child.info['name'] or '').casefold()!=game.name.casefold():continue
                                try:
                                    if child.pid!=wolf_active_pid and Path(child.exe()).resolve()==ad.procgame.resolve() and child.create_time()>=self.common['started_unix']-1:
                                        vivos.add(child);activos.add(child.pid);wolf_active_pid=child.pid
                                        self.session['pid']=child.pid;wolf_probe_started=False;wolf_locale_grace=0
                                        try:route_observation(child.cmdline(),ad.wolf_basic_folder,self.worker)
                                        except (OSError,psutil.Error):route_observation(None,ad.wolf_basic_folder,self.worker)
                                        self.worker['native_restarted']=True
                                        try:
                                            from wolf_launch import remember_native_folder
                                            remember_native_folder(ad.home,ad.copy,side,sha,self.worker.get('native_route_requested'),self.worker.get('native_prepared_locales',()))
                                        except (OSError,ValueError):self.worker['native_locale_receipt']='unavailable'
                                        break
                                except (OSError,psutil.Error):pass
                            if vivos or time.monotonic()<wolf_locale_grace:
                                self.persist();time.sleep(.1);continue
                        if ((ad.activation and not self.session.get('player_ready')) or (ad.java_profile and not self.session.get('java_ready'))) and time.monotonic()<child_deadline:
                            self.persist();time.sleep(.1);continue
                        self.game_exited.set();break
                try:
                    h=ventana();r=rect(h) if h else None
                    hot=keys.read(panel.hwnd if r else None)
                    if self.slug=='WOLF':
                        l['foreground_checks']=l.get('foreground_checks',0)+int(bool(h))
                        # WM_HOTKEY can be consumed by a game in exclusive
                        # input mode. Edge-sample F10 only while its own
                        # verified window is focused; never global logging.
                        down=bool(r and user.GetAsyncKeyState(121)&0x8000)
                        if down and not wolf_f10_down and 121 not in hot:
                            hot=set(hot);hot.add(121);l['f10_poll_fallback']=l.get('f10_poll_fallback',0)+1
                        # Suppress duplicate registered hotkey while held.
                        elif down and wolf_f10_down and 121 in hot:
                            hot=set(hot)-{121}
                        wolf_f10_down=down
                        l['f10_registered']=121 in keys.registered
                        if 121 in hot:
                            now=time.monotonic()
                            if now-wolf_f10_last<.12:hot=set(hot)-{121}
                            else:wolf_f10_last=now
                    if r:
                        if not self.session['window_ready'] and self.slug=='WOLF':
                            self.worker['game_window_ready_ms']=int((time.monotonic()-self.t0)*1000)
                            self.worker['window_within_15s']=self.worker['game_window_ready_ms']<=15000
                            wolf_window_event.set()
                        self.session['window_ready']=True
                        if self.slug=='WOLF' and not wolf_probe_started and wolf_probe_count<8 and time.monotonic()>=wolf_probe_next and ad.procgame!=game and ad.wolf_probe_pairs:
                            wolf_probe_started=True;wolf_probe_count+=1;wolf_probe_next=time.monotonic()+12
                            def check_wolf_memory(pid=wolf_active_pid):
                                nonlocal wolf_probe_started
                                try:
                                    from wolf_runtime import probe
                                    report=probe(pid,ad.procgame,list(ad.wolf_probe_pairs),cursor=getattr(ad,'wolf_probe_cursor',None),profile=getattr(ad,'wolf_exe_profile',None))
                                    if pid==wolf_active_pid:
                                        self.worker['native_memory_probe']=report
                                        self.worker['native_memory_observations']=self.worker.get('native_memory_observations',0)+1
                                        self.worker['native_memory_target_max']=max(self.worker.get('native_memory_target_max',0),report.get('target',0))
                                finally:wolf_probe_started=False
                            threading.Thread(target=check_wolf_memory,daemon=True).start()
                        if 121 in hot:self.detail=not self.detail;l['f10']+=1
                    if r:
                        visible=panel.show(self.panel() if self.detail else 'IA Traductora | '+self.worker.get('engine_family',self.slug)+' | F10',r,detail=self.detail)
                        if self.slug=='WOLF':
                            l['panel_attempts']=l.get('panel_attempts',0)+1
                            l['panel_successes']=l.get('panel_successes',0)+int(bool(visible))
                            l['panel_paints']=panel.hits;l['panel_paint_error']=panel.err
                        l['panel_visible']=bool(visible and self.detail)
                        l['badge_visible']=bool(visible and not self.detail)
                    else:panel.hide();l['panel_visible']=False;l['badge_visible']=False
                    if hot:self.persist(True)
                except Exception as e:l['last_error']='F10_'+type(e).__name__;panel.hide()
                self.persist();time.sleep(.025)
        finally:
            keys.read(None);self.done.set();panel.hide()
            final_window=None
            if self.slug=='WOLF' and self.game_exited.is_set():
                self.session['state']='finalizing';self.persist(True)
                final_window=PreparationWindow(self)
            if task is not None:
                if self.slug=='WOLF' and self.game_exited.is_set():
                    # Keep the session lock while verified static resources
                    # and the local memory checkpoint finish. Never launch a
                    # second process into a copy that is still being written.
                    self.worker['postexit_state']='finalizing'
                    self.persist(True)
                    while task.is_alive():
                        task.join(1)
                        if task.is_alive():self.persist()
                    self.worker['postexit_state']='pending' if self.worker.get('deferred_static_files') else 'finished'
                else:task.join(5)
                if task.is_alive():self.game_exited.clear()
            l['panel_visible']=False;l['badge_visible']=False
            self.session.update(exit_code=str(p.poll()))
            if ad.activation:
                try:
                    ad.activation.recover()
                    self.worker['activation']='restaurada'
                except (OSError,ValueError):
                    self.worker['activation']='restauracion_pendiente'
            if ad.java_profile and not l['connected']:
                self.worker.update(state='unconfirmed',reason=self.worker.get('bridge_error') or ('JAVA_SIN_RENDERIZADOR' if self.worker.get('bridge_boot') else 'JAVA_SIN_PREMAIN'))
            if ad.bridge and not l['connected'] and self.worker.get('reason','') in ('','BAKIN_ESPERANDO_CATALOGO'):self.worker['reason']=self.slug.upper()+'_SIN_PUENTE'
            if self.slug=='WOLF' and ad.procgame!=game and self.game_exited.is_set() and p.poll() is not None and (task is None or not task.is_alive()):
                from wolf_storage import compact_assets,storage_mode,support_bundle
                from wolf_fast_start import save_ready
                try:
                    if getattr(ad,'fast_launch',False) and not ad.docs:
                        self.worker['fast_ready_state']='reused'
                    elif not save_ready(ad):self.worker['fast_ready_state']='not_eligible'
                except (OSError,ValueError,TypeError,KeyError) as e:self.worker['fast_ready_state']='needs_installation'
                # The support ZIP snapshots the files on disk. Persist the
                # actual worker/exit counts first, after the final join.
                self.persist(True)
                try:
                    if ad.docs:self.worker.update(support_bundle(ad,side))
                except (OSError,ValueError,UnicodeError,RuntimeError) as e:self.worker['diagnostic_bundle_state']='unavailable_'+type(e).__name__
                try:
                    self.worker['storage_mode']=storage_mode(side)
                    if self.worker['storage_mode']=='compact':
                        # The session lock is still held; never remove assets
                        # if another process from this copy remains running.
                        active=False
                        for q in psutil.process_iter(['name']):
                            try:
                                if Path(q.exe()).resolve().is_relative_to(ad.copy.resolve()):active=True;break
                            except psutil.AccessDenied:
                                if (q.info['name'] or '').casefold()==game.name.casefold():active=True;break
                            except (OSError,psutil.Error):pass
                        if not active:self.worker['storage_reclaimed_bytes']=compact_assets(ad.home,ad.copy)
                        else:self.worker['storage_state']='in_use'
                except (OSError,ValueError,UnicodeError) as e:self.worker['storage_state']='preserved_'+type(e).__name__
            self.session['state']='exited'
            self.persist(True)
            if self.slug=='WOLF':
                try:
                    from wolf_diagnostics import write_session_fallos
                    write_session_fallos(ad)
                except (OSError,ValueError,TypeError,KeyError,AttributeError):self.worker['local_session_report_error']='IO'
            if final_window:final_window.close()


def main(args):
    # WOLF-only, opt-in preview. Called from the installer with the worker
    # itself in a fresh private temp directory. Never writes to the game.
    if args[:1]==['--wolf-dx8-preview']:
        if len(args)!=2:return 1
        home=Path(args[1])
        if not home.is_absolute() or not safe(root) or not safe(home) or not home.is_dir() or root.is_relative_to(home):return 1
        from wolf_archive import open_dx8_report
        report=open_dx8_report(home)
        with (root/'wolf-dx8-preview.json').open('x',encoding='utf8') as f:
            json.dump(report,f,ensure_ascii=True,separators=(',',':'))
        return 0
    warm=args[:1]==['--preparar']
    nombre,sha,perfil=args[1:] if warm else args
    if Path(nombre).name!=nombre or ':' in nombre or not nombre.lower().endswith('.exe') or nombre.lower().endswith('ia.exe'):raise ValueError('EXE')
    if perfil not in PROFILES or side.name!=PROFILES[perfil][1] or not safe(side) or not safe(root):raise ValueError('MOTOR')
    wolf=perfil=='WOLF RPG';attempts=0;launch_clock=time.monotonic()
    # The Go launcher timestamps the click before its executable integrity
    # checks and before the one-file worker bootstrap. Keep the genuine wall
    # timing separate from the bounded in-worker preparation.
    click_offset=0.0
    if wolf and not warm:
        try:
            delta=time.time()-int(os.environ.get('IA_WOLF_CLICK_MS','0'))/1000
            if 0<=delta<=300:click_offset=delta
        except (TypeError,ValueError,OverflowError):pass
    def note(n):
        nonlocal attempts
        attempts=max(attempts,n)
        if wolf and not warm:
            try:old=json.loads((side/'session.json').read_text('utf8'))
            except (OSError,ValueError):return
            if is_owned_launch(old,sha,Path(sys.executable),nombre,psutil.Process,include_finalizing=True):
                focus_preparation(int(old['worker_pid']))
                if old.get('state')!='finalizing':raise SessionActive()
    lockpath=side/'sesion.lock'
    try:
        with session_lock(lockpath,seconds=15 if wolf and not warm else 12 if wolf else 0,onretry=note):
            s=Session(perfil,sha)
            if wolf:
                if not warm:
                    s.t0=launch_clock-click_offset;s.startup_deadline=launch_clock+15.0
                    s.worker['launcher_boot_ms']=int(click_offset*1000)
                    s.worker['preparation_limit_ms']=15000
                s.session.update(lock_retries=attempts,worker_pid=os.getpid(),worker_started=psutil.Process().create_time(),mode='warm' if warm else 'play')
                if not write('launch',{**s.common,'state':'acquired','attempts':attempts,'launch_id':os.environ.get('IA_WOLF_START_ID',''),'schema':'ia-wolf-launch-v1'}):return 1
            try:
                with tempfile.TemporaryDirectory(dir=None if perfil=='RPG Bakin' else side,prefix='ia-sesion-',ignore_cleanup_errors=True) as td:
                    s.run(game_dir/nombre,sha,warm,Path(td))
            except Exception as e:
                s.error('INICIO',e);s.session.update(state='error');s.persist(True)
                if wolf:write('launch',{**s.common,'state':'error','reason':s.worker['reason'],'attempts':attempts,'launch_id':os.environ.get('IA_WOLF_START_ID',''),'schema':'ia-wolf-launch-v1'})
                return 1
    except SessionActive:return 0
    except OSError as e:
        if not wolf:raise
        # A second click during a session must not overwrite the current worker
        # status or spawn a second game. Verify PID/EXE/start before treating it as active.
        try:
            old=json.loads((side/'session.json').read_text('utf8'))
            pid=int(old['pid']);proc=psutil.Process(pid)
            loc=Path(proc.exe()).resolve()
            if old.get('game_sha')==sha[:12] and old.get('state')=='running' and proc.create_time()>=old['started_unix']-3 and loc in ((game_dir/nombre).resolve(),(side/'juego'/nombre).resolve()):
                return 0
        except (OSError,ValueError,KeyError,psutil.Error):pass
        write('launch',{'revision':'nativo-v4.37','game_sha':sha[:12],'started_unix':int(time.time()),'state':'error','reason':'SESION_BLOQUEADA' if transient(e) else 'SESION_ACCESO','winerror':getattr(e,'winerror',0),'attempts':attempts,'launch_id':os.environ.get('IA_WOLF_START_ID',''),'schema':'ia-wolf-launch-v1'})
        return 1
    return 0
if __name__=='__main__':
    try:result=main(sys.argv[1:])
    except Exception:result=1
    sys.exit(result)



