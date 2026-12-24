"""Validated private-copy handoff. No OPUS, archive unpacking or resource parser
on the normal play path. The installer and the background worker own those.
Metadata is a freshness check for a local receipt, not a cryptographic claim
against a malicious local writer. Original data is never modified.
"""
import json,os,re,tempfile,time
from pathlib import Path
from wolf_archive import ordinary,archives,sha
from wolf_launch import native_basic_folder,check_private_locale,paired_english_folders
from wolf_storage import RECEIPT as STORAGE_RECEIPT

RECEIPT='wolf-fast-ready-v1.json'
BUDGET=15.0
MAX_ENTRIES=15000
PATTERN=re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,63}')
HEX=re.compile(r'[a-f0-9]{64}')
TEXT_EXT={'.mps','.dat','.project','.txt','.csv','.tsv','.json','.data','.wolf'}
FIXED_FOLDERS=('MapData','Text','Evtext','AddLanguage','EventCSV')
STATS=('mixed_prepared_v35','native_basic_mode','archive_phase','archive_formats','native_status','native_core_files',
       'native_locale_core','native_companion_status','catalog_imports','legacy_path_acp','legacy_path_aliases',
       'legacy_path_unresolved','legacy_asset_aliases','legacy_asset_unresolved','disk_verified_resources',
       'opening_pending','static_pending','candidate_keys','unresolved_keys','rejected_keys','npc_script_fields',
       'npc_script_pages','npc_script_pages_applied','interaction_scan_revision','interaction_fields','interaction_applied','interaction_pending_keys','interaction_coverage','notification_dialogues','event_csv_files',
       'event_csv_slots','files','messages','choices','indexed','fit_retry_pending','legacy_evtext_state','verified_evtext_reader','verified_evtext_files','verified_evtext_slots','evtext_encoding_lines_isolated','local_diagnostics','local_diagnostics_fields','legacy_evtext_files','legacy_evtext_slots','legacy_script_aliases','legacy_script_alias_unresolved','indirect_display_contract','indirect_display_dialogues','media_clone_files','media_clone_bytes','media_copy_files','media_copy_bytes','media_clone_supported','legacy_asset_link_files','legacy_asset_link_bytes','my_live_alias_updates','my_live_alias_errors','my_verified_ui_fields','redundant_alternatives_skipped','assembly_repair_batches')

def checkpoint(deadline,clock=time.monotonic):
    if deadline is not None and clock()>=deadline:raise TimeoutError('WOLF_ARRANQUE_LIMITE')

def file_stamp(path):
    if not ordinary(path) or not path.is_file():raise ValueError('WOLF_LISTO_RUTA')
    s=path.stat()
    # ctime is a change timestamp on Unix and creation timestamp on Windows;
    # mtime, size and identity are the portable local freshness signal.
    return [s.st_size,s.st_mtime_ns,s.st_ino]

def snapshot(root,folders,deadline=None,legacy_scripts=False):
    root=Path(root);data=root/'Data'
    if not all(ordinary(p) and p.is_dir() for p in (root,data)):raise ValueError('WOLF_LISTO_RUTA')
    result={}
    def include(path):
        checkpoint(deadline)
        if len(result)>=MAX_ENTRIES:raise ValueError('WOLF_LISTO_LIMITE')
        result[path.relative_to(root).as_posix()]=file_stamp(path)
    for p in data.iterdir():
        checkpoint(deadline)
        if p.suffix.lower() in ('.wolf','.data') and (p.is_file() or p.is_symlink()):include(p)
    p=root/'Data.wolf'
    if p.exists() or p.is_symlink():include(p)
    # Case-insensitive directory names on Windows; exact actual paths on
    # POSIX. Scope extra event folders to the inspected reader.
    extra=()
    if legacy_scripts:
        extra=tuple(p.name for p in data.iterdir() if p.name.casefold() in ('evtext','evtext2') and ordinary(p) and p.is_dir())
    existing={p.name.casefold():p.name for p in data.iterdir() if ordinary(p) and p.is_dir()}
    for folder in sorted({existing.get(f.casefold(),f) for f in set(folders)|set(FIXED_FOLDERS)|set(extra)}):
        if not PATTERN.fullmatch(folder):raise ValueError('WOLF_LISTO_LOCALE')
        path=data/folder
        if not path.exists() and not path.is_symlink():continue
        if not ordinary(path) or not path.is_dir():raise ValueError('WOLF_LISTO_RUTA')
        for base,dirs,files in os.walk(path,followlinks=False):
            checkpoint(deadline);base=Path(base)
            if any(not ordinary(base/n) for n in dirs):raise ValueError('WOLF_LISTO_RUTA')
            for n in files:
                checkpoint(deadline)
                p=base/n
                if p.suffix.lower() in TEXT_EXT:include(p)
    # Export receipt is itself a freshness input, not parsed again on play.
    p=root/'receipt.json'
    if p.exists() or p.is_symlink():include(p)
    return result

