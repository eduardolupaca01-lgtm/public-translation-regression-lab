"""Sesiones separadas de la instalación original. Sin capturas ni entrada de teclado."""
import base64,hashlib,json,os,re,shutil,stat,tempfile,time,threading,sqlite3,subprocess
from pathlib import Path
from collections import deque,defaultdict,Counter
from wolf_text import Resource, translation_role, DISPLAY_CALL_LOCALE_CORES, verified_display_call_map, npc_script_parts
from wolf_bank import WolfBank, ACTOR, AT_ACTOR, COLON_ACTOR, actor_name_is_generic
from wolf_memory import content_identity
from wolf_archive import archives, obtain, apply_export, install_catalogs, alternate_dx8, packed_english_locale, same_export_maps
from wolf_catalog import ExternalCatalog, catalog_kind, opening_slots
from wolf_launch import startup_mode, preparation_budget, native_basic_folder, verify_native_basic, NATIVE_CORE, paired_english_folders, retained_native_folder, remember_native_folder, check_private_locale
from regiones import Locale,Visible
from memoria import Bank,SPEAKER,pieces
from bakin_texto import BakinBank,LABELS,JP,protected
from calidad_ja import CHOICE_JA,COUNTERS_JA,target_noise
from bakin_dic import DictionarySession
from bakin_inicio import Activation, recognize, runtime_manifest
from bakin_espacio import cleanup
from java_probe import inspect_game,manifest as java_manifest,catalog as java_catalog,TYPING,TEXTRA
from java_text import JavaBank,JAVA_UI,MARKUP
def safe(path):
    s=path.lstat()
    return not (stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)
def digest(path):
    if not safe(path):raise ValueError('RUTA')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def atom(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name);f.write(data)
    try:tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)
def clone(src,dst,exe,sha,wolf_media_report=None):
    receipt=dst/'.ia-copia-3'
    if dst.exists():
        if not safe(dst) or not safe(receipt) or receipt.read_text()!=sha or digest(dst/exe)!=sha:raise ValueError('COPIA_DISTINTA')
        return
    temp=Path(tempfile.mkdtemp(dir=dst.parent))
    try:
        for folder,sub,files in os.walk(src,followlinks=False):
            parent=Path(folder)
            if parent==src:
                sub[:]=[d for d in sub if not d.lower().startswith(('ia traductora','.instalar-','.git'))]
                files=[n for n in files if not n.lower().endswith(' ia.exe') and not n.startswith('.ia-')]
            if any(not safe(parent/n) for n in sub+files):raise ValueError('ENLACE')
            target=temp/parent.relative_to(src);target.mkdir(exist_ok=True)
            for name in files:
                if wolf_media_report is None:shutil.copyfile(parent/name,target/name)
                else:
                    from wolf_storage import copy_game_file
                    copy_game_file(parent/name,target/name,(parent/name).relative_to(src),wolf_media_report)
        if digest(temp/exe)!=sha:raise ValueError('COPIA')
        (temp/'.ia-copia-3').write_text(sha)
        temp.rename(dst)
    finally:
        if temp.exists():shutil.rmtree(temp)
def nw_setup(source,copy,adapter):
    f=source/'package.json'
    if not (source/'nw.dll').is_file() or not f.is_file() or f.stat().st_size>1<<20:return False
    cfg=json.loads(f.read_bytes().decode('utf-8-sig'))
    if type(cfg)!=dict or cfg.get('nodejs') is False or 'inject_js_end' in cfg or 'inject-js-end' in cfg:return False
    main=str(cfg.get('main','')).removeprefix('./')
    if not re.fullmatch(r'[\w./ -]+\.html?',main,re.I) or not (source/main).resolve().is_relative_to(source) or not (source/main).is_file():return False
    hook='ia-traductora-dom-v3.js'
    if (source/hook).exists():return False
    cfg['inject_js_end']=hook
    dst=copy/'package.json'
    payload=json.dumps(cfg,ensure_ascii=False,indent=2).encode()
    if dst.read_bytes() not in (f.read_bytes(),payload):raise ValueError('MANIFIESTO_DISTINTO')
    if (copy/hook).exists() and digest(copy/hook)!=digest(adapter):raise ValueError('ADAPTADOR_DISTINTO')
    atom(copy/hook,adapter.read_bytes());atom(dst,payload)
    return True
def candidates(folder,slug,basic_folder='BasicData'):
    if slug=='WOLF':
        yield folder/'Data'/basic_folder/'CommonEvent.dat'
        for name in ('DataBase.dat','CDataBase.dat','SysDatabase.dat'):
            p=folder/'Data'/basic_folder/name
            if p.is_file():yield p
        d=folder/'Data/MapData'
        if d.is_dir() and safe(d):yield from sorted(d.glob('*.mps'))[:2048]
    if slug=='JavaScript':
        for sub in ('','www','data','assets','resources','resources/app','resources/app/assets','www/data'):
            for lang in ('','locales','i18n','lang','language'):
                d=folder/sub/lang
                if not d.is_dir() or not d.resolve().is_relative_to(folder) or not safe(d):continue
                for f in sorted(d.iterdir())[:3000]:
                    if re.fullmatch(r'(?:en(?:-us)?|ja(?:-jp)?|messages|dialogue?s?|ui|choices|strings|localization|scenes?|chapter\d+|scene\d+)\.json|(?:main|index)\.html?',f.name,re.I):yield f