def source_label(ad,path):
    if path==ad.home:return 'original'
    if path.parent!=ad.side or not re.fullmatch(r'wolf-export-v1(?:-[A-Za-z0-9_-]{1,64})?|wolf-catalog-source-v1',path.name):
        raise ValueError('WOLF_LISTO_FUENTE')
    return path.name

def source_path(ad,label):
    if label=='original':return ad.home
    if not isinstance(label,str) or not re.fullmatch(r'wolf-export-v1(?:-[A-Za-z0-9_-]{1,64})?|wolf-catalog-source-v1',label):
        raise ValueError('WOLF_LISTO_FUENTE')
    path=ad.side/label
    if not ordinary(path) or not path.is_dir():raise ValueError('WOLF_LISTO_FUENTE')
    return path

def valid_private(ad,folder,locales,deadline=None,verify_exe=True):
    checkpoint(deadline)
    if not all(ordinary(p) and p.is_dir() for p in (ad.side,ad.copy,ad.copy/'Data')):raise ValueError('WOLF_LISTO_RUTA')
    receipt=ad.copy/'.ia-copia-3'
    if not ordinary(receipt) or not receipt.is_file() or receipt.stat().st_size>128 or receipt.read_text()!=ad.sha:
        raise ValueError('WOLF_LISTO_COPIA')
    exe=ad.copy/ad.game.name
    if not ordinary(exe) or not exe.is_file() or verify_exe and sha(exe)!=ad.sha:raise ValueError('WOLF_LISTO_EXE')
    explicit=native_basic_folder(ad.copy,None)
    if explicit not in (None,folder):raise ValueError('WOLF_LISTO_CAMBIO_IDIOMA')
    if explicit is None and folder!='BasicData' and folder not in paired_english_folders(ad.home):
        raise ValueError('WOLF_LISTO_CAMBIO_IDIOMA')
    # Check the exact native locale and ensure the imported packed inputs do
    # not compete with the translated loose resources.
    for locale in locales:
        checkpoint(deadline)
        if locale!='BasicData' or archives(ad.home,locale):check_private_locale(ad.copy,locale)
        for pack in archives(ad.home,locale):
            candidate=ad.copy/pack.relative_to(ad.home)
            if candidate.exists() or candidate.is_symlink():raise ValueError('WOLF_LISTO_PAQUETE')
    # Imported text archives must not reappear in the private launch path.
    for name in ('Evtext','AddLanguage'):
        if ad.worker.get('catalog_imports',{}).get(name,{}).get('state')=='loose_verified':
            pack=ad.copy/'Data'/(name+'.wolf')
            if pack.exists() or pack.is_symlink():raise ValueError('WOLF_LISTO_PAQUETE')
    # The default loose games sometimes omit Game.dat/TileSetData.dat.
    # Require the same minimum validated common-event and map files here.
    basic=ad.copy/'Data'/folder
    if not ordinary(basic) or not basic.is_dir() or not any(ordinary(p) and p.is_file() for p in basic.glob('CommonEvent.dat')):
        raise ValueError('WOLF_LISTO_BASE')
    maps=ad.copy/'Data'/'MapData'
    if not ordinary(maps) or not maps.is_dir() or not any(ordinary(p) and p.is_file() for p in maps.glob('*.mps')):
        raise ValueError('WOLF_LISTO_MAPAS')
    checkpoint(deadline)
    return file_stamp(exe)