def decode(s):return base64.b64decode(s,validate=True).decode('utf8')
def encode(s):return base64.b64encode(s.encode('utf8')).decode('ascii')
class Adapter:
    def __init__(self,s,game,side,sha,exchange):
        self.s=s;self.game=game;self.home=game.parent;self.side=side;self.sha=sha;self.exchange=exchange
        self.slug=s.slug;self.worker=s.worker;self.live=s.live
        self.copy=side/'juego';self.wolf_locale_sources={};self.wolf_source=self.home;self.wolf_catalog_source=None;self.procgame=game;self.bridge=False;self.wolf_running=False;self.wolf_doc_misses={};self.wolf_doc_fit={};self.wolf_doc_partial={};self.wolf_doc_lookup={};self.wolf_probe_pairs=[];self.wolf_deferred=set();self.wolf_content_id=sha;self.wolf_keys=set();self.wolf_all_static=set();self.wolf_coverage_next=0;self.wolf_audit_only={};self.wolf_resume_fit={};self.wolf_disk_verified=set();self.wolf_script_alias_sources=set()
        self.wolf_ascii=sha=='4672342c2abbc3d4d352908b79ccf0bcbd790c0f55a7d3b2159eee2cd8fae2bd'
        if self.slug=='WOLF':
            mode=side/'wolf-layout.txt'
            if mode.is_file() and safe(mode) and mode.stat().st_size<64:
                value=mode.read_text('ascii').strip();self.wolf_ascii={'ascii':True,'unicode':False}.get(value,self.wolf_ascii)
            self.worker['accent_mode']='ascii-display' if self.wolf_ascii else 'auto-codec'
            policy=side/'wolf-preparation.txt'
            self.wolf_policy='auto'
            if policy.is_file() and safe(policy) and policy.stat().st_size<64:
                value=policy.read_text('ascii').strip()
                if value in ('cached','fast','30s','full'):self.wolf_policy='auto' if value in ('30s','full') else value
            self.wolf_full=self.wolf_policy=='full'
            self.worker['startup_policy']=self.wolf_policy
        self.docs={};self.ready={};self.slots=defaultdict(list)
        self.answers={};self.read=0;self.read_foreground=0;self.high_requested=set();self.urgent=deque();self.priority=deque();self.visible=deque();self.foreground=deque();self.foreground_ids=set();self.layouts=deque();self.waiting=set();self.pending=deque();self.dirty=set()
        self.bank=None;self.dictionary=None;self.activation=None;self.bakin_profile=None;self.bakin_rejection="";self.java_profile=None;self.java_scan=None;self.java_queued=set();self.java_audited=set()
        self.java_order=[];self.java_positions={};self.java_focus=None;self.java_last_ahead=None
        self.java_ahead=deque();self.java_presented=set();self.java_resolved=set();self.java_names=set()
        self.worker.update(files=0,skipped=0,indexed=0,messages=0,choices=0,filtered=0,compressed_maps=0,pending=0)
    def prepare(self):
        if self.slug=='Bakin':
            # El complemento de proyecto se distribuye por separado. La mera presencia de un archivo no lo activa.
            adapter=Path(__file__).with_name('IATraductoraBakin.cs')
            dst=self.side/adapter.name
            probe_detail={}
            self.bakin_profile,self.bakin_rejection=recognize(self.home/'data',self.sha,digest,self.game,self.side.parent/'bakin-activacion-v4.json',probe_detail)
            if probe_detail:self.worker['probe']=probe_detail
            if self.bakin_profile:
                profile=self.bakin_profile
                self.worker.update(runtime_version=profile['version'],language_hint=profile['lang'],runtime_verified=profile.get('mode')!='contrato',runtime_mode=profile.get('mode','huella'))
                for key in ('launcher_arch','player_arch','engine_arch','common_arch','launcher_kind','launcher_version','player_source','pak_kind','config_source'):
                    if key in profile:self.worker['runtime_'+key]=profile[key]
                import psutil
                old=self.side.parent/('bakin-juego-'+self.sha[:16])
                for proc in psutil.process_iter(['name']):
                    if (proc.info['name'] or '').lower() not in (self.game.name.lower(),'bakinplayer.exe'):continue
                    try:loc=Path(proc.exe()).resolve()
                    except (psutil.NoSuchProcess,psutil.ZombieProcess):continue
                    except psutil.AccessDenied:raise ValueError('BAKIN_CERRAR_JUEGO')
                    if loc.is_relative_to(self.home) or loc.is_relative_to(old):raise ValueError('BAKIN_CERRAR_JUEGO')
                self.activation=Activation(self.home,self.side.parent,digest,atom,safe,profile['config'])
                self.activation.recover()
                if self.activation.current_config_hash()!=profile['config']:
                    self.worker.update(state='unsupported',reason='BAKIN_CONFIG_DISTINTA');self.activation=None;return
                self.worker.update(state='ordenando',reason='')
                try:
                    freed,kept=cleanup(self.home,self.side,self.game,self.sha,digest,safe)
                    self.worker.update(reclaimed_bytes=freed,preserved_files=kept)
                except (OSError,ValueError) as e:
                    self.worker['cleanup_error']='RESPALDO_CONSERVADO'
                if profile.get('mode')!='contrato':self.dictionary=DictionarySession(self,digest,safe,atom)
                else:self.worker.update(dictionary_mode=False,catalog_status='esperando')
                self.bridge=True;self.worker.update(state='waiting',reason='BAKIN_ESPERANDO_CATALOGO',catalog_status='esperando',managed=True)
            else:
                if not dst.exists():atom(dst,adapter.read_bytes())
                self.bridge=True;self.worker.update(state='waiting',reason='BAKIN_SIN_CONFIRMAR',runtime_verified=False,profile_reason=self.bakin_rejection)
            return
        if self.slug=='WOLF':
            # The actual launch directory owns its language configuration.
            # An existing private Game.ini may reflect a language change made in-game.
            launch_root=self.copy if getattr(self,'copy',None) is not None and self.copy.exists() else self.home
            try:
                if paired_english_folders(self.home):
                    self.wolf_basic_folder,selection=retained_native_folder(self.home,launch_root,self.side,self.sha)
                else:
                    self.wolf_basic_folder=native_basic_folder(launch_root)
                    selection='game_config' if native_basic_folder(launch_root,None) is not None else 'default'
                self.worker['native_locale_selection']=selection
                self.wolf_locale_retained=selection in ('retained_selection','legacy_selected_export')
                if self.wolf_basic_folder!='BasicData':
                    if not packed_english_locale(self.home,self.wolf_basic_folder):
                        if archives(self.home) or alternate_dx8(self.home):raise ValueError('WOLF_BASIC_PAQUETE_NO_VERIFICADO')
                        verify_native_basic(self.home,self.wolf_basic_folder,private=launch_root if launch_root!=self.home else None)
                self.worker['native_basic_folder']=self.wolf_basic_folder
                self.worker['native_basic_mode']='default' if self.wolf_basic_folder=='BasicData' else 'game_selected_packed_en' if packed_english_locale(self.home,self.wolf_basic_folder) else 'game_selected_loose'
            except (ValueError,OSError,IndexError,RecursionError) as exc:
                reason=str(exc) if isinstance(exc,ValueError) and str(exc).startswith('WOLF_BASIC_') else 'WOLF_BASIC_ESTRUCTURA'
                self.worker.update(state='unsupported',reason=reason,native_status='locale_unverified');return
            variant=alternate_dx8(self.home)
            if variant and not archives(self.home):
                # The alternate pack is never imported or modified. Only
                # allow independently recognized loose core resources.
                common=self.home/'Data/BasicData/CommonEvent.dat'
                mapdir=self.home/'Data/MapData'
                def header(p,signature):
                    try:
                        if not p.is_file() or not safe(p):return False
                        with p.open('rb') as f:return f.read(len(signature))==signature
                    except OSError:return False
                valid_common=(common.parent.is_dir() and safe(common.parent) and header(common,b'\0W\0\0OL'))
                valid_map=(mapdir.is_dir() and safe(mapdir) and any(header(p,bytes(10)+b'WOLFM\0') for p in sorted(mapdir.glob('*.mps'))[:2048]))
                if not valid_common or not valid_map:
                    self.worker.update(state='unsupported',reason='WOLF_PAQUETE_ALTERNATIVO_SIN_RECURSOS',archive_formats=variant,archive_phase='alternate_extension',native_status='no_verified_renderer')
                    return
            self.wolf_content_id=content_identity(self.home,self.sha,self.wolf_basic_folder)
            self.worker['content_sha']=self.wolf_content_id[:12]
            pair=paired_english_folders(self.home)
            related=['BasicData',*pair]
            if packed_english_locale(self.home,self.wolf_basic_folder):related.append(self.wolf_basic_folder)
            if self.wolf_basic_folder=='BasicData' and not pair:
                related.extend(f for f in ('BasicData_EN','R18_BasicData_EN') if packed_english_locale(self.home,f))
            self.wolf_related_content=tuple(dict.fromkeys(content_identity(self.home,self.sha,f) for f in related if f!=self.wolf_basic_folder)) if self.wolf_basic_folder in related else ()
            from wolf_catalog import legacy_evtext_contract
            if legacy_evtext_contract(self.home,self.wolf_basic_folder):
                old=content_identity(self.home,self.sha,self.wolf_basic_folder,include_legacy_evtext=False)
                if old!=self.wolf_content_id:self.wolf_related_content=tuple(dict.fromkeys((*self.wolf_related_content,old)))
            if (self.home/'Data'/'EventCSV').is_dir():
                old=content_identity(self.home,self.sha,self.wolf_basic_folder,include_event_csv=False)
                if old!=self.wolf_content_id:self.wolf_related_content=tuple(dict.fromkeys((*self.wolf_related_content,old)))
            if archives(self.home,self.wolf_basic_folder):
                try:
                    self.worker.update(state='archive_import',reason='')
                    self.s.persist(True)
                    provider=Path(__file__).with_name('UberWolfCli.exe')
                    config_root=launch_root if native_basic_folder(launch_root)==self.wolf_basic_folder else None
                    self.wolf_source=obtain(self.home,self.side,self.game,provider,self.worker,basic_folder=self.wolf_basic_folder,config_root=config_root)
                    clone(self.home,self.copy,self.game.name,self.sha,self.worker if self.slug=='WOLF' else None)
                    from wolf_storage import restore_assets
                    try:self.worker["storage_restored_bytes"]=restore_assets(self.home,self.copy)
                    except OSError as e:raise ValueError("ALMACEN_RESTAURAR") from e
                    from wolf_catalog import verified_evtext_contract
                    verified_reader=(self.home/'Data'/'Evtext.wolf').is_file() and verified_evtext_contract(self.wolf_source,self.wolf_basic_folder)
                    apply_export(self.home,self.copy,self.wolf_source,self.wolf_basic_folder,retain_verified=verified_reader)
                    self.wolf_locale_sources={self.wolf_basic_folder:self.wolf_source}
                    # A native restart may pick either exact English split archive.
                    # Keep them as distinct native folders, never copy one edition
                    # on top of the other. Shared map inputs must be identical.
                    companions={}
                    if self.wolf_basic_folder in ('BasicData',*pair):
                        for folder in pair:
                            if folder==self.wolf_basic_folder:continue
                            detail={};self.worker['native_companion_preparing']=folder;self.s.persist(True)
                            try:
                                other=obtain(self.home,self.side,self.game,provider,detail,basic_folder=folder,config_root=None)
                                same_export_maps(self.wolf_source,other)
                                apply_export(self.home,self.copy,other,folder,basic_only=True)
                                check_private_locale(self.copy,folder)
                                self.wolf_locale_sources[folder]=other;companions[folder]='validated'
                            except (OSError,ValueError,subprocess.TimeoutExpired,RuntimeError) as ex:
                                companions[folder]=str(ex) if isinstance(ex,ValueError) and re.fullmatch(r'ARCHIVO_[A-Z_]+|WOLF_BASIC_[A-Z_]+',str(ex)) else type(ex).__name__
                    self.worker.pop('native_companion_preparing',None)
                    self.worker['native_companion_status']=companions
                    self.worker['native_prepared_locales']=list(self.wolf_locale_sources)
                    if pair and self.wolf_basic_folder in ('BasicData',*pair):
                        try:remember_native_folder(self.home,self.copy,self.side,self.sha,self.wolf_basic_folder,self.wolf_locale_sources)
                        except (ValueError,OSError):self.worker['native_locale_receipt']='unavailable'
                    self.wolf_catalog_source=install_catalogs(self.home,self.copy,self.side,self.worker,verified_reader=verified_reader)
                    self.worker.update(archive_phase='private_resources',native_status='archive_render_unverified')
                except (OSError,ValueError,subprocess.TimeoutExpired,RuntimeError) as ex:
                    if isinstance(ex,ValueError) and str(ex).startswith('ALMACEN_'):raise
                    code=str(ex) if isinstance(ex,ValueError) and re.fullmatch(r'ARCHIVO_[A-Z_]+',str(ex)) else type(ex).__name__
                    self.worker.update(state='unsupported',reason='WOLF_PAQUETE_CERRADO',archive_error=code,native_status='no_verified_renderer');return
            if not any(p.is_file() and safe(p) for p in candidates(self.wolf_source,self.slug,self.wolf_basic_folder)):
                self.worker.update(state='unsupported',reason='WOLF_SIN_RECURSOS_COMPATIBLES',native_status='no_verified_renderer');return
        if self.slug=='JavaScript':
            self.java_profile,why=inspect_game(self.game)
            if self.java_profile:
                self.bridge=True
                self.worker.update(state='waiting',reason='JAVA_ESPERANDO_REPRODUCTOR',engine_family='Java/libGDX',runtime_mode='contrato_glyph_textra' if any(x in self.java_profile['verified'] for x in (TYPING,TEXTRA)) else 'contrato_glyph_layout',runtime_verified=False,catalog_status='esperando',java_jar=self.java_profile['main'].name)
                return
            self.worker['java_probe']=why
        if self.slug=='JavaScript' and not (self.home/'package.json').exists() and not any(p.suffix.lower()=='.json' for p in candidates(self.home,self.slug)):
            self.worker.update(state='unsupported',reason='JS_SIN_RECURSOS_EXTERNOS');return
        self.worker.update(state='copy')
        clone(self.home,self.copy,self.game.name,self.sha,self.worker if self.slug=='WOLF' else None)
        if self.slug=='WOLF' and not archives(self.home,self.wolf_basic_folder):
            if native_basic_folder(self.copy)!=self.wolf_basic_folder:raise ValueError('WOLF_BASIC_CAMBIO')
            from wolf_storage import restore_assets
            self.worker['storage_restored_bytes']=restore_assets(self.home,self.copy)
        if self.slug=='JavaScript':
            self.bridge=nw_setup(self.home,self.copy,Path(__file__).with_name('nativo.js'))
        self.procgame=self.copy/self.game.name;self.worker.update(state='index')
    def prepare_presentation(self):
        # Snapshot efímero de las claves de memoria existentes, sin modificar la base.
        # También permite que los menús básicos funcionen antes de arrancar OPUS.
        if self.slug!='Bakin' or not self.activation:return
        atom(self.exchange/'runtime-manifest',runtime_manifest(self.bakin_profile))
        helper=Path(__file__).with_name('IA.Bakin.Harmony.dll')
        if helper.is_file() and safe(helper) and helper.stat().st_size<=8<<20:
            atom(self.exchange/'IA.Bakin.Harmony.dll',helper.read_bytes())
        rows=[f'D\t{encode(k)}\t{encode(v)}\n' for k,v in LABELS.items()]
        rows.extend(f'C\t{encode(k)}\t{encode(v)}\n' for k,v in CHOICE_JA.items())
        rows.extend(f'{tag}\t{encode(k)}\t{encode(v[i])}\n' for k,v in COUNTERS_JA.items() for i,tag in enumerate(('U1','UN')))
        stale={hashlib.sha256(('n3/opus-4.6/'+r+'\0'+t).encode()).hexdigest() for r in ('choice','layout','glossary') for t in CHOICE_JA}
        entries=0
        db=self.side/('memoria-3-'+self.sha+'.sqlite')
        try:
            if db.is_file() and safe(db) and db.stat().st_size<=64<<20:
                conn=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=.4)
                try:
                    for k,v in conn.execute('SELECT k,dst FROM traduccion LIMIT 100000'):
                        if k in stale or not isinstance(k,str) or not re.fullmatch('[0-9a-f]{64}',k) or not isinstance(v,str) or not 1<=len(v)<=2400 or '\0' in v or JP.search(v) or target_noise(v):continue
                        rows.append(f'K\t{k}\t{encode(v)}\n');entries+=1
                finally:conn.close()
        except (sqlite3.Error,OSError,ValueError):
            self.worker['cache_export_error']='BAKIN_MEMORIA_LECTURA'
        payload=''.join(rows).encode('ascii')
        if len(payload)<=24<<20:
            atom(self.exchange/'presentation-cache',payload)
            self.worker['startup_cache']=entries
        else:self.worker['cache_export_error']='BAKIN_MEMORIA_LIMITE'
    def prepare_java_presentation(self):
        if not self.java_profile:return
        # Startup only reads the bounded text catalog and local memory, never runs OPUS.
        values={}
        catalog_entries=list(java_catalog(self.java_profile,self.java_names))
        for key,dst in JAVA_UI.items():
            for source in (key,key.capitalize(),key.title(),key.upper()):
                if source!=dst:values[source]=dst
        db=self.side/('memoria-3-'+self.sha+'.sqlite')
        count=0
        try:
            if db.is_file() and safe(db) and db.stat().st_size<=64<<20:
                conn=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=.4)
                try:
                    if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='java_presentation_v1'").fetchone():
                        for source,dst in conn.execute('SELECT src,dst FROM java_presentation_v1 ORDER BY rowid DESC LIMIT 24000'):
                            if not isinstance(source,str) or not isinstance(dst,str) or not 1<=len(source)<=2400 or not 1<=len(dst)<=4800 or source==dst or '\0' in source+dst or JP.search(dst) or target_noise(dst):continue
                            if MARKUP.findall(source)!=MARKUP.findall(dst):continue
                            values.setdefault(source,dst);count+=1
                    # Migrate exact, previously validated plain-text OPUS memory
                    # from older Java revisions. No model inference during startup.
                    old=dict(conn.execute('SELECT k,dst FROM traduccion LIMIT 100000'))
                    if old:
                        for role,source in catalog_entries:
                            if source in values or source.strip().casefold() in self.java_names:continue
                            dst=old.get(Bank.key(None,role,source))
                            if dst and JavaBank.acceptable(None,source,dst) and MARKUP.findall(source)==MARKUP.findall(dst) and len(dst)<=4800 and not JP.search(dst):
                                values[source]=dst;count+=1
                finally:conn.close()
        except (sqlite3.Error,OSError,ValueError):
            self.worker['cache_export_error']='JAVA_MEMORIA_LECTURA'
        rows=[];size=0
        for src,dst in values.items():
            if src.strip().casefold() in self.java_names and src.casefold() not in JAVA_UI:continue
            line=f'{encode(src)}\t{encode(dst)}\n'.encode('ascii')
            if size+len(line)>24<<20:break
            rows.append(line);size+=len(line)
        atom(self.exchange/'java-presentation-cache',b''.join(rows))
        self.worker.update(startup_cache=len(rows),startup_memory=count,speaker_names=len(self.java_names))

    @staticmethod
    def java_normalize(text):
        return ' '.join(MARKUP.sub('',text).split())

    def java_prefetch(self,source=None):
        if source is not None:
            self.java_focus=self.java_normalize(source)
        if not self.java_focus:return
        index=self.java_positions.get(self.java_focus)
        if index is None:return
        end=min(index+5,len(self.java_order))
        stamp=(index,end)
        if self.java_last_ahead==stamp:return
        self.java_last_ahead=stamp
        self.java_ahead.clear()
        for item in self.java_order[index+1:end]:
            for key in self.bank.segments(*item):
                if key not in self.java_ahead and key not in self.bank.rejected and not self.bank.prior(*key):self.java_ahead.append(key)
        self.worker['ahead_requests']=self.worker.get('ahead_requests',0)+len(self.java_ahead)

    def java_visible(self,k,item):
        if k in self.java_presented:return
        self.java_presented.add(k);self.foreground_ids.add(k)
        self.worker['visible_requests']=self.worker.get('visible_requests',0)+1
        kind='visible_dialogues' if item[0]=='dialogue' else 'visible_choices'
        self.worker[kind]=self.worker.get(kind,0)+1
        if item[0]=='dialogue':self.java_prefetch(item[1])

    def index(self):
        total=0
        if self.slug=='Bakin':return
        if self.java_profile:
            self.java_scan=iter(java_catalog(self.java_profile,self.bank.names))
            self.worker.update(catalog_entries=0,catalog_scanning=True)
            return
        source=self.wolf_source if self.slug=='WOLF' else self.home
        if self.slug=='WOLF':
            registry_ids=set();registry_counts={};parsed_map_ids=set()
            basic_folder=getattr(self,'wolf_basic_folder','BasicData')
            paths=[(source,p,None) for p in candidates(source,self.slug,basic_folder)]
            basic=source/'Data'/basic_folder
            locales={basic_folder:source,**getattr(self,'wolf_locale_sources',{})}
            # Verify the original common-event targets before enabling the
            # shared map display operands. Unknown/partial locales fail closed.
            map_call_cores={}
            if basic_folder in DISPLAY_CALL_LOCALE_CORES and set(locales)==set(DISPLAY_CALL_LOCALE_CORES):
                for folder,root in locales.items():
                    candidate=root/'Data'/folder/'CommonEvent.dat'
                    try:
                        if candidate.is_file() and safe(candidate) and candidate.resolve().is_relative_to(root.resolve()) and candidate.stat().st_size<=32<<20:
                            map_call_cores[folder]=digest(candidate)
                    except (OSError,ValueError):pass
            from wolf_text import MY_DISPLAY_CORE,DISPLAY_CALL_CORES,MIXED_CORE
            indirect_map=None
            try:
                common=basic/'CommonEvent.dat'
                core=digest(common) if safe(common) and common.is_file() and common.stat().st_size<=32<<20 else None
                if core==MIXED_CORE:
                    indirect_map='mixed-v35'
                elif core==MY_DISPLAY_CORE:
                    indirect_map='my-v210'
                elif map_call_cores and set(map_call_cores.values())==set(DISPLAY_CALL_CORES):
                    indirect_map='cos-en'
            except (OSError,ValueError):pass
            self.bank.my_ui=indirect_map=='my-v210'
            self.bank.mixed_display=indirect_map=='mixed-v35'
            self.worker.update(indirect_display_contract=indirect_map or 'absent',indirect_display_dialogues=0,my_verified_ui_fields=0,map_display_call_resources=0,map_display_call_slots=0,npc_script_fields=0,npc_script_pages=0)
            cores={root/'Data'/folder:{name:('not_parsed' if (root/'Data'/folder/name).is_file() else 'absent') for name in NATIVE_CORE} for folder,root in locales.items()}
            for folder,root in locales.items():
                if folder==basic_folder:continue
                paths.extend((root,p,None) for p in candidates(root,self.slug,folder) if p.parent==root/'Data'/folder)
            core=cores[basic];self.worker['native_core_files']=core
            self.worker['native_locale_core']={folder:cores[root/'Data'/folder] for folder,root in locales.items()}
            self.worker['database_export_bound']=0
        else:
            paths=[(source,p,None) for p in candidates(source,self.slug)]
        if self.slug=='WOLF':
            roots=list(dict.fromkeys([self.home,source]+([self.wolf_catalog_source] if self.wolf_catalog_source else [])))
            catalogs={}
            from wolf_catalog import legacy_evtext_contract,legacy_evtext_directories,verified_evtext_contract
            legacy_reader=legacy_evtext_contract(self.home,basic_folder)
            self.worker['legacy_evtext_state']='validated_reader' if legacy_reader else 'absent'
            self.worker['legacy_evtext_files']=0;self.worker['legacy_evtext_slots']=0
            # Only a fully parsed reader plus an actual catalog directory
            # permits the filename-independent script grammar.
            verified_reader=not legacy_reader and any((root/'Data'/'Evtext').is_dir() for root in roots) and verified_evtext_contract(source,basic_folder)
            self.worker.update(verified_evtext_reader=bool(verified_reader),verified_evtext_files=0,verified_evtext_slots=0,evtext_encoding_lines_isolated=0)
            for root in roots:
                data=root/'Data'
                for name in ('Text','Evtext','AddLanguage'):
                    directory=data/name
                    if not directory.is_dir() or not safe(directory):continue
                    if root==self.wolf_catalog_source and self.worker.get('catalog_imports',{}).get(name,{}).get('state')!='loose_verified':continue
                    for p in sorted(directory.rglob('*'))[:3000]:
                        rel=p.relative_to(data);kind=catalog_kind(rel,verified_reader=verified_reader)
                        if kind and p.is_file() and safe(p) and p.resolve().is_relative_to(directory.resolve()):
                            catalogs[rel]=(root,p,kind)
            if legacy_reader:
                for directory in legacy_evtext_directories(self.home/'Data'):
                    for p in sorted(directory.glob('*.txt'))[:2048]:
                        if safe(p) and p.is_file() and p.resolve().is_relative_to(directory.resolve()):
                            catalogs[p.relative_to(self.home/'Data')]=(self.home,p,'legacy_evtext')
            # Event-table CSV files have a separate verified loader and
            # schema. They are not Translator++ exports or arbitrary CSV.
            from wolf_catalog import event_csv_contract
            directory=self.home/'Data'/'EventCSV'
            self.worker.update(event_csv_state='absent',event_csv_files=0,event_csv_slots=0)
            if directory.is_dir() and safe(directory):
                self.worker['event_csv_state']='reader_unverified'
                if event_csv_contract(self.home,basic_folder):
                    self.worker['event_csv_state']='validated_loader'
                    for p in sorted(directory.glob('*.csv'))[:2048]:
                        if re.fullmatch(r'[0-9]{1,9}\.csv',p.name) and p.is_file() and safe(p):
                            catalogs[p.relative_to(self.home/'Data')]=(self.home,p,'event_csv')
            from wolf_export_runtime import native_csv_contracts
            for p,contract in native_csv_contracts(self.home,basic_folder,self.worker,private=self.copy):
                catalogs[p.relative_to(self.home/'Data')]=(self.home,p,contract)
            paths.extend(catalogs.values())
            # Scope is independent of parser coverage: metadata only.
            from wolf_inventory import metadata_inventory
            selected={p.relative_to(root).as_posix() for root,p,_ in paths}
            selected.update(p.relative_to(root).with_suffix('.project').as_posix() for root,p,kind in paths if kind is None and p.suffix.lower()=='.dat' and p.with_suffix('.project').is_file())
            self.worker['metadata_inventory']=metadata_inventory(self.home,selected,probe_unselected=True,audit_maps=True,audit_json=True)
        if self.slug=='WOLF':
            self.wolf_diag_sources={self.copy/p.relative_to(root):(root,p) for root,p,_ in paths}
            self.wolf_diag_errors={};self.wolf_diag_keys={};self.wolf_diag_audits={};self.wolf_diag_writes={}
        for root,path,kind in paths:
            if self.s.done.is_set():return
            try:
                if not path.is_file() or not safe(path) or not path.resolve().is_relative_to(root):
                    if self.slug=='WOLF':self.wolf_diag_errors[self.copy/path.relative_to(root)]='RUTA_O_ARCHIVO_NO_VALIDADO'
                    continue
                size=path.stat().st_size
                if size>32<<20 or total+size>160<<20:raise ValueError('LIMITE')
                data=path.read_bytes();total+=size
                if self.slug=='WOLF' and kind:
                    if getattr(kind,'native_csv_contract',False):
                        doc=kind.open(data)
                        doc.opening_priority={a for a,_,_,_ in doc.slots[:128]}
                        self.worker['native_csv_resources']+=1
                        self.worker['native_csv_cells']+=len(doc.slots)
                        self.worker['native_csv_multiline']+=doc.unsupported_multiline
                    else:
                        doc=ExternalCatalog(data,kind,mixed=(kind=='verified_evtext' and self.bank.mixed_display))
                        doc.opening_priority=opening_slots(path.relative_to(root/'Data'),doc)
                        if kind=='event_csv' and path.stem in ('0','1','10','100'):
                            doc.opening_priority={a for a,_,_,_ in doc.slots[:24]}
                    self.worker['external_catalog_files']=self.worker.get('external_catalog_files',0)+1
                    self.worker['external_catalog_slots']=self.worker.get('external_catalog_slots',0)+len(doc.slots)
                    if kind=='verified_evtext':
                        self.worker['verified_evtext_files']+=1
                        self.worker['verified_evtext_slots']+=len(doc.slots)
                        self.worker['evtext_encoding_lines_isolated']+=len(doc.bad_lines)
                    if kind=='legacy_evtext':
                        self.worker['legacy_evtext_files']+=1;self.worker['legacy_evtext_slots']+=len(doc.slots)
                    if kind=='event_csv':
                        self.worker['event_csv_files']+=1;self.worker['event_csv_slots']+=len(doc.slots)
                elif self.slug=='WOLF':
                    project=None
                    is_database=path.suffix.lower()=='.dat' and path.name.lower()!='commonevent.dat'
                    if is_database:
                        schema=path.with_suffix('.project')
                        try:schema.lstat()
                        except FileNotFoundError:pass
                        else:
                            if not safe(schema) or not schema.is_file() or schema.stat().st_size>16<<20:raise ValueError('DB_SCHEMA')
                            project=schema.read_bytes()
                        from wolf_export_runtime import open_native_database
                        doc=open_native_database(data,project,path,self.home,self.wolf_ascii)
                        if getattr(doc,'export_schema_bound',False):
                            self.worker['database_export_bound']=self.worker.get('database_export_bound',0)+1
                    else:
                        resource_sha=hashlib.sha256(data).hexdigest()
                        character_message=resource_sha=='7987d5d4aa99ef6a8ee69d215f5a8879a9a88dc5901db755d34d4844d98bfad1'
                        center_choices=resource_sha=='cb05e74726ac77ed951230d2d9db72890248ec121bcfbea3a843c7297e61dcd2'
                        variable_dialogue=resource_sha=='a8e06424af3238cf57a3e69b3ac09d2e1dedc449784fa5fea5373f61900b66f6'
                        map_call_profile=(path.parent==source/'Data'/'MapData' and path.suffix.lower()=='.mps'
                                          and verified_display_call_map(resource_sha,map_call_cores))
                        doc=Resource(data,None,self.wolf_ascii,character_message,center_choices,variable_dialogue,
                                     display_call_profile=True if map_call_profile else None,
                                     indirect_display_profile=indirect_map if path.parent==source/'Data'/'MapData' else None)
                        if map_call_profile:
                            self.worker['map_display_call_resources']+=1
                            self.worker['map_display_call_slots']+=doc.counts['display_call_dialogue']
                    # Registry is authoritative only for the active, validated
                    # System DB type 0. No filename or game text is disclosed.
                    if root==source and path==source/'Data'/basic_folder/'SysDatabase.dat':
                        registry_ids=set(getattr(doc,'map_registry_ids',()))
                        registry_counts=dict(getattr(doc,'map_registry_counts',{}))
                    if root==source and path.suffix.lower()=='.mps' and path.is_relative_to(source/'Data'/'MapData'):
                        from wolf_text import registered_map_id
                        ident=registered_map_id(path.relative_to(source/'Data'/'MapData').as_posix())
                        if ident:parsed_map_ids.add(ident)
                    self.worker['indirect_display_dialogues']+=doc.counts['indirect_display_dialogue']
                    self.worker['my_verified_ui_fields']=self.worker.get('my_verified_ui_fields',0)+doc.counts['my_verified_ui_fields']
                    self.worker['npc_script_fields']+=doc.counts['npc_script_fields']
                    self.worker['npc_script_pages']+=sum(sum(active for active,_ in npc_script_parts(text,start in getattr(doc.slots,'typed_npc_scripts',()))) for start,_,_,text in doc.slots if start in getattr(doc.slots,'npc_scripts',()))
                    self.worker['variable_dialogues']=self.worker.get('variable_dialogues',0)+doc.counts['variable_dialogue']
                    self.worker['notification_dialogues']=self.worker.get('notification_dialogues',0)+doc.counts['notification_dialogue']
                    self.worker['variable_choices']=self.worker.get('variable_choices',0)+doc.counts['variable_choice']
                    if doc.compressed:self.worker['compressed_maps']+=1
                    self.worker['database_files']=self.worker.get('database_files',0)+int(is_database)
                    self.worker['picture_texts']=self.worker.get('picture_texts',0)+doc.counts['picture']
                    self.worker['image_text_assets']=self.worker.get('image_text_assets',0)+doc.counts['image_text_assets']
                elif path.suffix.lower()=='.json':doc=Locale(data)
                else:
                    doc=Visible();doc.source=data;doc.feed(data.decode('utf-8-sig'));doc.close()
                self.worker['files']+=1
                if self.slug=='WOLF' and path.parent in cores and path.name in cores[path.parent]:cores[path.parent][path.name]='parsed'
                if not doc.slots and not (self.slug=='WOLF' and (getattr(doc.slots,'layout',{}) or getattr(doc.slots,'calls',{}))):
                    if self.slug=='WOLF':
                        self.wolf_diag_audits[self.copy/path.relative_to(root)]=dict(getattr(doc.slots,'audit_fields',{}))
                        self.wolf_audit_only[self.copy/path.relative_to(root)]=(dict(getattr(doc,'audit',{})),dict(getattr(doc,'references',{})),bool(getattr(doc.slots,'audit_limited',False)),dict(getattr(doc,'field_inventory',{})),bool(getattr(doc,'inventory_limited',False)),dict(getattr(doc,'metadata_fields',{})),dict(getattr(doc,'reference_routes',{})))
                    continue
                target=self.copy/path.relative_to(root)
                if not target.resolve().is_relative_to(self.copy) or not safe(target):raise ValueError('DESTINO')
                self.docs[target]=doc
                if self.slug=='WOLF' and getattr(doc,'kind',None) in ('legacy_evtext','verified_evtext'):
                    self.bank.names.update(n.casefold() for n in doc.actor_names if not actor_name_is_generic(n))
                for _,_,role,text in doc.slots:
                    self.worker['messages' if role=='dialogue' else 'choices']+=1
                    actor=SPEAKER.match(text) if self.slug!='WOLF' or role=='dialogue' else None
                    if actor:
                        name=(actor[1] or actor[2]).casefold()
                        if self.slug!='WOLF' or not actor_name_is_generic(name):self.bank.names.add(name)
                    elif self.slug=='WOLF' and role=='dialogue':
                        actor=COLON_ACTOR.match(text) or ACTOR.match(text) or AT_ACTOR.match(text)
                        if actor and not actor_name_is_generic(actor[1]):self.bank.names.add(actor[1].casefold())
            except (ValueError,OSError,RecursionError,IndexError) as exc:
                self.worker['skipped']+=1
                if self.slug=='WOLF':
                    code=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r'[A-Z_Ñ]{2,40}',str(exc)) else type(exc).__name__
                    reasons=self.worker.setdefault('skip_reasons',{});reasons[code]=reasons.get(code,0)+1
                    self.wolf_diag_errors[self.copy/path.relative_to(root)]=code
                    if path.parent in cores and path.name in cores[path.parent]:cores[path.parent][path.name]='unsupported'
        if self.slug=='WOLF':
            from wolf_inventory import summarize_map_registry
            self.worker['map_registry']=summarize_map_registry(registry_counts,registry_ids,parsed_map_ids,self.worker.get('metadata_inventory',{}))
            self.worker['native_core_unparsed']=sum(v in ('not_parsed','unsupported') for c in cores.values() for v in c.values())
            self.worker['native_core_validation']='all_parsed' if all(v=='parsed' for c in cores.values() for v in c.values()) else 'incomplete'
            if getattr(self,'wolf_locale_sources',{}):
                self.worker['native_prepared_locales']=[folder for folder,root in locales.items() if all(v=='parsed' for v in cores[root/'Data'/folder].values())]
            # Parsing is not proof of on-screen presentation. Keep that gate separate.
            from wolf_text import opening_priority
            self.worker['opening_resources']=opening_priority(self.docs)
            if self.wolf_running and self.worker.get('indirect_display_contract')=='mixed-v35' and hasattr(self,'start_mixed_observer'):
                self.start_mixed_observer()
        ordered={};all_keys=set();all_static=set()
        # Un primer bloque de cada mapa antes de completar los guiones largos.
        heads={};labels={};openers={};opening_all={};completions={};static_keys={};scene_heads={};visible_misses={};ui_keys={};interaction_keys={}
        if not self.wolf_running:self.wolf_probe_pairs=[]
        # Native large-event games need complete dialogue assemblies rather
        # than all alternate fragmentations mixed into the opening queue.
        verified_queue=self.slug=='WOLF' and bool(self.worker.get('verified_evtext_reader')) and any(getattr(d,'kind',None)=='verified_evtext' for d in self.docs.values())
        page_mode=(self.slug=='WOLF' and (verified_queue or ((self.worker.get('indirect_display_contract')=='my-v210' or any(p.name.casefold()=='commonevent.dat' and len(d.slots)>=2000 for p,d in self.docs.items()))
                   and not any(isinstance(d,ExternalCatalog) for d in self.docs.values()))))
        page_primary=set();page_groups={};active_primary=set();active_groups={};secondary_openers={}
        # Track the exact consuming slot for optional alternative segments.
        # Do not spend OPUS on fallback plans for a page already written.
        self.wolf_alt_uses={};self.wolf_alt_repairs={};self.wolf_alt_by_target={};self.wolf_retired_alts=set()
        bulk=page_mode and (verified_queue or self.worker.get('indirect_display_contract')=='my-v210')
        if verified_queue:self.worker['verified_mixed_page_queue']=True
        if self.slug=='WOLF':self.bank.bulk_profile=bool(bulk)

        inactive_folders=set(getattr(self,'wolf_locale_sources',{}))- {getattr(self,'wolf_basic_folder','BasicData')}
        def active_resource(p):
            return not (self.slug=='WOLF' and p.parent.name in inactive_folders and p.parent.parent.name=='Data')
        for target,doc in sorted(self.docs.items(),key=lambda item:(not active_resource(item[0]),0 if self.slug=='WOLF' and getattr(item[1],'opening_rank',1)==0 else 1)):
            first=0;scene_first=0;slot_keys={}
            static=self.slug=='WOLF' and (not isinstance(doc,ExternalCatalog) or getattr(doc,'native_static',False)) and target.suffix.lower()!='.mps'
            for start,_,role,text in doc.slots:
                from wolf_text import drawn_label_rows
                status=drawn_label_rows(text) if self.slug=='WOLF' and role=='picture' else None
                script_primary=None
                if self.slug=='WOLF' and start in getattr(doc.slots,'npc_scripts',()):
                    keys=[];script_primary=[]
                    for active,page in npc_script_parts(text,start in getattr(doc.slots,'typed_npc_scripts',())):
                        if not active:continue
                        keys.extend(self.bank.segments('dialogue',page,preserve_breaks=True))
                        script_primary.extend(self.bank.last_primary_keys)
                    keys=list(dict.fromkeys(keys));script_primary=list(dict.fromkeys(script_primary))
                elif status:keys=list(dict.fromkeys(k for _,label,_,_ in status if label for k in self.bank.segments('choice',label)))
                elif self.slug=='WOLF' and (getattr(doc,'kind',None)=='event_csv' or start in getattr(doc.slots,'preserve_breaks',())):
                    keys=self.bank.segments(translation_role(role,text),text,preserve_breaks=True)
                else:keys=[] if role=='hud' else self.bank.segments(translation_role(role,text) if self.slug=='WOLF' else role,text)
                if not keys:self.worker['filtered']+=1
                if self.slug=='WOLF':slot_keys[start]=keys
                primary=keys
                if page_mode and keys:
                    primary=[k for k in (script_primary if script_primary is not None else getattr(self.bank,'last_primary_keys',())) if k in keys] or keys
                    page_primary.update(primary)
                    if bulk:
                        # Index all uses, including cases where the same key
                        # has a primary consumer elsewhere or a non-dialogue role.
                        for key in keys:
                            self.wolf_alt_uses.setdefault(key,[]).append((target,start,role))
                            self.wolf_alt_by_target.setdefault(target,set()).add(key)
                        if role=='dialogue':
                            alternatives=[k for k in keys if k not in primary]
                            for key in primary:
                                self.wolf_alt_repairs.setdefault(key,{}).update((k,None) for k in alternatives)
                    group=(target,getattr(doc.slots,'slot_pages',{}).get(start,getattr(doc.slots,'events',{}).get(start,-1)))
                    page_groups.setdefault(group,{}).update((k,None) for k in primary)
                    if active_resource(target):
                        active_primary.update(primary);active_groups.setdefault(group,{}).update((k,None) for k in primary)
                if self.slug=='WOLF' and role=='dialogue' and any(self.bank.prior(*k) for k in keys):
                    for k in primary:
                        if not self.bank.prior(*k):completions.setdefault(k,None)
                for k in keys:
                    if self.slug=='WOLF':
                        all_keys.add(k)
                        if static:all_static.add(k)
                    priority=start in getattr(doc.slots,'priority',()) or start in getattr(doc,'opening_priority',())
                    if self.slug=='WOLF' and priority:opening_all.setdefault(k,None)
                    known=self.bank.prior(*k)
                    if not known:
                        interaction=getattr(doc.slots,'interaction_fields',{}).get(start)
                        if verified_queue and not interaction and static and role in ('choice','picture') and k in primary:
                            interaction='native_menu'
                        if self.slug=='WOLF' and interaction and active_resource(target) and (not verified_queue or k in primary):
                            interaction_keys.setdefault(interaction,{}).setdefault(k,None)
                        if static and k in primary and active_resource(target):
                            category=getattr(doc.slots,'ui_priority',{}).get(start)
                            if category:ui_keys.setdefault(category,{}).setdefault(k,None)
                        if self.slug=='WOLF' and start in getattr(doc.slots,'visible_miss_priority',()):visible_misses.setdefault(k,None)
                        if priority:(openers if active_resource(target) else secondary_openers).setdefault(k,None)
                        if first<(24 if self.slug=='WOLF' else 8):heads.setdefault(k,None);first+=1
                        if static:static_keys.setdefault(k,None)
                        if self.slug=='WOLF' and k[0]=='dialogue' and scene_first<24:
                            scene_heads.setdefault(k,None);scene_first+=1
                        if self.slug=='WOLF' and k[0]=='choice':labels.setdefault(k,None)
                        ordered.setdefault(k,None)
                    # Fit retries can change a choice that already had a
                    # translation; maintain its affected-file index too.
                    if not known or self.slug=='WOLF' and k[0]=='choice':
                        if not self.slots[k] or self.slots[k][-1]!=target:self.slots[k].append(target)
            if self.slug=='WOLF':self.wolf_diag_keys[target]=slot_keys
            if self.slug=='WOLF' and isinstance(doc,ExternalCatalog):
                for group in doc.groups():
                    keys=list(dict.fromkeys(k for start,_,_,_ in group for k in slot_keys.get(start,())))
                    if len(group)>1 and any(self.bank.prior(*k) for k in keys):
                        for k in keys:
                            if not self.bank.prior(*k):completions.setdefault(k,None)
            if not isinstance(doc,Visible):
                if verified_queue and getattr(doc,'kind',None)=='verified_evtext' and not any(self.bank.known.get(k) for keys in slot_keys.values() for k in keys):
                    try:
                        if target.read_bytes()==doc.source:
                            self.wolf_disk_verified.add(target);self.ready[target]=(0,0)
                            self.worker['verified_unchanged_catalogs']=self.worker.get('verified_unchanged_catalogs',0)+1
                        else:self.dirty.add(target)
                    except OSError:self.dirty.add(target)
                else:self.dirty.add(target)
        self.wolf_interaction_keys=list(dict.fromkeys(k for category in ('menu_labels','native_menu','menu_help','shop_labels','shop_help','npc','conversation','battle','quiz') for k in interaction_keys.get(category,{})))
        self.worker['indexed']=len(self.bank.known)
        if self.slug=='WOLF':
            self.ready={p:v for p,v in self.ready.items() if p in self.docs}
            self.wolf_disk_verified.intersection_update(self.docs)
        # Bounded fair UI share in the background queue only. Leave
        # startup preparation and other engines unchanged.
        ui_order=list(dict.fromkeys(k for category in ('help','price','labels') for k in list(ui_keys.get(category,{}))[:64]))
        if self.slug=='WOLF':self.worker['ui_reference_pending']=sum(len(keys) for keys in ui_keys.values());self.worker['ui_reference_priority']=len(ui_order)
        if page_mode:
            from wolf_launch import event_page_queue
            primary_pending=page_primary.intersection(ordered)
            priority_order=dict.fromkeys((*visible_misses,*openers))
            active_pending=active_primary.intersection(ordered)
            # First active language/map pages and UI, then the other language
            # and fallback fragmentations. No double work for shared keys.
            from wolf_launch import active_page_queue
            self.pending.extend(active_page_queue(primary_pending,active_pending,active_groups.values(),page_groups.values(),priority_order,secondary_openers,completions,labels,ordered,ui_order))
            self.worker['active_primary_pending']=len(active_pending)
            self.worker.update(page_queue_enabled=True,page_primary_pending=len(primary_pending),page_alternate_pending=len(ordered)-len(primary_pending),page_priority_groups=len(page_groups))
            self.wolf_page_primary=page_primary
            if self.wolf_policy=='auto':self.wolf_policy='event-page'
        else:
            large_map_catalog=self.slug=='WOLF' and sum(p.suffix.lower()=='.mps' for p in self.docs)>=300
            if self.slug=='WOLF' and (self.worker.get('legacy_evtext_state')=='validated_reader' or large_map_catalog):
                # Put small UI/choice pages ahead of the thousands of map
                # heads. Do not force every static key before gameplay.
                self.pending.extend(dict.fromkeys((*visible_misses,*list(openers)[:64],*ui_order,*list(labels)[:128],*openers,*list(completions)[:128],*scene_heads,*heads,*static_keys,*labels,*completions,*ordered)))
                self.worker['large_map_ui_priority']=large_map_catalog
            else:self.pending.extend(dict.fromkeys((*openers,*ui_order,*list(completions)[:128],*scene_heads,*heads,*static_keys,*labels,*completions,*ordered)))
            if self.slug=='WOLF':self.worker['page_queue_enabled']=False;self.wolf_page_primary=set()
        if self.slug=='WOLF':
            if self.wolf_interaction_keys:
                wanted=set(self.wolf_interaction_keys)
                ordered_pending=[k for k in self.wolf_interaction_keys if k in ordered]
                ordered_pending.extend(k for k in self.pending if k not in wanted)
                self.pending.clear();self.pending.extend(ordered_pending)
            self.worker['interaction_scan_revision']=31
            self.worker['reviewed_full_preparation']=False
            self.worker['pending_estimate']=False
            self.worker['observed_miss_priority_keys']=len(visible_misses)
            self.wolf_opening=opening_all
            self.wolf_repair=list(completions);self.wolf_static_keys=list(static_keys);self.wolf_keys=all_keys;self.wolf_all_static=all_static
            self.wolf_start_priority=dict.fromkeys(k for k in (*opening_all,*list(completions)[:128],*list(scene_heads)[:96],*list(heads)[:48]) if not page_mode or k in page_primary)
            self.worker.update(opening_keys=len(opening_all),opening_pending=len(set(openers)|set(secondary_openers)),repair_pending=len(completions),static_pending=len(static_keys),startup_pending=sum(not self.bank.prior(*k) for k in self.wolf_start_priority))
        self.flush()
        if self.slug=='WOLF':self.coverage(True)
        if not self.pending and self.s.opus["cached"]:self.s.opus["state"]="memoria"
    def coverage(self,force=False):
        """Distinguish missing results from an exhausted work queue and
        unverified presentation routes. No dialogue or filenames in report."""
        if self.slug!='WOLF' or not hasattr(self,'wolf_keys'):return
        now=time.monotonic()
        if not force and now<self.wolf_coverage_next:return
        self.wolf_coverage_next=now+3
        known=self.bank.known;rejected=self.bank.rejected
        retired=getattr(self,'wolf_retired_alts',set())
        missing={k for k in self.wolf_keys if not known.get(k) and k not in retired}
        self.worker['redundant_alternatives_skipped']=len(retired)
        rejected_now=len(missing&rejected)
        self.worker.update(candidate_keys=len(self.wolf_keys),resolved_keys=sum(bool(known.get(k)) for k in self.wolf_keys),
                           unresolved_keys=len(missing),rejected_keys=rejected_now,
                           static_pending=len(self.wolf_all_static & missing),
                           opening_pending=sum(k in missing for k in getattr(self,'wolf_opening',())),
                           startup_pending=sum(k in missing for k in getattr(self,'wolf_start_priority',())),
                           repair_pending=sum(k in missing for k in getattr(self,'wolf_repair',())))
        if self.worker.get('page_queue_enabled'):
            self.worker.update(page_primary_pending=len(missing&self.wolf_page_primary),
                               page_alternate_pending=len(missing-self.wolf_page_primary))
        self.worker['interaction_pending_keys']=sum(k in missing and k not in rejected for k in getattr(self,'wolf_interaction_keys',()))
        self.worker['interaction_rejected_keys']=sum(k in missing and k in rejected for k in getattr(self,'wolf_interaction_keys',()))
        if not force and self.wolf_running and now>=getattr(self,'wolf_local_report_next',float('inf')):force=True
        if not force:return
        audit=Counter();refs=Counter();inventory=Counter();metadata=Counter();routes=Counter();resources=[]
        for target,doc in self.docs.items():
            a=getattr(doc,'audit',{});r=getattr(doc,'references',{});fields=dict(getattr(doc,'field_inventory',{}));inventory.update(fields)
            audit.update(a);refs.update(r)
            meta=getattr(doc,'metadata_fields',{});rt=getattr(doc,'reference_routes',{})
            metadata.update(meta);routes.update(rt)
            n,c=self.ready.get(target,(0,0))
            family=target.parent.name.casefold() if isinstance(doc,ExternalCatalog) and getattr(doc,'kind',None) in ('evtext','legacy_evtext','verified_evtext') and target.parent.name.casefold() in ('evtext','evtext2') else 'other'
            resources.append(dict(path_id=hashlib.sha256(target.relative_to(self.copy).as_posix().encode()).hexdigest()[:16],
                                  kind='catalog' if isinstance(doc,ExternalCatalog) else 'map' if target.suffix.lower()=='.mps' else 'database' if getattr(doc,'project',None) is not None else 'common',
                                  catalog_family=family,slots=len(doc.slots),applied=n,choices=c,disk_verified=target in getattr(self,'wolf_disk_verified',set()),unmodified=self.wolf_doc_misses.get(target,{}),
                                  unclassified=dict(Counter(a).most_common(24)),refs=dict(r),metadata_fields=dict(meta),reference_routes=dict(Counter(rt).most_common(24)),
                                  scan_limited=getattr(doc.slots,'audit_limited',False),deferred=target in self.wolf_deferred,
                                  lookup_reasons=getattr(self,'wolf_doc_lookup',{}).get(target,{}),audit_only=False,
                                  field_inventory=fields,inventory_limited=getattr(doc,'inventory_limited',False)))
        for target,record in getattr(self,'wolf_audit_only',{}).items():
            a,r,limited,fields,inventory_limited=record[:5]
            meta,rt=record[5:] if len(record)==7 else ({},{})
            audit.update(a);refs.update(r);inventory.update(fields);metadata.update(meta);routes.update(rt)
            resources.append(dict(path_id=hashlib.sha256(target.relative_to(self.copy).as_posix().encode()).hexdigest()[:16],
                                  kind='map' if target.suffix.lower()=='.mps' else 'resource',slots=0,applied=0,choices=0,disk_verified=False,
                                  unmodified={},unclassified=dict(Counter(a).most_common(24)),refs=r,metadata_fields=meta,reference_routes=dict(Counter(rt).most_common(24)),scan_limited=limited,
                                  deferred=False,lookup_reasons={},audit_only=True,field_inventory=fields,inventory_limited=inventory_limited))
        # Per-locale accounting is independent of shared maps and of the
        # active process' requested route. Never equate it with rendering.
        locale_results={}
        for folder in self.worker.get('native_locale_core',{}):
            docs=[p for p in self.docs if p.parent==self.copy/'Data'/folder]
            locale_results[folder]={'resources_indexed':len(docs),'resources_disk_verified':sum(p in self.wolf_disk_verified for p in docs),
                                    'replacements':sum(self.ready.get(p,(0,0))[0] for p in docs),
                                    'choices':sum(self.ready.get(p,(0,0))[1] for p in docs)}
        self.worker['native_locale_results']=locale_results
        csv_docs=[p for p,d in self.docs.items() if getattr(d,'kind',None)=='event_csv']
        scripts=[(p,d) for p,d in self.docs.items() if getattr(d.slots,'npc_scripts',())]
        self.worker.update(npc_script_pages_applied=sum(getattr(d,'npc_script_pages_applied',0) for p,d in scripts if p in self.wolf_disk_verified),
                           npc_script_pages_pending=sum(getattr(d,'npc_script_pages_pending',0) for p,d in scripts if p in self.wolf_disk_verified),
                           npc_script_disk_verified=sum(p in self.wolf_disk_verified for p,d in scripts))
        interaction_totals=Counter();interaction_applied=Counter()
        for p,d in self.docs.items():
            selected=getattr(d.slots,'interaction_fields',{})
            interaction_totals.update(selected.values())
            if p in getattr(self,'wolf_disk_verified',set()):
                interaction_applied.update(selected[a] for a in getattr(d,'applied_offsets',()) if a in selected)
        self.worker.update(interaction_fields=sum(interaction_totals.values()),interaction_applied=sum(interaction_applied.values()),
                           interaction_coverage={k:{'fields':v,'applied':interaction_applied[k]} for k,v in interaction_totals.items()})
        if csv_docs:self.worker.update(event_csv_applied=sum(self.ready.get(p,(0,0))[0] for p in csv_docs),event_csv_disk_verified=sum(p in self.wolf_disk_verified for p in csv_docs),event_csv_runtime_verified=False)
        limited_resources=sum(bool(r['inventory_limited']) for r in resources)
        audit_limited_resources=sum(bool(r['scan_limited']) for r in resources)
        self.worker.update(field_inventory=dict(inventory),inventory_limited_resources=limited_resources,audit_limited_resources=audit_limited_resources,
                           parsed_resource_gap=max(0,self.worker.get('files',len(resources))-len(resources)),
                           unclassified_text_fields=sum(audit.values()),
                           unclassified_prose_fields=sum(n for k,n in audit.items() if not k.startswith(('short:','formatted:'))),
                           unclassified_short_fields=sum(n for k,n in audit.items() if k.startswith('short:')),
                           unclassified_formatted_fields=sum(n for k,n in audit.items() if k.startswith('formatted:')),
                           display_references=dict(refs),metadata_string_fields=metadata.get('empty',0)+metadata.get('nonempty',0),
                           metadata_nonempty_fields=metadata.get('nonempty',0),
                           reference_route_patterns=len(routes),
                           reference_route_dynamic=sum(n for k,n in routes.items() if k.endswith(':dynamic')),
                           reference_routes_capped=routes.get('other_routes_capped',0),
                           coverage_report='wolf-coverage-v1.json',coverage_resources=len(resources),coverage_audit_only=len(getattr(self,'wolf_audit_only',{})),presentation_verified=False)
        pending_signals={
            'queue':self.worker.get('pending',0),
            'native_core_unparsed':self.worker.get('native_core_unparsed',0),
            'native_csv_unverified':self.worker.get('native_csv_state','absent')!='absent' and not self.worker.get('native_csv_runtime_verified',False),
            'native_csv_multiline':self.worker.get('native_csv_multiline',0),
            'event_csv_unverified':self.worker.get('event_csv_state','absent')!='absent' and not self.worker.get('event_csv_runtime_verified',False),
            'event_csv_layout':self.worker.get('unmodified_candidates',{}).get('event_csv_layout',0)+self.worker.get('lookup_reasons',{}).get('line_layout',0),
            'unresolved_keys':len(missing),
            'not_selected_files':self.worker.get('metadata_inventory',{}).get('not_selected_files',0),
            'registered_maps_not_parsed':self.worker.get('map_registry',{}).get('registered_not_parsed',0),
            'unclassified_fields':self.worker['unclassified_text_fields'],
            'incomplete_dialogue':self.worker.get('dialogue_incomplete',0),
            'mixed_language':self.worker.get('lookup_reasons',{}).get('mixed_language',0),
            'ambiguous_fragments':self.worker.get('lookup_reasons',{}).get('ambiguous',0),
            'fit_skipped':self.live.get('skipped_fit',0) if hasattr(self,'live') else 0,
            'fit_retry_pending':self.worker.get('fit_retry_pending',0),
            'skipped_resources':self.worker.get('skipped',0),
            'disk_readback_failures':self.worker.get('disk_readback_failures',0),
            'resource_write_errors':self.worker.get('resource_write_errors',0),
            'parsed_resource_gap':self.worker['parsed_resource_gap'],
            'limited_inventory':bool(limited_resources or audit_limited_resources or self.worker.get('metadata_inventory',{}).get('limited',False) or self.worker.get('metadata_inventory',{}).get('header_probe_limited',False) or self.worker.get('metadata_inventory',{}).get('map_audit_limited',False) or self.worker.get('metadata_inventory',{}).get('json_audit_limited',False) or self.worker.get('reference_routes_capped',0)),
        }
        # Signals use different units; do not sum them into a fake percentage.
        self.worker['coverage_status']='incomplete_or_unclassified' if any(pending_signals.values()) else 'selected_scope_only'
        self.worker['coverage_signals']=pending_signals
        report=dict(schema='ia-wolf-coverage-v1',revision=self.s.common['revision'] if hasattr(self.s,'common') else 'nativo-v4.37',
                    content_sha=self.worker.get('content_sha',''),candidate_keys=len(self.wolf_keys),
                    resolved_keys=sum(bool(known.get(k)) for k in self.wolf_keys),unresolved_keys=len(missing),rejected_keys=rejected_now,
                    static_pending=self.worker['static_pending'],unclassified=dict(audit.most_common(80)),
                    unclassified_categories={k:self.worker['unclassified_'+k+'_fields'] for k in ('prose','short','formatted')},
                    display_references=dict(refs),metadata_fields=dict(metadata),reference_routes=dict(routes.most_common(100)),reference_route_patterns=len(routes),resources=resources,presentation_verified=False,resources_audited=len(resources),resources_without_verified_slots=len(getattr(self,'wolf_audit_only',{})),
                    field_inventory=dict(inventory),inventory_scope='parsed command string arguments and database row string fields; metadata counted separately; excludes catalogs, images, runtime-generated text and unparsed resources',
                    inventory_limited_resources=limited_resources,audit_limited_resources=audit_limited_resources,parsed_resource_gap=self.worker['parsed_resource_gap'],
                    skipped_resources=self.worker.get('skipped',0),skip_reasons=self.worker.get('skip_reasons',{}),native_core_files=self.worker.get('native_core_files',{}),native_core_validation=self.worker.get('native_core_validation','unverified'),native_csv_state=self.worker.get('native_csv_state','absent'),native_csv_runtime_verified=False,native_basic_mode=self.worker.get('native_basic_mode','default'),metadata_inventory=self.worker.get('metadata_inventory',{}),map_registry=self.worker.get('map_registry',{}),coverage_status=self.worker['coverage_status'],coverage_signals=pending_signals,disk_verified_resources=self.worker.get('disk_verified_resources',0))
        from wolf_inventory import summarize_resource_kinds,summarize_catalog_families
        self.worker['coverage_by_catalog_family']=summarize_catalog_families(resources)
        report['coverage_by_catalog_family']=self.worker['coverage_by_catalog_family']
        self.worker['coverage_by_kind']=summarize_resource_kinds(resources)
        report['coverage_by_kind']=self.worker['coverage_by_kind']
        # Count reasons only for the current unresolved keys. No source,
        # candidate, script filename or translated data in these counters.
        reject_causes=getattr(self.bank,'rejected_reasons',{})
        self.worker['rejection_causes']=dict(Counter(reject_causes.get(k,'other') for k in missing&rejected))
        report['rejection_causes']=self.worker['rejection_causes']
        report['event_csv']={k:self.worker.get('event_csv_'+k,False if k=='runtime_verified' else 'absent' if k=='state' else 0) for k in ('state','files','slots','applied','disk_verified','runtime_verified')}
        report['redundant_alternatives_skipped']=self.worker.get('redundant_alternatives_skipped',0)
        report['notification_dialogues']=self.worker.get('notification_dialogues',0)
        report['interaction_coverage']=self.worker['interaction_coverage']
        report['npc_scripts']={k:self.worker.get('npc_script_'+k,0) for k in ('fields','pages','pages_applied','pages_pending','disk_verified')}
        try:atom(self.side/'wolf-coverage-v1.json',json.dumps(report,ensure_ascii=True,separators=(',',':')).encode())
        except (OSError,ValueError):self.worker['coverage_report']='unavailable'
        self.wolf_local_report_next=time.monotonic()+60.0
        if hasattr(self,'wolf_diag_sources'):
            try:
                from wolf_diagnostics import write_fallos
                write_fallos(self)
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
                self.worker['local_diagnostics_error']=type(exc).__name__

    def scan_java(self,limit=256):
        if self.java_scan is None:return
        for _ in range(limit):
            if self.s.done.is_set():return
            item=next(self.java_scan,None)
            if item is None:
                self.java_scan=None;self.worker['catalog_scanning']=False;break
            self.worker['catalog_entries']+=1
            self.java_positions.setdefault(self.java_normalize(item[1]),len(self.java_order))
            self.java_order.append(item)
            self.worker['messages' if item[0]=='dialogue' else 'choices']+=1
            for k in self.bank.segments(*item):
                if k not in self.java_queued and k not in self.bank.rejected and not self.bank.prior(*k):
                    self.java_queued.add(k);self.pending.append(k)
        self.worker['indexed']=len(self.bank.known)
        self.java_prefetch()
    def audit_java(self,item,reason):
        # Only visible misses, local to this game's memory; not the full catalog.
        if item in self.java_audited or len(self.java_audited)>=300:return
        self.java_audited.add(item)
        path=self.side/'java-visible-misses.jsonl'
        try:
            if path.exists() and (not safe(path) or path.stat().st_size>=1<<20):return
            with path.open('a',encoding='utf8') as f:
                f.write(json.dumps(dict(role=item[0],reason=reason,source=item[1]),ensure_ascii=False)+'\n')
        except OSError:self.worker['audit_error']='JAVA_DIAGNOSTICO_ESCRITURA'
    def flush(self,limit=None,after_exit=False):
        if self.slug=='WOLF' and not hasattr(self,'wolf_disk_verified'):self.wolf_disk_verified=set()
        if self.slug=='WOLF' and self.wolf_running:
            # WOLF commonly holds BasicData in memory. Do not mutate already
            # loaded databases or promise live renderer updates. External
            # scripts and non-aliased maps can be atomically replaced for
            # subsequent reads during the session.
            deferred={p for p in self.dirty if ((not isinstance(self.docs[p],ExternalCatalog) or getattr(self.docs[p],'native_static',False)) and
                      (p.suffix.lower()!='.mps' or (self.worker.get('legacy_path_aliases',0) and (getattr(self,'wolf_alias_sources',None) is None or (p.name.casefold() in self.wolf_alias_sources and self.worker.get('indirect_display_contract')!='my-v210')))))
                      or p.relative_to(self.copy).as_posix().casefold() in getattr(self,'wolf_script_alias_sources',())}
            self.worker['deferred_static_files']=len(set(getattr(self,'wolf_deferred',set()))|deferred)
            self.wolf_deferred=set(getattr(self,'wolf_deferred',set()))|deferred
            self.dirty.difference_update(deferred)
        # Opening maps must not wait behind hundreds of small later maps.
        my_queue=self.slug=='WOLF' and self.worker.get('indirect_display_contract')=='my-v210'
        verified_queue=self.slug=='WOLF' and self.worker.get('verified_mixed_page_queue')
        recent=getattr(self,'wolf_recent_dirty',set())
        focus=getattr(self,'wolf_active_target',None) or getattr(self,'evtext_focus_target',None)
        def write_order(p):
            if verified_queue or self.slug=='WOLF' and self.worker.get('legacy_live_map_queue'):
                return (0 if p==focus else 1 if p in recent else 2,
                        getattr(self.docs[p],'opening_rank',1),len(self.docs[p].slots),p.as_posix())
            return (getattr(self.docs[p],'opening_rank',1) if my_queue else 1,len(self.docs[p].slots))
        for target in sorted(self.dirty,key=write_order)[:limit]:
            if self.s.done.is_set() and not after_exit:return
            if after_exit and not self.s.game_exited.is_set():return
            doc=self.docs[target]
            try:
                partial=0;incomplete=0;lookup_reasons=defaultdict(int)
                def lookup(role,text,*,preserve_breaks=False):
                    nonlocal partial,incomplete
                    result=(self.bank.lookup(role,text,preserve_breaks=True) if self.slug=='WOLF' and (preserve_breaks or getattr(doc,'kind',None)=='event_csv') else self.bank.lookup(role,text))
                    if result==text:lookup_reasons[getattr(self.bank,'last_lookup_reason','unclassified')]+=1
                    if (role,text) in getattr(self.bank,'partial_pairs',()):partial+=1
                    if (role,text) in getattr(self.bank,'incomplete_pairs',()):incomplete+=1
                    return result
                if self.slug=='WOLF':
                    lookup.npc_page=lambda text:lookup('dialogue',text,preserve_breaks=True)
                    lookup.with_breaks=lambda role,text:lookup(role,text,preserve_breaks=True)
                    lookup.needs_translation=getattr(self.bank,'needs_translation',None)
                    lookup.fit_alternative=getattr(self.bank,'fit_alternative',None)
                raw,count,options=doc.build(lookup if self.slug=='WOLF' else self.bank.lookup)
                if self.slug=='WOLF':
                    if not target.resolve().is_relative_to(self.copy) or not safe(target):raise ValueError('COPIA')
                    sync_alias=None
                    if (self.worker.get('indirect_display_contract')=='my-v210' and self.wolf_running
                        and target.suffix.lower()=='.mps' and target.name.casefold() in getattr(self,'wolf_alias_sources',())):
                        from wolf_archive import prepare_map_alias_update
                        sync_alias=prepare_map_alias_update(self.copy,self.side,target,raw)
                    current=target.read_bytes()
                    if current!=raw and verified_queue and current!=doc.source:
                        from wolf_launch import retained_slot_coverage
                        previous=retained_slot_coverage(doc,current)
                        if previous is None:raise ValueError('COPIA_DISTINTA')
                        if not previous.issubset(getattr(doc,'applied_offsets',set())):
                            merged=None
                            if self.worker.get('indirect_display_contract')=='mixed-v35':
                                from wolf_launch import merge_mixed_coverage
                                merged=merge_mixed_coverage(doc,current,raw,previous)
                            if merged:
                                self.worker['mixed_merges']=self.worker.get('mixed_merges',0)+1
                            raw,doc.applied_offsets=merged or (current,previous)
                            if hasattr(doc,'probe_pairs'):doc.probe_pairs=[]
                            sync_alias=None
                            count=len(doc.applied_offsets);options=sum(a in doc.applied_offsets and role=='choice' for a,_,role,_ in doc.slots)
                            self.worker['prior_coverage_preserved']=self.worker.get('prior_coverage_preserved',0)+1
                    if current!=raw:
                        if current!=doc.source and not doc.same_structure(doc.reopen(current)):raise ValueError('COPIA_DISTINTA')
                        from wolf_launch import atomic_resource_replace
                        def lock_retry(_):self.worker['resource_lock_retries']=self.worker.get('resource_lock_retries',0)+1
                        atomic_resource_replace(target,raw,seconds=.8,onretry=lock_retry)
                        # Verify what actually persisted on disk, not only
                        # the parser's in-memory proposal. Never claim a
                        # prior successful write when verification fails.
                        if not safe(target) or target.read_bytes()!=raw:
                            self.worker['disk_readback_failures']=self.worker.get('disk_readback_failures',0)+1
                            raise ValueError('COPIA_LECTURA_POSTERIOR')
                    if sync_alias:
                        try:
                            if sync_alias():self.worker['my_live_alias_updates']=self.worker.get('my_live_alias_updates',0)+1
                        except (OSError,ValueError):
                            self.worker['my_live_alias_errors']=self.worker.get('my_live_alias_errors',0)+1
                            raise PermissionError('ALIAS_EN_USO')
                    self.wolf_disk_verified.add(target)
                    if target in getattr(self,'wolf_diag_writes',{}):self.wolf_diag_writes[target]['recovered']=True
                    self.ready[target]=(count,options)
                    if getattr(self,'wolf_retired_alts',None):
                        # Bounded to alternatives previously retired; a rare
                        # rollback cannot silently remove a needed key.
                        from wolf_launch import retired_dialogue_alternative
                        restore=[k for k in self.wolf_retired_alts.intersection(self.wolf_alt_by_target.get(target,()))
                                 if not retired_dialogue_alternative(k,self.wolf_page_primary,self.wolf_alt_uses,self.wolf_disk_verified,self.docs)]
                        for k in restore:
                            self.wolf_retired_alts.discard(k);self.pending.appendleft(k)
                    if hasattr(self,'wolf_doc_partial'):self.wolf_doc_partial[target]=min(partial,count)
                    self.wolf_doc_misses[target]=dict(doc.misses);self.wolf_doc_fit[target]=doc.fit_skipped
                    self.wolf_doc_misses[target]['incomplete_dialogue']=incomplete
                    if getattr(doc,'status_rows_applied',0) or getattr(doc,'status_rows_pending',0):
                        self.wolf_doc_misses[target]['status_rows_applied']=doc.status_rows_applied
                        self.wolf_doc_misses[target]['status_rows_pending']=doc.status_rows_pending
                    if hasattr(self,'wolf_doc_lookup'):self.wolf_doc_lookup[target]=dict(lookup_reasons)
                elif count and self.ready.get(target)!=(count,options):
                    if not target.resolve().is_relative_to(self.copy) or not safe(target):raise ValueError('COPIA')
                    if target.read_bytes()!=raw:atom(target,raw)
                    self.ready[target]=(count,options)
                self.dirty.discard(target);recent.discard(target)
            except PermissionError:
                if self.slug=='WOLF':
                    self.ready.pop(target,None);self.wolf_disk_verified.discard(target)
                    if hasattr(self,'wolf_diag_writes'):
                        record=self.wolf_diag_writes.setdefault(target,{'attempts':0})
                        record.update(attempts=record['attempts']+1,last='ARCHIVO_EN_USO',recovered=False)
                if getattr(self,'wolf_retired_alts',None):
                    for k in self.wolf_retired_alts.intersection(self.wolf_alt_by_target.get(target,())):
                        self.wolf_retired_alts.discard(k);self.pending.appendleft(k)
                self.worker['reason']='ARCHIVO_EN_USO'
            except (OSError,ValueError,IndexError) as exc:
                if self.slug=='WOLF':
                    self.ready.pop(target,None);self.wolf_disk_verified.discard(target)
                    if hasattr(self,'wolf_diag_writes'):
                        record=self.wolf_diag_writes.setdefault(target,{'attempts':0})
                        cause=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r'[A-Z_]{2,60}',str(exc)) else type(exc).__name__
                        record.update(attempts=record['attempts']+1,last=cause,recovered=False)
                    self.worker['resource_write_errors']=self.worker.get('resource_write_errors',0)+1
                if getattr(self,'wolf_retired_alts',None):
                    for k in self.wolf_retired_alts.intersection(self.wolf_alt_by_target.get(target,())):
                        self.wolf_retired_alts.discard(k);self.pending.appendleft(k)
                self.worker['skipped']+=1;self.dirty.discard(target);recent.discard(target)
        self.live.update(resource_replacements=sum(n for n,c in self.ready.values()),resource_choices=sum(c for n,c in self.ready.values()))
        if self.slug=='WOLF':
            self.worker['disk_verified_resources']=len(self.wolf_disk_verified)
            self.live['skipped_fit']=sum(self.wolf_doc_fit.values())
            self.worker['layout_adjustments']=sum(d.layout_applied for d in self.docs.values())
            misses=defaultdict(int)
            for d in self.wolf_doc_misses.values():
                for k,v in d.items():misses[k]+=v
            self.worker['unmodified_candidates']=dict(misses)
            self.worker['partial_candidates']=sum(getattr(self,'wolf_doc_partial',{}).values())
            self.worker['dialogue_wrapped']=sum(getattr(d,'wrapped',0) for d in self.docs.values())
            self.worker['fit_alternatives']=sum(getattr(d,'fit_alternatives',0) for d in self.docs.values())
            self.worker['picture_fit_recovered']=sum(getattr(d,'picture_fit_recovered',0) for d in self.docs.values())
            self.worker['encoding_normalized']=sum(getattr(d,'encoding_normalized',0) for d in self.docs.values())
            self.worker['fit_retry_pending']=len(getattr(self.bank,'fit_requests',{}))
            by_reason=defaultdict(int)
            for reasons in getattr(self,'wolf_doc_lookup',{}).values():
                for k,v in reasons.items():by_reason[k]+=v
            self.worker['lookup_reasons']=dict(by_reason)
            self.worker['dialogue_incomplete']=misses.get('incomplete_dialogue',0)+misses.get('incomplete_page',0)
            if self.wolf_running:
                self.worker['background_applied']=max(0,self.live['resource_replacements']-self.worker.get('prelaunch_applied',0))
                if getattr(self,'fast_launch',False) and (not self.wolf_probe_pairs or verified_queue):
                    pairs=[]
                    candidates=sorted(self.wolf_disk_verified,key=lambda p:(0 if p==focus else 1 if p in recent else 2,p.as_posix())) if verified_queue else self.wolf_disk_verified
                    for p in candidates:
                        if p in self.docs:pairs.extend(getattr(self.docs[p],'probe_pairs',())[:24])
                        if len(pairs)>=24:break
                    self.wolf_probe_pairs=list(dict.fromkeys(pairs))[:24]
    def poll(self):
        if self.slug=='Bakin' or self.java_profile:self.poll_path('foreground-requests','read_foreground')
        self.poll_path('requests','read')
    def poll_path(self,name,offset):
        path=self.exchange/name
        if not path.exists():return
        with path.open('rb') as f:
            f.seek(getattr(self,offset));block=f.read(512*1024)
        for line in block.split(b'\n')[:-1]:
            setattr(self,offset,getattr(self,offset)+len(line)+1)
            try:
                a=line.decode('ascii').split('\t')
                if a==['READY']:
                    self.live['connected']=True;self.worker.update(state='active',reason='',catalog_status='conectado')
                    if self.bakin_profile or self.java_profile:self.worker['runtime_verified']=True
                elif len(a)==2 and a[0] in ('CAT','SCAN') and a[1].isdigit():
                    self.worker['catalog_scripts' if a[0]=='CAT' else 'catalog_scanned']=min(100000,int(a[1]))
                elif len(a)==5 and a[0]=='PROG' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(bridge_ticks=int(a[1]),catalog_scanned=int(a[2]),catalog_commands=int(a[3]),catalog_remaining=int(a[4]))
                elif self.slug=='Bakin' and len(a)==6 and a[0]=='DISPLAY' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(layout_fields=int(a[1]),glossary_fields=int(a[2]),layout_applied=int(a[3]),glossary_applied=int(a[4]),render_refreshed=int(a[5]))
                elif self.slug=='Bakin' and len(a)==6 and a[0]=='VISIBLE' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(visible_dialogues=int(a[1]),visible_choices=int(a[2]),visible_labels=int(a[3]),visible_fit=int(a[4]),visible_observed=int(a[5]))
                    self.live['native_visible']=sum(map(int,a[1:4]))
                elif self.slug=='Bakin' and len(a)==7 and a[0]=='AHEAD' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(ahead_requests=int(a[1]),ahead_applied=int(a[2]),deferred_commands=int(a[3]),description_fields=int(a[4]),description_applied=int(a[5]),visible_early=int(a[6]))
                elif self.slug=='Bakin' and len(a)==5 and a[0]=='DRAW' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(draw_applied=int(a[1]),draw_requests=int(a[2]),draw_dynamic_applied=int(a[3]),draw_fit_skipped=int(a[4]))
                elif self.slug=='Bakin' and len(a)==5 and a[0]=='QUALITY' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(short_cache_blocked=int(a[1]),short_answers_blocked=int(a[2]),draw_counter_parts=int(a[3]),draw_status_values=int(a[4]))
                elif self.slug=='Bakin' and len(a)==5 and a[0]=='DYNAMIC' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(display_aliases=int(a[1]),dynamic_requests=int(a[2]),dynamic_applied=int(a[3]),names_applied=int(a[4]))
                elif self.slug=='Bakin' and len(a)==8 and a[0]=='PRE' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(pre_dialogues=int(a[1]),pre_choices=int(a[2]),pre_ui=int(a[3]),pre_misses=int(a[4]),pre_timeouts=int(a[5]),pre_cache_hits=int(a[6]),pre_runs=int(a[7]))
                elif len(a)==2 and a[0]=='H' and a[1].isdigit():
                    k=int(a[1])
                    if self.java_profile and k in self.answers:
                        item=self.answers[k];self.java_visible(k,item)
                        if k in self.waiting:
                            (self.foreground if item[0]=='dialogue' else self.visible).appendleft(k)
                        elif k not in self.java_resolved:self.reply(k)
                    elif k in self.waiting:self.priority.append(k)
                    elif 0<k<=1000000 and k not in self.answers and len(self.high_requested)<160000:self.high_requested.add(k)
                elif len(a)==4 and a[0] in (('Q','P','V','F','B') if self.java_profile else ('Q','P','V','F') if self.slug=='Bakin' else ('Q','P')) and a[2] in (('choice','dialogue','layout','glossary','name') if self.slug=='Bakin' else ('choice','dialogue')) and len(a[3])<=13000 and a[1].isdigit():
                    k=int(a[1]);item=(a[2],decode(a[3]))
                    if not 0<k<=1000000 or k in self.answers or len(self.answers)>160000:continue
                    self.answers[k]=item
                    if self.java_profile and a[0]=='B':
                        self.bank.explicit_choices.add(item[1].strip().casefold())
                    visual=a[0] in ('V','F','B') or bool(self.java_profile and k in self.high_requested)
                    if self.java_profile:
                        self.high_requested.discard(k)
                        if visual:self.java_visible(k,item)
                    else:
                        if a[0]=='F':self.foreground_ids.add(k)
                        if visual:self.worker['visible_requests']=self.worker.get('visible_requests',0)+1
                    bucket={'choice':'choices','dialogue':'messages','layout':'layout_requests','glossary':'glossary_requests','name':'name_requests'}[a[2]]
                    if not visual:self.worker[bucket]=self.worker.get(bucket,0)+1
                    keys=self.bank.segments(*item)
                    if not keys:
                        self.worker['filtered']+=1;self.worker['filtered_'+a[2]]=self.worker.get('filtered_'+a[2],0)+1
                        if k in self.foreground_ids or self.bank.lookup(*item)!=item[1]:self.reply(k)
                        continue
                    if self.bank.lookup(*item)!=item[1]:self.reply(k)
                    else:
                        self.waiting.add(k)
                        if self.java_profile and visual:(self.foreground if item[0]=='dialogue' else self.visible).appendleft(k)
                        else:(self.foreground if a[0]=='F' else self.visible if visual else self.priority if a[0]=='P' or k in self.high_requested else self.layouts if self.slug=='Bakin' and item[0]=='layout' else self.urgent).append(k)
                elif self.java_profile and len(a)==5 and a[0]=='JAVA_PRIORITY' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(hidden_draws_skipped=int(a[1]),priority_requests=int(a[2]),startup_hits=int(a[3]),visible_wait_timeouts=int(a[4]))
                elif self.java_profile and len(a)==5 and a[0]=='TEXTRA' and all(v.isdigit() for v in a[1:]):
                    self.worker.update(textra_visible=int(a[1]),textra_applied=int(a[2]),typing_applied=int(a[3]),textra_late=int(a[4]))
                elif len(a)==2 and a[0] in ('A','SKIP','VA'):
                    k=int(a[1])
                    if k not in self.issued:continue
                    self.issued.remove(k)
                    if a[0]=='A':
                        self.live['native_replacements']+=1
                        if self.answers[k][0]=='choice':self.live['native_choices']+=1
                        if self.answers[k][0] in ('layout','glossary'):self.live['native_ui']=self.live.get('native_ui',0)+1
                    elif a[0]=='SKIP':self.live['skipped_fit']+=1
            except (ValueError,UnicodeError):self.worker['skipped']+=1
    def reply(self,k):
        item=self.answers[k];target=self.bank.lookup(*item)
        if target==item[1]:
            if self.java_profile and k not in self.foreground_ids:return
            if JP.search(item[1]) or self.java_profile:
                reason=item[0]+":"+self.bank.explain(*item)
                if self.java_profile and reason.endswith(':NAME_PRESERVED'):
                    self.worker['preserved_names']=self.worker.get('preserved_names',0)+1
                    self.java_resolved.add(k)
                    with (self.exchange/'answers').open('ab') as f:f.write((str(k)+'\t'+encode(item[1])+'\t'+encode(target)+'\n').encode('ascii'))
                    return
                causes=self.worker.setdefault('unresolved_causes',{})
                causes[reason]=causes.get(reason,0)+1
                if self.java_profile and k in self.foreground_ids:self.audit_java(item,reason)
            self.worker['unresolved_'+item[0]]=self.worker.get('unresolved_'+item[0],0)+1
            if k not in self.foreground_ids:return
        elif item[0]=='dialogue' and JP.search(item[1]):
            visible_parts=(protected(target) or []) if self.slug=='Bakin' else list(pieces(target))
            if any(active and JP.search(value) for active,value in visible_parts):
                self.worker['partial_dialogues']=self.worker.get('partial_dialogues',0)+1
                self.worker['unresolved_dialogue']=self.worker.get('unresolved_dialogue',0)+1
        if self.java_profile:
            self.java_resolved.add(k)
            if target!=item[1]:self.bank.remember_presentation(item[1],target)
        with (self.exchange/'answers').open('ab') as f:
            f.write((str(k)+'\t'+encode(item[1])+'\t'+encode(target)+'\n').encode('ascii'))
        self.issued.add(k)
    def work(self,warm=False,startup=False):
        try:
            if self.worker['state']=='unsupported':return
            self.bank=WolfBank(self.side/'engine',self.side,self.sha,self.s.opus,self.wolf_content_id,getattr(self,'wolf_related_content',())) if self.slug=='WOLF' else (BakinBank if self.slug=='Bakin' else JavaBank if self.java_profile else Bank)(self.side/'engine',self.side,self.sha,self.s.opus)
            if self.java_profile:self.bank.names.update(self.java_names)
            if self.dictionary:
                if not warm:
                    # Mantiene la primera frase ya comprobada, pero el catálogo vivo es el origen principal.
                    self.bank.outputs.update(self.dictionary.data.values())
                    def seed():
                        try:
                            folder=self.dictionary.locate()
                            if folder:self.dictionary.place(folder)
                        except (OSError,ValueError):self.worker['seed_error']='BAKIN_DICCIONARIO'
                    threading.Thread(target=seed,daemon=True).start()
                    # Priorizar lecturas de memoria incluso mientras OPUS aún no está cargado.
                else:return
            self.issued=set()
            if self.slug=='WOLF':
                self.docs.clear();self.slots.clear();self.pending.clear();self.dirty.clear();self.wolf_audit_only.clear();self.wolf_recent_dirty=set()
                self.worker.update(verified_mixed_page_queue=False,verified_unchanged_catalogs=0)
                self.worker.update(files=0,skipped=0,indexed=0,messages=0,choices=0,filtered=0,compressed_maps=0,database_files=0,picture_texts=0,image_text_assets=0,variable_dialogues=0,notification_dialogues=0,variable_choices=0,external_catalog_files=0,external_catalog_slots=0,skip_reasons={})
            # Only the explicit, interactive WOLF pass may process the
            # full queue. Never extend an install, a normal play or a
            # special native startup deadline.
            offline=self.slug=='WOLF' and warm and not startup and getattr(self,'wolf_offline',False)
            self.index()
            if self.slug=='WOLF' and not warm:
                # The warm bank is closed before the game starts. Retain
                # pending layout searches for verified indexed choices only;
                # already loaded databases remain deferred until exit.
                self.worker['fit_resumed']=self.bank.resume_fit(self.wolf_resume_fit,self.slots)
                self.worker['fit_retry_pending']=len(self.bank.fit_requests)
                self.wolf_resume_fit.clear()
            if not self.bridge and not self.docs:
                self.worker.update(state='unsupported',reason='SIN_RECURSOS_COMPATIBLES');return
            if self.slug!='Bakin' and not self.java_profile:
                if self.slug=='WOLF' and self.worker.get('last_error'):self.worker['previous_error']=self.worker['last_error'];self.worker.update(reason='',last_error='')
                self.worker['state']='prefetch'
            if self.slug=='WOLF':
                self.worker['pending']=len(self.pending)
                mode=startup_mode(self.wolf_policy,len(self.pending),self.worker.get('variable_dialogues',0),self.worker.get('startup_pending',0),self.worker.get('static_pending',0)) if warm else self.worker.get('startup_policy','cached')
                if warm and not startup and not offline and self.worker.get('verified_mixed_page_queue'):
                    mode='verified-entry'
                if offline:
                    mode='all-indexed'
                    self.worker.update(offline_phase='translating',offline_initial=len(self.pending))
                self.wolf_full=mode=='full';self.worker['startup_policy']=mode
                self.worker['preparation_complete']=False
                self.s.persist(True)
            until=time.monotonic()+preparation_budget(mode if self.slug=='WOLF' else '',startup,warm,self.slug=='WOLF')
            if startup and self.slug=='WOLF':until=min(until,getattr(self.s,'startup_deadline',getattr(self.s,'t0',time.monotonic())+15.0))
            refresh=time.monotonic()+2
            fit_budget=48 if startup else 96;iteration=0
            while not self.s.done.is_set():
                if self.bridge and not warm:
                    self.poll()
                    boot=self.exchange/'bridge-boot'
                    if boot.is_file() and safe(boot):self.worker['bridge_boot']=boot.read_text('utf8')[:100]
                    attach=self.exchange/'bridge-attach'
                    if attach.is_file() and safe(attach):
                        count=attach.read_text('ascii').strip()
                        if count.isdigit():self.worker['bridge_attachments']=int(count)
                    contract=self.exchange/'bridge-contract'
                    if contract.is_file() and safe(contract):self.worker['bridge_contract']=contract.read_text('utf8')[:100]
                    hooks=self.exchange/'bridge-hooks'
                    if hooks.is_file() and safe(hooks):self.worker['presentation_hooks']=hooks.read_text('utf8')[:1600]
                    display_error=self.exchange/'bridge-display-error'
                    if display_error.is_file() and safe(display_error):self.worker['display_error']=display_error.read_text('utf8')[:100]
                    error=self.exchange/'bridge-error'
                    if error.is_file() and safe(error):
                        self.worker['bridge_error']=error.read_text('utf8')[:100]
                if self.java_profile and self.java_scan is not None:
                    # Poll the runtime before reading a large archive. Once a
                    # visible string arrives, process it without scanning first.
                    if not self.foreground and not self.visible:self.scan_java(256)
                    elif not warm and len(self.pending)<12:self.scan_java(16)
                if warm and startup and self.slug=='WOLF' and self.s.preparation_early.is_set():
                    self.worker['startup_policy']='manual-early';break
                if offline and (self.s.preparation_early.is_set() or self.s.session.get('preparation_ui_error')):break
                if warm and ((not offline and time.monotonic()>=until) or (not self.pending and self.java_scan is None and not (self.slug=='WOLF' and self.wolf_full and fit_budget and self.bank.fit_requests)) or (startup and mode=='opening' and not any(not self.bank.prior(*k) and k not in self.bank.rejected for k in self.wolf_start_priority))):break
                bulk_batch=self.slug=='WOLF' and not startup and (not warm or offline or mode=='verified-entry') and getattr(self.bank,'bulk_profile',False)
                ids=[]
                for queue in (self.foreground,self.visible,self.priority,self.urgent,self.layouts):
                    # No mezclar textos ya visibles con un lote largo de fondo.
                    if ids and (self.slug=='Bakin' or self.java_profile):break
                    if self.java_profile and queue is self.priority and self.java_ahead:break
                    while queue and len(ids)<(1 if self.java_profile else 3 if self.slug=='Bakin' and queue is self.visible else 6):
                        k=queue.popleft()
                        if k in self.waiting:
                            ids.append(k);self.waiting.remove(k)
                if ids:
                    batch=[t for k in ids for t in self.bank.segments(*self.answers[k])]
                else:
                    batch=[]
                    if self.java_profile:
                        while self.java_ahead and not batch:
                            item=self.java_ahead.popleft()
                            if not self.bank.prior(*item) and item not in self.bank.rejected:batch.append(item)
                    while self.pending and len(batch)<(1 if self.java_profile and self.live['connected'] else 2 if self.java_profile and not warm else 16 if bulk_batch else 6):
                        item=self.pending.popleft()
                        if self.slug=='WOLF' and (self.bank.prior(*item) or item in self.bank.rejected):continue
                        if bulk_batch:
                            from wolf_launch import retired_dialogue_alternative
                            if retired_dialogue_alternative(item,self.wolf_page_primary,self.wolf_alt_uses,self.wolf_disk_verified,self.docs):
                                self.wolf_retired_alts.add(item);continue
                        if self.java_profile:
                            self.java_queued.discard(item)
                            if self.bank.prior(*item) or item in self.bank.rejected:continue
                        batch.append(item)
                fit_batch=[]
                if self.slug=='WOLF' and fit_budget>0 and self.bank.fit_requests and (not batch or (iteration%10==0 and (not startup or self.wolf_full or mode=='static'))):
                    fit_batch=self.bank.retry_fit(min(4,fit_budget));fit_budget-=max(1,len(fit_batch))
                    for item in fit_batch:self.dirty.update(self.slots.get(item,()))
                    self.worker['fit_retry_pending']=len(self.bank.fit_requests)
                    self.worker['fit_retried']=self.s.opus.get('fit_retried',0)
                iteration+=1
                if batch:
                    # Las respuestas de memoria recién completadas no deben esperar a otro lote OPUS.
                    self.bank.infer(batch)
                    if bulk_batch:
                        from wolf_launch import prioritize_failed_assemblies
                        failed=[k for k in batch if k in self.bank.rejected]
                        if failed:
                            repaired=prioritize_failed_assemblies(self.pending,failed,self.wolf_alt_repairs,self.bank.known,self.bank.rejected)
                            if repaired is not None:
                                self.pending.clear();self.pending.extend(repaired)
                                self.worker['assembly_repair_batches']=self.worker.get('assembly_repair_batches',0)+1
                    for k in ids:self.reply(k)
                    for item in batch:
                        affected={p for p in self.slots.get(item,()) if not isinstance(self.docs[p],Visible)}
                        self.dirty.update(affected)
                        if self.slug=='WOLF' and (self.worker.get('verified_mixed_page_queue') or self.worker.get('legacy_live_map_queue')):
                            self.wolf_recent_dirty.update(affected)
                self.worker.update(pending=len(self.pending)+len(self.waiting),indexed=len(self.bank.known))
                if warm and self.slug=='WOLF':self.s.persist()
                if self.slug=='WOLF' and ((warm and not offline) or not batch):
                    self.worker['opening_pending']=sum(not self.bank.prior(*k) for k in self.wolf_opening)
                    self.worker['startup_pending']=sum(not self.bank.prior(*k) for k in self.wolf_start_priority)
                    self.worker['repair_pending']=sum(not self.bank.prior(*k) for k in self.wolf_repair)
                    
                if self.slug=='WOLF':self.coverage()
                if self.java_profile:
                    self.worker.update(pending_visible=len(self.waiting & self.java_presented),pending_background=len(self.pending)+len(self.waiting-self.java_presented),pending_ahead=len(self.java_ahead))
                    self.bank.flush_presentation()
                active=(getattr(self,'wolf_active_target',None) or getattr(self,'evtext_focus_target',None)) if self.slug=='WOLF' and (self.worker.get('verified_mixed_page_queue') or self.worker.get('legacy_live_map_queue')) else None
                if self.dirty and not offline and not (startup and self.slug=='WOLF' and self.wolf_full) and (time.monotonic()>=refresh or not batch or active in self.dirty and active in getattr(self,'wolf_recent_dirty',())):
                    self.flush(8);refresh=time.monotonic()+2
                if not batch and not fit_batch:
                    if self.java_profile and self.live['connected'] and not self.s.opus.get('ready') and not self.s.done.is_set():
                        self.bank.load('en')
                    if self.slug=='Bakin' and self.dictionary and not self.s.opus.get('ready'):
                        self.bank.load(self.bakin_profile['lang'] if self.bakin_profile and self.bakin_profile['lang'] in ('en','ja') else 'ja')
                    if self.bridge and not self.live['connected'] and time.monotonic()-self.s.t0>20:
                        self.worker.update(state='unconfirmed',reason=('BAKIN_CLR_'+('SIN_CATALOGO' if self.worker.get('bridge_boot') else 'SIN_ARRANQUE')) if self.activation else ('JAVA_SIN_CONEXION_'+('SIN_RENDERIZADOR' if self.worker.get('bridge_boot') else 'SIN_PREMAIN') if self.java_profile else self.bakin_rejection or self.slug.upper()+'_SIN_PUENTE'),catalog_status='sin_conexion')
                    elif self.worker['state']=='prefetch':self.worker['state']='resources'
                    self.s.done.wait(.065 if self.bridge else .4)
            if warm:
                if offline:
                    self.worker.update(offline_phase='writing',pending=len(self.pending))
                    self.s.persist(True)
                self.flush()
                if self.slug=='WOLF' and startup and self.wolf_full and not self.s.preparation_early.is_set() and not self.s.done.is_set():
                    while fit_budget>0 and self.bank.fit_requests and not self.s.preparation_early.is_set():
                        fitted=self.bank.retry_fit(min(4,fit_budget));fit_budget-=max(1,len(fitted))
                        for item in fitted:self.dirty.update(self.slots.get(item,()))
                        self.worker['fit_retried']=self.s.opus.get('fit_retried',0);self.s.persist()
                    self.flush()
            if self.slug=='WOLF' and warm:
                self.wolf_resume_fit=dict(self.bank.fit_requests)
                self.worker['fit_retry_pending']=len(self.wolf_resume_fit)
                self.coverage(True)
                self.worker.update(prelaunch_applied=self.live['resource_replacements'],prelaunch_pending=len(self.pending),prelaunch_rejected=len(self.bank.rejected),opening_pending=sum(not self.bank.prior(*k) for k in self.wolf_opening),preparation_complete=not self.pending and not self.worker.get('unresolved_keys',0))
                if startup:
                    # Only exact values verified by read-back on disk.
                    # Prioritize opening resources and distribute samples.
                    from itertools import zip_longest
                    docs=sorted((d for p,d in self.docs.items() if p in self.wolf_disk_verified and getattr(d,'probe_pairs',None)),key=lambda d:getattr(d,'opening_rank',1))
                    primary=[d.probe_pairs for d in docs if getattr(d,'opening_rank',1)==0]
                    other=[d.probe_pairs for d in docs if getattr(d,'opening_rank',1)!=0]
                    unique={}
                    for group in (primary,other):
                        for row in zip_longest(*group):
                            for pair in row:
                                if pair is not None:unique.setdefault(pair,None)
                            if len(unique)>=24:break
                        if len(unique)>=24:break
                    self.wolf_probe_pairs=list(unique)[:24]
                    self.worker['native_probe_basis']='disk_verified_fields'

            if self.slug=='WOLF' and not warm and getattr(self.s,'game_exited',None) is not None and self.s.game_exited.is_set():
                # The live game is gone; finish committing verified pending resources
                # to its private copy, not the original and not an in-memory database.
                before=self.live['resource_replacements'];self.wolf_running=False
                self.dirty.update(self.wolf_deferred);self.flush(after_exit=True)
                from wolf_archive import legacy_aliases
                try:
                    self.wolf_alias_sources=legacy_aliases(self.wolf_source,self.copy,self.side,self.worker,basic_folder=self.wolf_basic_folder)
                    from wolf_archive import legacy_script_aliases
                    self.wolf_script_alias_sources=legacy_script_aliases(self.home,self.copy,self.side,self.worker,self.wolf_basic_folder)
                except (OSError,ValueError,UnicodeError) as e:self.worker['legacy_path_error']=type(e).__name__
                self.worker.update(postexit_applied=max(0,self.live['resource_replacements']-before),next_open_applied=self.live['resource_replacements'],deferred_static_files=len(self.dirty))
                self.wolf_deferred.clear();self.coverage(True)
                self.s.persist(True)
        except Exception as exc:
            self.s.error(('WOLF_'+self.s.opus.get('phase','resource').upper()) if self.slug=='WOLF' else 'ADAPTADOR',exc)
        finally:
            if self.bank:self.bank.close()