def save_ready(ad):
    """Only after a completed, structurally validated install or clean exit."""
    w=ad.worker
    if w.get('state') in ('error','unsupported') or w.get('native_core_unparsed',0) or w.get('resource_write_errors',0) or w.get('disk_readback_failures',0):
        return False
    if getattr(getattr(ad,'native_startup',None),'profile',False):return False
    if (ad.copy/STORAGE_RECEIPT).exists():return False
    if not ad.docs or not getattr(ad,'wolf_disk_verified',set()):return False
    active=ad.wolf_basic_folder
    locales={active:ad.wolf_source,**ad.wolf_locale_sources}
    names=sorted(locales)
    explicit=native_basic_folder(ad.copy,None)
    folder=explicit if explicit in locales else active
    stamp=valid_private(ad,folder,names)
    from wolf_memory import content_identity
    identities=dict(getattr(ad,'fast_identities',{}))
    identities[active]=ad.wolf_content_id
    for f in names:
        if f not in identities:identities[f]=content_identity(ad.home,ad.sha,f)
    paths={source_label(ad,p):p for p in [ad.home,*locales.values()]}
    catalog=source_label(ad,ad.wolf_catalog_source) if ad.wolf_catalog_source else None
    if catalog:paths[catalog]=ad.wolf_catalog_source
    legacy_scripts=w.get('legacy_evtext_state')=='validated_reader'
    sources={name:snapshot(p,names,legacy_scripts=legacy_scripts) for name,p in paths.items()}
    previous=getattr(ad,'fast_source_stamps',None)
    if previous is not None and previous!=sources:raise ValueError('WOLF_LISTO_ORIGEN_CAMBIO')
    aliases=sorted(getattr(ad,'wolf_alias_sources',()) or ())
    private=snapshot(ad.copy,names,legacy_scripts=legacy_scripts)
    # Exact previously verified resources, not counters from newly scanned
    # background subset. Preserve counts before static files can be re-read.
    ready={}
    for path,counts in getattr(ad,'ready',{}).items():
        if path not in ad.wolf_disk_verified:continue
        rel=path.relative_to(ad.copy).as_posix()
        if rel in private:ready[rel]=list(counts)
    script_aliases=sorted(getattr(ad,'wolf_script_alias_sources',()) or ())
    record=dict(schema=1,game=ad.sha,content=identities[folder],identities=identities,
                related=list(dict.fromkeys((*getattr(ad,'wolf_related_content',()),*identities.values()))),folder=folder,
                locales={f:source_label(ad,p) for f,p in locales.items()},catalog=catalog,
                source_stamps=sources,private_stamps=private,exe_stamp=stamp,aliases=aliases,legacy_scripts=legacy_scripts,ready_resources=ready,script_aliases=script_aliases,
                stats={k:w[k] for k in STATS if k in w},
                applied=int(ad.live.get('resource_replacements',0)),choices=int(ad.live.get('resource_choices',0)))
    path=ad.side/RECEIPT
    if path.is_symlink() or path.exists() and not ordinary(path):raise ValueError('WOLF_LISTO_RUTA')
    raw=json.dumps(record,ensure_ascii=True,separators=(',',':')).encode()
    if len(raw)>8<<20:raise ValueError('WOLF_LISTO_LIMITE')
    with tempfile.NamedTemporaryFile(dir=ad.side,delete=False) as f:
        tmp=Path(f.name);f.write(raw)
    try:tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)
    ad.fast_source_stamps=sources;ad.fast_identities=identities
    w['fast_ready_state']='saved'
    return True

def restore_ready(ad,deadline):
    """Validate portable freshness and reconstruct only the worker context.
    On failure no game files are opened for writing. Missing/changed inputs
    require the installer to repair; no hidden long re-import on play.
    """
    checkpoint(deadline)
    path=ad.side/RECEIPT
    if not ordinary(path) or not path.is_file() or path.stat().st_size>8<<20:raise ValueError('WOLF_LISTO_REINSTALAR')
    r=json.loads(path.read_text('utf8'))
    if r.get('schema')!=1 or r.get('game')!=ad.sha or not HEX.fullmatch(r.get('content','')):raise ValueError('WOLF_LISTO_REINSTALAR')
    folder=r['folder'];locales=r['locales'];related=r['related'];identities=r['identities']
    if not isinstance(locales,dict) or not 1<=len(locales)<=3 or folder not in locales or any(not PATTERN.fullmatch(f) for f in locales):raise ValueError('WOLF_LISTO_LOCALE')
    if not isinstance(identities,dict) or set(identities)!=set(locales) or any(not isinstance(v,str) or not HEX.fullmatch(v) for v in identities.values()) or identities[folder]!=r['content']:raise ValueError('WOLF_LISTO_MEMORIA')
    explicit=native_basic_folder(ad.copy,None)
    if explicit in locales:folder=explicit
    if not isinstance(related,list) or len(related)>8 or any(not HEX.fullmatch(s) for s in related):raise ValueError('WOLF_LISTO_MEMORIA')
    if (ad.copy/STORAGE_RECEIPT).exists() or (ad.copy/STORAGE_RECEIPT).is_symlink():raise ValueError('WOLF_LISTO_RESTAURAR')
    if valid_private(ad,folder,locales,deadline,verify_exe=False)!=r['exe_stamp']:raise ValueError('WOLF_LISTO_EXE')
    for name in ('Evtext','AddLanguage'):
        if r.get('stats',{}).get('catalog_imports',{}).get(name,{}).get('state')=='loose_verified':
            pack=ad.copy/'Data'/(name+'.wolf')
            if pack.exists() or pack.is_symlink():raise ValueError('WOLF_LISTO_PAQUETE')
    paths={k:source_path(ad,k) for k in set(locales.values())|{'original'}}
    catalog=r.get('catalog')
    if catalog is not None:
        if catalog!='wolf-catalog-source-v1':raise ValueError('WOLF_LISTO_FUENTE')
        paths[catalog]=source_path(ad,catalog)
    if set(paths)!=set(r['source_stamps']):raise ValueError('WOLF_LISTO_FUENTE')
    legacy_scripts=r.get('legacy_scripts',False)
    if type(legacy_scripts) is not bool:raise ValueError('WOLF_LISTO_RUTA')
    for label,p in paths.items():
        if snapshot(p,locales,deadline,legacy_scripts)!=r['source_stamps'][label]:raise ValueError('WOLF_LISTO_ORIGEN_CAMBIO')
    if snapshot(ad.copy,locales,deadline,legacy_scripts)!=r['private_stamps']:raise ValueError('WOLF_LISTO_COPIA_CAMBIO')
    explicit=native_basic_folder(ad.copy,None)
    aliases=r.get('aliases',[])
    if not isinstance(aliases,list) or len(aliases)>2048 or any(not isinstance(a,str) or Path(a).name!=a for a in aliases):raise ValueError('WOLF_LISTO_ALIAS')
    ready=r.get('ready_resources',{})
    if not isinstance(ready,dict) or len(ready)>MAX_ENTRIES:raise ValueError('WOLF_LISTO_RECURSOS')
    verified={}
    for rel,counts in ready.items():
        if rel not in r['private_stamps'] or not isinstance(counts,list) or len(counts)!=2 or any(type(n) is not int or not 0<=n<=1000000 for n in counts):raise ValueError('WOLF_LISTO_RECURSOS')
        p=ad.copy/rel
        if not p.is_relative_to(ad.copy) or '..' in Path(rel).parts or Path(rel).is_absolute():raise ValueError('WOLF_LISTO_RECURSOS')
        verified[p]=tuple(counts)
    script_aliases=r.get('script_aliases',[])
    stamp_keys={p.casefold() for p in r['private_stamps']}
    if not isinstance(script_aliases,list) or len(script_aliases)>2048 or any(not isinstance(a,str) or a not in stamp_keys for a in script_aliases):raise ValueError('WOLF_LISTO_ALIAS')
    checkpoint(deadline)
    ad.ready=verified;ad.wolf_disk_verified=set(verified);ad.wolf_script_alias_sources=set(script_aliases)
    ad.wolf_basic_folder=folder;ad.wolf_locale_retained=explicit is None and folder!='BasicData'
    ad.wolf_source=paths[locales[folder]]
    ad.wolf_locale_sources={f:paths[label] for f,label in locales.items()}
    ad.wolf_catalog_source=paths[catalog] if catalog else None
    ad.wolf_content_id=identities[folder];ad.wolf_related_content=tuple(v for v in related if v!=ad.wolf_content_id);ad.fast_identities=identities
    ad.wolf_alias_sources=set(aliases);ad.fast_source_stamps=r['source_stamps']
    ad.procgame=ad.copy/ad.game.name
    ad.fast_launch=True
    w=ad.worker
    w.update({k:r['stats'][k] for k in STATS if k in r['stats']})
    w.update(state='launch_ready',startup_policy='cached-background',fast_ready_state='reused',
             native_basic_folder=folder,native_prepared_locales=list(locales),
             native_locale_selection='retained_selection' if ad.wolf_locale_retained else 'game_config' if explicit else 'default',
             content_sha=ad.wolf_content_id[:12],prelaunch_applied=r['applied'],pending=max(0,w.get('unresolved_keys',0)-w.get('rejected_keys',0)),pending_estimate=True,
             prelaunch_pending=w.get('unresolved_keys',0),startup_prior_applied=r['applied'],
             startup_prior_choices=r['choices'],presentation_verified=False)
    ad.live.update(resource_replacements=r['applied'],resource_choices=r['choices'])
    return True
