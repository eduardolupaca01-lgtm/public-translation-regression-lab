"""Private WOLF archive import. No modification of the original or of protection flags."""
import hashlib,json,os,shutil,stat,subprocess,tempfile,re,zipfile
from pathlib import Path
from wolf_text import Resource

def ordinary(p):
    try:
        s=p.lstat()
        return not (stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400))
    except OSError:return False

def sha(p):
    if not ordinary(p) or not p.is_file():raise ValueError('ARCHIVO_RUTA')
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def packed_english_locale(home,folder):
    # Only the game's own selected English pack. Other language packs stay
    # completely untouched; no guessed aliases or language config edits.
    return bool(re.fullmatch(r'(?:R18_)?BasicData_EN',folder,re.I) and
                ordinary(home/'Data'/(folder+'.wolf')) and
                (home/'Data'/(folder+'.wolf')).is_file() and
                not (home/'Data.wolf').exists())

def archives(home,basic_folder='BasicData'):
    # Never treat image/audio packs as text or remove them from a split game.
    if basic_folder!='BasicData' and not packed_english_locale(home,basic_folder):return []
    if (home/'Data.wolf').is_file():return [home/'Data.wolf']
    return [home/n for n in ('Data/'+basic_folder+'.wolf','Data/MapData.wolf') if (home/n).is_file()]

def alternate_dx8(home):
    """Recognize the alternate extension by bounded metadata only."""
    data=home/'Data'
    if not ordinary(data) or not data.is_dir():return {}
    result={}
    for name in ('BasicData.data','MapData.data'):
        p=data/name
        try:
            if not ordinary(p) or not p.is_file():return {}
            size=p.stat().st_size
            with p.open('rb') as f:h=f.read(64)
            if len(h)!=64 or h[:4]!=b'DX\x08\x00':return {}
            n=int.from_bytes(h[4:8],'little')
            start=int.from_bytes(h[8:16],'little')
            table=int.from_bytes(h[16:24],'little')
            if not n or not 64<=start<table<size:return {}
            result[name]='DX8'
        except OSError:return {}
    return result

def preview_open_dx8(home,worker):
    """Explicit laboratory preflight for the open, stored profile only.

    No export/installation, archive provider, memory sampler or game launch
    is invoked. Standard WOLF launch gates remain unchanged until runtime
    presentation of this profile can also be independently established.
    """
    from wolf_dx8 import verify_open_core
    worker.pop('dx8_preview',None)
    worker.update(dx8_preview_state='checking',dx8_preview_reason='',presentation_verified=False)
    try:
        core=verify_open_core(home/'Data')
    except (OSError,ValueError) as exc:
        code=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r'DX8_[A-Z_]+',str(exc)) else 'DX8_IO'
        worker.update(dx8_preview_state='unsupported',dx8_preview_reason=code)
        return None
    worker.update(dx8_preview_state='resources_verified',dx8_preview_reason='',dx8_preview=core.report)
    return core

def open_dx8_report(home):
    """Bounded report for the compiled WOLF preview. No document content."""
    worker={}
    preview_open_dx8(home,worker)
    return dict(schema='ia-wolf-dx8-preview-v1',**worker)

def profile(path):
    with path.open('rb') as f:h=f.read(4)
    if h[:2]==b'DX':return 'DX'+str(int.from_bytes(h[2:4],'little'))
    return 'cabecera-no-publica'

def walk(data):
    if not ordinary(data) or not data.is_dir():raise ValueError('ARCHIVO_DATOS')
    files=[];size=0
    for folder,dirs,names in os.walk(data,followlinks=False):
        base=Path(folder)
        if any(not ordinary(base/n) for n in dirs+names):raise ValueError('ARCHIVO_ENLACE')
        for n in names:
            f=base/n
            if not f.is_file() or f.suffix.lower() in ('.exe','.dll','.bat','.cmd','.ps1','.lnk','.msi','.com','.scr'):
                raise ValueError('ARCHIVO_TIPO')
            files.append(f);size+=f.stat().st_size
            if len(files)>30000 or size>4<<30:raise ValueError('ARCHIVO_LIMITE')
    return files

def resource_kind(p,raw):
    # Format metadata only, no literal dialogue bytes or keys in diagnostics.
    if raw[:16]==bytes(10)+b'WOLFM\0':
        return {'kind':'map','format':int.from_bytes(raw[16:20],'little'),'version':int.from_bytes(raw[20:24],'little'),'mode':raw[24] if len(raw)>24 else None}
    if raw[:6]==b'\0W\0\0OL':
        return {'kind':'database' if raw[7:10]==b'FM\0' else 'common','marker':raw[10] if len(raw)>10 else None,'unicode':raw[6:7]==b'U'}
    return {'kind':'unrecognized_header'}

def verify(data,worker=None,basic_folder='BasicData',input_packs=None):
    files=walk(data)
    basic=data/basic_folder
    if basic_folder!='BasicData':
        # A split locale must have its own complete core, not an unrelated
        # default folder or a partial export that masks a missing archive.
        if not all(ordinary(basic/n) and (basic/n).is_file() and (basic/n).stat().st_size>0 for n in ('Game.dat','TileSetData.dat','CommonEvent.dat','DataBase.dat','CDataBase.dat','SysDatabase.dat')):
            raise ValueError('ARCHIVO_LOCALE_INCOMPLETO')
        # A provider can leave the split input archives beside its output.
        # Admit only the exact names AND bytes of the known inputs; never
        # accept an extra locale, a replacement archive, or a guessed alias.
        for p in files:
            rel=p.relative_to(data)
            if rel.parts[0] in (basic_folder,'MapData'):continue
            if len(rel.parts)!=1 or not input_packs or input_packs.get(rel.name)!=sha(p):
                raise ValueError('ARCHIVO_LOCALE_DISTINTO')
    common=basic/'CommonEvent.dat';maps=sorted((data/'MapData').glob('*.mps'))
    if not common.is_file() or not maps:raise ValueError('ARCHIVO_SIN_MAPAS_EVENTOS')
    sources=[common,*maps]
    for n in ('DataBase.dat','CDataBase.dat','SysDatabase.dat'):
        p=basic/n
        if p.is_file() and p.with_suffix('.project').is_file():sources.append(p)
        elif basic_folder!='BasicData':raise ValueError('ARCHIVO_LOCALE_ESQUEMA')
    slots=0;total=0;valid=0;problems=[];critical=0
    for p in sources:
        size=p.stat().st_size;total+=size
        if size>32<<20 or total>160<<20:raise ValueError('ARCHIVO_TEXTO_LIMITE')
        project=None;raw=p.read_bytes()
        try:
            if p.suffix=='.dat' and p!=common:
                meta=p.with_suffix('.project')
                if meta.stat().st_size>16<<20:raise ValueError('ARCHIVO_ESQUEMA_LIMITE')
                project=meta.read_bytes()
            doc=Resource(raw,project);slots+=len(doc.slots);valid+=1
        except (ValueError,IndexError,UnicodeError,RecursionError,KeyError) as e:
            code=str(e) if isinstance(e,ValueError) and re.fullmatch(r'[A-Z_Ñ]{2,48}',str(e)) else type(e).__name__
            core=p==common or p in maps or basic_folder!='BasicData'
            critical+=int(core)
            problems.append(dict(file=p.relative_to(data).as_posix(),bytes=size,code=code,critical=core,**resource_kind(p,raw)))
    if worker is not None:
        worker.update(archive_valid_resources=valid,archive_rejected_resources=len(problems),
                      archive_critical_rejections=critical,archive_checks=problems[:12],archive_candidate_slots=slots)
    # A typed optional database may have a newer schema. Retain it exactly as
    # extracted; it must not prevent translation of verified maps/events.
    # Never relax the structural contract for the core common events or maps.
    if critical:raise ValueError('ARCHIVO_RECURSOS_NO_COMPATIBLES')
    if not slots:raise ValueError('ARCHIVO_SIN_TEXTO_VERIFICABLE')
    return files,valid,slots

def probe_archive(side,data,worker,identity,basic_folder='BasicData'):
    # A bounded, private diagnostic sample. It is never delivered to a server.
    # Original assets, saves, executables, provider logs/keys are not collected.
    if not ordinary(data) or not data.is_dir():return
    target=side/'wolf-probe-v20.zip';tmp=None
    try:
        files=walk(data);total=0;selected=[]
        with tempfile.NamedTemporaryFile(dir=side,prefix='wolf-probe-',suffix='.tmp',delete=False) as f:tmp=Path(f.name)
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as out:
            for p in files:
                rel=p.relative_to(data).as_posix()
                if not re.fullmatch(r'(?i)(?:'+re.escape(basic_folder)+r'/(?:CommonEvent\.dat|(?:CDataBase|DataBase|SysDatabase)\.(?:dat|project))|MapData/[^/]+\.mps|(?:Evtext|AddLanguage)/.+\.(?:txt|csv|json|dat|project|tsv))',rel):continue
                if re.search(r'(?i)key|password|protect',p.name):continue
                size=p.stat().st_size
                if size>32<<20 or total+size>96<<20:continue
                total+=size;selected.append({'name':rel,'bytes':size,'sha256':sha(p)})
                out.write(p,'Data/'+rel)
            out.writestr('informe.json',json.dumps({'schema':'ia-wolf-probe-v20','identity':identity,'checks':worker.get('archive_checks',[]),'selected':selected},ensure_ascii=False))
        if target.exists() and not ordinary(target):raise ValueError('ARCHIVO_PROBE_RUTA')
        tmp.replace(target);worker.update(archive_probe=target.name,archive_probe_files=len(selected))
    except (ValueError,OSError,RecursionError) as exc:
        worker['archive_probe_error']=type(exc).__name__
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def provider_run(provider,stage,game):
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    # No unprotect, repack, password/keys, or logging of archive contents.
    r=subprocess.run([str(provider),str(stage/game.name)],cwd=stage,shell=False,
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                     timeout=45 if game.name in ('AddLanguage.wolf','Evtext.wolf') else 300,creationflags=flags)
    return r.returncode

def stage_locale_config(stage,folder):
    """Set the exact requested folder in the isolated reader stage only.
    Preserve the original/private INI byte-for-byte."""
    from wolf_launch import native_basic_folder
    path=stage/'Game.ini'
    if native_basic_folder(stage,None)==folder:return
    if not path.exists():
        path.write_bytes(('[DEFAULT]\r\nNextBoot_BasicFolder='+folder+'\r\n').encode('ascii'));return
    raw=path.read_bytes()
    utf16=raw.startswith((b'\xff\xfe',b'\xfe\xff'))
    codec='utf-16-le' if raw.startswith(b'\xff\xfe') else 'utf-16-be' if utf16 else 'latin1'
    bom=raw[:2] if utf16 else b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    value=raw[len(bom):].decode(codec)
    lines=value.splitlines(keepends=True);section='';found=False;insert=None
    for i,line in enumerate(lines):
        stripped=line.strip()
        if stripped.startswith('[') and stripped.endswith(']'):
            section=stripped[1:-1].casefold()
            if section=='default':insert=i+1
        elif section=='default' and '=' in stripped and stripped.split('=',1)[0].strip().casefold()=='nextboot_basicfolder':
            end='\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else '\r' if line.endswith('\r') else ''
            lines[i]='NextBoot_BasicFolder='+folder+end;found=True
    if not found:
        new='NextBoot_BasicFolder='+folder+'\r\n'
        if insert is None:lines.extend(('\r\n[DEFAULT]\r\n',new))
        else:
            if not lines[insert-1].endswith(('\n','\r')):lines[insert-1]+='\r\n'
            lines.insert(insert,new)
    path.write_bytes(bom+''.join(lines).encode(codec))
    if native_basic_folder(stage,None)!=folder:raise ValueError('ARCHIVO_LOCALE_CAMBIO')


def obtain(home,side,game,provider,worker,runner=provider_run,basic_folder='BasicData',config_root=None):
    packs=archives(home,basic_folder)
    if not packs:return None
    worker.update(archive_formats={p.name:profile(p) for p in packs},archive_phase='inspect',archive_basic_folder=basic_folder,
                  archive_auxiliary=[n for n in ('AddLanguage.wolf','Evtext.wolf') if (home/'Data'/n).is_file()])
    if not ordinary(provider) or not provider.is_file():raise ValueError('ARCHIVO_LECTOR_NO_DISPONIBLE')
    identity={'version':1,'game':sha(game),'archives':{p.relative_to(home).as_posix():sha(p) for p in packs}}
    input_packs={p.name:identity['archives'][p.relative_to(home).as_posix()] for p in packs if p.parent==home/'Data'}
    if config_root is not None:
        from wolf_launch import native_basic_folder
        if native_basic_folder(config_root)!=basic_folder:raise ValueError('ARCHIVO_LOCALE_CAMBIO')
    worker['archive_config_source']='private' if config_root is not None and config_root!=home else 'original'
    cached=side/('wolf-export-v1' if basic_folder=='BasicData' else 'wolf-export-v1-'+basic_folder)
    if cached.exists():
        # Never silently adopt an unrelated export or one changed by another tool.
        if not ordinary(cached) or not ordinary(cached/'receipt.json'):raise ValueError('ARCHIVO_EXPORTACION_DISTINTA')
        saved=json.loads((cached/'receipt.json').read_text('utf8'))
        if saved.get('identity')!=identity:raise ValueError('ARCHIVO_EXPORTACION_DISTINTA')
        files,count,slots=verify(cached/'Data',worker,basic_folder,input_packs)
        if saved.get('files')!={p.relative_to(cached/'Data').as_posix():sha(p) for p in files}:raise ValueError('ARCHIVO_EXPORTACION_DISTINTA')
        worker.update(archive_phase='structurally_verified',archive_files=count,archive_slots=slots,archive_reused=True)
        discover_auxiliary(home,side,provider,worker,runner)
        return cached
    worker['archive_phase']='extract_private'
    with tempfile.TemporaryDirectory(prefix='wolf-import-',dir=side,ignore_cleanup_errors=True) as tmp:
        stage=Path(tmp);shutil.copyfile(game,stage/game.name)
        ini=(config_root if config_root is not None else home)/'Game.ini'
        if ordinary(ini) and ini.is_file() and ini.stat().st_size<=1<<20:shutil.copyfile(ini,stage/'Game.ini')
        if basic_folder!='BasicData':stage_locale_config(stage,basic_folder)
        for p in packs:
            dst=stage/p.relative_to(home);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dst)
        # No original path is given to the archive provider.
        code=runner(provider,stage,game) or 0
        worker['archive_reader_exit']=code
        # Full-game detection may fail for a single Data.wolf. Try the
        # documented direct-file entry in a fresh isolated directory only.
        if (code or not (stage/'Data').is_dir()) and len(packs)==1 and packs[0].name=='Data.wolf':
            direct=stage/'direct';direct.mkdir()
            shutil.copyfile(packs[0],direct/'Data.wolf')
            direct_code=runner(provider,direct,packs[0]) or 0
            worker.update(archive_direct_exit=direct_code,archive_reader_mode='direct_file')
            if not direct_code and (direct/'Data').is_dir():
                if (stage/'Data').exists():shutil.rmtree(stage/'Data')
                (direct/'Data').rename(stage/'Data')
                code=0
        # The game-mode provider can miss a non-default language pack.
        # Retry each named split archive independently, using its supported
        # direct-file entry. Never relabel a default extraction as English.
        if basic_folder!='BasicData' and (code or not (stage/'Data'/basic_folder/'CommonEvent.dat').is_file() or
                (any(p.stem=='MapData' for p in packs) and not (stage/'Data/MapData').is_dir())):
            result=stage/'locale-result';result.mkdir()
            for p in packs:
                direct=stage/('direct-'+p.stem);direct.mkdir()
                shutil.copyfile(game,direct/game.name)
                if (stage/'Game.ini').is_file():shutil.copyfile(stage/'Game.ini',direct/'Game.ini')
                shutil.copyfile(p,direct/p.name)
                dc=runner(provider,direct,p) or 0
                worker.setdefault('archive_locale_direct',{})[p.name]=dc
                roots=[q for q in (direct/p.stem,direct/'Data'/p.stem) if ordinary(q) and q.is_dir()]
                if dc or len(roots)!=1:raise ValueError('ARCHIVO_LOCALE_LECTOR')
                root=roots[0]
                walk(root);root.rename(result/p.stem)
            shutil.rmtree(stage/'Data',ignore_errors=True);result.rename(stage/'Data');code=0
        if code:raise ValueError('ARCHIVO_LECTOR_FALLO')
        # Split packs may coexist with a loose companion directory. Import it
        # only when that component wasn't packed; never override extracted data.
        for n in (basic_folder,'MapData'):
            dst=stage/'Data'/n;src=home/'Data'/n
            if not dst.exists() and src.is_dir() and not any(p.stem==n or p.stem=='Data' for p in packs):
                walk(src);shutil.copytree(src,dst)
        data=stage/'Data'
        worker['archive_phase']='validate_extracted'
        try:_,count,slots=verify(data,worker,basic_folder,input_packs)
        except (ValueError,OSError,IndexError,KeyError) as exc:
            probe_archive(side,data,worker,identity,basic_folder)
            raise
        manifest={p.relative_to(data).as_posix():sha(p) for p in walk(data)}
        export=stage/'export';export.mkdir();data.rename(export/'Data')
        (export/'receipt.json').write_text(json.dumps({'identity':identity,'files':manifest},sort_keys=True),encoding='utf8')
        export.rename(cached)
    worker.update(archive_phase='structurally_verified',archive_files=count,archive_slots=slots,archive_reused=False)
    discover_auxiliary(home,side,provider,worker,runner)
    return cached

def discover_auxiliary(home,side,provider,worker,runner):
    """Study optional external script/catalog packs without changing runtime precedence."""
    info={};receipt=side/'wolf-aux-receipt-v1.json';previous={}
    try:
        if ordinary(receipt) and receipt.is_file() and receipt.stat().st_size<1<<20:previous=json.loads(receipt.read_text('utf8'))
    except (OSError,ValueError):pass
    fingerprint=sha(provider);records={}
    for name in ('AddLanguage','Evtext'):
        src=home/'Data'/(name+'.wolf')
        if not ordinary(src) or not src.is_file():continue
        status={'state':'unverified','format':profile(src)};identity=None
        try:
            identity={'archive':sha(src),'provider':fingerprint}
            prior=previous.get(name,{})
            if prior.get('identity')==identity and isinstance(prior.get('status'),dict):
                prior_status=prior['status'];bundle=side/('wolf-aux-'+name+'.zip')
                if not prior_status.get('probe') or ordinary(bundle) and bundle.is_file():
                    info[name]=dict(prior_status,reused=True);records[name]=prior;continue
            if src.stat().st_size>512<<20:raise ValueError('ARCHIVO_AUX_LIMITE')
            with tempfile.TemporaryDirectory(prefix='wolf-aux-',dir=side,ignore_cleanup_errors=True) as tmp:
                stage=Path(tmp);target=stage/src.name;shutil.copyfile(src,target)
                code=runner(provider,stage,target) or 0
                status['exit']=code
                root=stage/name
                if code or not root.is_dir():status['state']='reader_failed'
                else:
                    files=walk(root);ext={}
                    for p in files:ext[p.suffix.lower()]=ext.get(p.suffix.lower(),0)+1
                    status.update(state='catalog_unverified',files=len(files),text_files=sum(ext.get(e,0) for e in ('.txt','.csv','.tsv','.json')),extensions=ext)
                    # Local diagnostic sample of text resources only. No archive
                    # or keys, and never upload these files automatically.
                    bundle=side/('wolf-aux-'+name+'.zip')
                    if bundle.exists() and not ordinary(bundle):raise ValueError('ARCHIVO_AUX_RUTA')
                    with tempfile.NamedTemporaryFile(dir=side,delete=False) as f:archive=Path(f.name)
                    try:
                        total=0
                        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
                            for p in files:
                                if p.suffix.lower() not in ('.txt','.csv','.tsv','.json') or re.search(r'(?i)key|password|protect',p.name):continue
                                size=p.stat().st_size
                                if size>4<<20 or total+size>48<<20:continue
                                z.write(p,name+'/'+p.relative_to(root).as_posix());total+=size
                        archive.replace(bundle);status['probe']=bundle.name
                    finally:archive.unlink(missing_ok=True)
        except (OSError,ValueError,subprocess.TimeoutExpired) as exc:status['error']=type(exc).__name__
        info[name]=status
        if identity is not None:records[name]={'identity':identity,'status':status}
    if info:
        worker['archive_auxiliary_status']=info
        if not receipt.exists() or ordinary(receipt):
            with tempfile.NamedTemporaryFile(dir=side,delete=False) as f:tmp=Path(f.name)
            try:tmp.write_text(json.dumps(records,ensure_ascii=False),'utf8');tmp.replace(receipt)
            except OSError:worker['archive_auxiliary_receipt_error']='IO'
            finally:tmp.unlink(missing_ok=True)

def apply_export(home,copy,export,basic_folder='BasicData',basic_only=False,retain_verified=False):
    packs=archives(home,basic_folder)
    input_packs={p.name:sha(p) for p in packs if p.parent==home/'Data'}
    data=export/'Data';files,_,_=verify(data,basic_folder=basic_folder,input_packs=input_packs)
    if basic_only:
        if basic_folder not in ('BasicData_EN','R18_BasicData_EN'):raise ValueError('ARCHIVO_LOCALE_DISTINTO')
        packs=[p for p in packs if p.name==basic_folder+'.wolf']
        files=[p for p in files if p.relative_to(data).parts[0]==basic_folder]
    # Check all competing private inputs before any overwrite. A retained
    # provider input must never be copied back over a differing private file.
    for p in packs:
        dst=copy/p.relative_to(home)
        if dst.exists() and sha(dst)!=sha(p):raise ValueError('ARCHIVO_COPIA_DISTINTA')
    # Every write targets only the private copy. Keep non-text split packs.
    for p in files:
        relative=p.relative_to(data)
        if len(relative.parts)==1 and relative.name in input_packs:continue
        # Keep existing private save data where games put saves under Data.
        target=copy/'Data'/relative
        if target.exists() and (p.suffix.lower() in ('.sav','.save') or any(part.casefold() in ('save','savedata','saves') for part in relative.parts)):continue
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.parent.resolve().is_relative_to(copy.resolve()) or (target.exists() and not ordinary(target)):
            raise ValueError('ARCHIVO_DESTINO')
        if target.exists() and p.suffix.lower() in ('.png','.jpg','.jpeg','.bmp','.ogg','.wav','.edg','.ico','.clip') and target.stat().st_size==p.stat().st_size:
            # The existing private assets need not be rewritten at every launch.
            continue
        if ((retain_verified or basic_folder in ('BasicData_EN','R18_BasicData_EN')) and target.is_file() and
                p.suffix.lower() in ('.mps','.dat') and p.stat().st_size<=32<<20 and target.stat().st_size<=32<<20):
            # A repeated packed-English launch must not reset previously
            # localized maps/common/DB to original before the cache applies.
            # Both original and private resources must reopen with exactly
            # the same structural bytes, including commands and numeric cells.
            try:
                original=p.read_bytes();current=target.read_bytes()
                if original==current:continue
                project=p.with_suffix('.project')
                if p.suffix.lower()=='.mps' or p.name=='CommonEvent.dat' or (project.is_file() and ordinary(project)):
                    from wolf_text import DISPLAY_CALL_MAPS
                    doc=Resource(original,project.read_bytes() if project.is_file() else None,
                                 display_call_profile=True if hashlib.sha256(original).hexdigest() in DISPLAY_CALL_MAPS else None)
                    if retain_verified:
                        from wolf_launch import retained_slot_coverage
                        if retained_slot_coverage(doc,current) is not None:continue
                    elif doc.same_structure(doc.reopen(current)):continue
            except (ValueError,OSError,IndexError,UnicodeError):pass
        shutil.copyfile(p,target)
    # Only after full validation/copy, remove the duplicated packed files
    # competing with the loose resources. Original archives never change.
    for p in packs:
        dst=copy/p.relative_to(home)
        if dst.exists():
            if sha(dst)!=sha(p):raise ValueError('ARCHIVO_COPIA_DISTINTA')
            dst.unlink()

def same_export_maps(primary,companion):
    def manifest(root):
        data=root/'Data/MapData'
        return {p.relative_to(data).as_posix():sha(p) for p in walk(data)}
    a=manifest(primary);b=manifest(companion)
    if not a or a!=b:raise ValueError('ARCHIVO_LOCALE_MAPAS_DISTINTOS')
    return True


def ansi_codec():
    """Convert legacy narrow CP932 file names as the current Windows ACP does."""
    if os.name!='nt':return None,None
    import ctypes
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    acp=k.GetACP()
    if acp==932:return acp,None
    f=k.MultiByteToWideChar
    f.argtypes=[ctypes.c_uint,ctypes.c_ulong,ctypes.c_char_p,ctypes.c_int,ctypes.c_wchar_p,ctypes.c_int]
    f.restype=ctypes.c_int
    def convert(raw):
        n=f(acp,0,raw,len(raw),None,0)
        if not n:raise UnicodeError('ANSI_PATH')
        buf=ctypes.create_unicode_buffer(n)
        if f(acp,0,raw,len(raw),buf,n)!=n:raise UnicodeError('ANSI_PATH')
        return buf[:n]
    return acp,convert

MEDIA_EXCLUDE=frozenset(('basicdata','mapdata','save','savedata','saves','backup','backups','system','script','scripts','text','evtext','addlanguage','ia traductora','.local'))
MEDIA_EXT=frozenset(('.png','.bmp','.jpg','.jpeg','.webp','.ogg','.wav','.mp3','.flac','.mid','.ico','.edg'))
def windows_component(name):
    return bool(name and name not in ('.','..') and name[-1] not in ' .' and
        not any(c in name for c in '/\\:*?"<>|') and not any(ord(c)<32 for c in name) and
        name.split('.')[0].upper() not in ('CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))))

def legacy_media_aliases(source,copy,side,worker,convert,acp=1252,private_links=False):
    """Only media files with a reversible, unique alias under the private Data tree."""
    worker.update(legacy_asset_aliases=0,legacy_asset_unresolved=0,legacy_asset_bytes=0)
    data=source/'Data';private=copy/'Data'
    if not ordinary(data) or not ordinary(private):return
    files=[];reasons={};truncated=False;examined=0
    def fail(reason):reasons[reason]=reasons.get(reason,0)+1
    # WOLF accepts custom subdirectories for graphics/sound. Do not assume
    # standard folder names, but scan media extensions only and exclude all
    # save/script/database paths and reparse points.
    for folder,dirs,names in os.walk(data,followlinks=False):
        base=Path(folder)
        dirs[:]=[n for n in dirs if n.casefold() not in MEDIA_EXCLUDE and ordinary(base/n)]
        for n in names:
            examined+=1
            p=base/n
            if ordinary(p) and p.is_file() and p.suffix.lower() in MEDIA_EXT:
                files.append(p.relative_to(data))
            if len(files)>=30000 or examined>=80000:truncated=True;break
        if truncated:break
    if truncated:
        worker['legacy_asset_unresolved']=1;worker['legacy_asset_limit']=True;return
    original={p.as_posix().casefold() for p in files};targets={}
    def reverse(n):
        # Inverse only if strictly reversible through the actual ACP. A
        # filename containing ordinary Latin letters is not guessed at.
        if n.isascii():return n
        value=n.encode('cp'+str(acp)).decode('cp932')
        if not re.search('[ぁ-ヿ一-鿿]',value) or convert(value.encode('cp932'))!=n:raise UnicodeError('MEDIA_INVERSA')
        return value
    for rel in files:
        possibilities=[]
        for direction,mapper in (('forward',lambda n:convert(n.encode('cp932'))),('reverse',reverse)):
            try:parts=tuple(mapper(n) for n in rel.parts)
            except (UnicodeError,LookupError):continue
            alias=Path(*parts)
            if alias==rel:continue
            key=alias.as_posix().casefold()
            if not all(windows_component(n) for n in parts) or alias.suffix.lower() not in MEDIA_EXT:
                fail('invalid_component');continue
            # Existing canonical path is sufficient only when its exact
            # content matches. No ambiguous alias may overwrite it.
            if key in original:
                if key!=rel.as_posix().casefold():
                    try:
                        if not ordinary(private/alias) or sha(private/rel)!=sha(private/alias):fail('original_collision')
                    except (OSError,ValueError):fail('original_collision')
                continue
            possibilities.append((key,rel,alias,direction))
        if not possibilities and not rel.as_posix().isascii():
            try:rel.as_posix().encode('cp932')
            except UnicodeError:
                try:tuple(reverse(n) for n in rel.parts)
                except (UnicodeError,LookupError):fail('conversion')
        for key,rel,alias,direction in possibilities:
            if key in targets:
                if targets[key] and targets[key][0]==rel:continue
                targets[key]=None;fail('alias_collision')
            else:targets[key]=(rel,alias,direction)
    size=0;count=0;inverse=0;linked=0;link_bytes=0
    for pair in targets.values():
        if pair is None:continue
        rel,alias,direction=pair;src=private/rel;dst=private/alias
        try:
            if not ordinary(src) or not src.is_file() or not src.resolve().is_relative_to(private.resolve()):raise ValueError('MEDIA_ORIGEN')
            if any(not ordinary(parent) for parent in src.parents if parent!=private and parent.is_relative_to(private)):raise ValueError('MEDIA_RUTA')
            # Check every ancestor before any mkdir or write.
            cursor=private
            for component in alias.parts[:-1]:
                cursor=cursor/component
                if cursor.exists():
                    if not ordinary(cursor) or not cursor.is_dir():raise ValueError('MEDIA_RUTA')
                else:cursor.mkdir()
            if not dst.parent.resolve().is_relative_to(private.resolve()):raise ValueError('MEDIA_RUTA')
            n=src.stat().st_size
            # Only internal aliases of an independently copied private asset.
            # Never link an original asset, an unverified destination, or a
            # symlink/reparse point. Existing equal aliases can be deduplicated.
            independent=(private_links and ordinary(data/rel) and (data/rel).is_file()
                         and not os.path.samefile(src,data/rel))
            if dst.exists() or dst.is_symlink():
                if not ordinary(dst) or not dst.is_file() or sha(dst)!=sha(src):raise ValueError('MEDIA_COLISION')
                if independent and not os.path.samefile(src,dst):
                    temp=None
                    try:
                        with tempfile.TemporaryDirectory(dir=dst.parent) as d:
                            temp=Path(d)/'alias';os.link(src,temp)
                            if not os.path.samefile(src,temp) or os.path.samefile(temp,data/rel):raise ValueError('MEDIA_LINK')
                            os.replace(temp,dst)
                    except (OSError,ValueError):pass # Keep verified independent copy.
            else:
                if independent:
                    try:os.link(src,dst)
                    except OSError:pass
                if not dst.exists():
                    if size+n>256<<20:raise ValueError('MEDIA_LIMITE')
                    with src.open('rb') as a,dst.open('xb') as b:
                        try:shutil.copyfileobj(a,b)
                        except OSError:
                            b.close();dst.unlink(missing_ok=True);raise
                    size+=n
            if independent and os.path.samefile(src,dst):
                linked+=1;link_bytes+=n
            count+=1;inverse+=int(direction=='reverse')
        except (OSError,ValueError) as exc:fail(str(exc) if isinstance(exc,ValueError) and str(exc).startswith('MEDIA_') else 'io')
    worker.update(legacy_asset_aliases=count,legacy_asset_unresolved=sum(reasons.values()),legacy_asset_bytes=size,
                  legacy_asset_inverse=inverse,legacy_asset_examined=len(files),legacy_asset_reasons=reasons,
                  legacy_asset_link_files=linked,legacy_asset_link_bytes=link_bytes)

def legacy_aliases(source,copy,side,worker,decoder=None,basic_folder=None):
    """Legacy map/media paths, preserving canonical names and private contents."""
    acp,convert=ansi_codec() if decoder is None else (1252,decoder)
    worker.update(legacy_path_acp=acp,legacy_path_aliases=0,legacy_path_unresolved=0,legacy_asset_aliases=0,legacy_asset_unresolved=0,legacy_asset_bytes=0)
    if convert is None:return
    from wolf_launch import native_basic_folder
    common=source/'Data'/(basic_folder or native_basic_folder(copy))/'CommonEvent.dat'
    if not ordinary(common) or not common.is_file():return
    with common.open('rb') as f:
        if f.read(11)[:10]!=b'\0W\0\0OL\0FC\0':return
    from wolf_text import MY_DISPLAY_CORE
    legacy_media_aliases(source,copy,side,worker,convert,acp,private_links=common.stat().st_size<=32<<20 and sha(common)==MY_DISPLAY_CORE)
    original=source/'Data/MapData';private=copy/'Data/MapData'
    if not ordinary(original) or not ordinary(private):return
    receipt=side/'wolf-path-aliases-v1.json';owned={}
    if receipt.exists():
        if not ordinary(receipt):raise ValueError('ARCHIVO_ALIAS_RUTA')
        previous=json.loads(receipt.read_text('utf8'))
        if previous.get('acp')==acp:owned=previous.get('files',{})
    current={};sources={};failures=0
    original_names={p.name.casefold() for p in original.glob('*.mps')}
    targets={}
    for p in original.glob('*.mps'):
        try:name=convert(p.name.encode('cp932'))
        except UnicodeError:failures+=1;continue
        if name==p.name:continue
        if not name or name[-1] in ' .' or any(c in name for c in '/\\:*?"<>|') or any(ord(c)<32 for c in name) or name.casefold() in original_names:
            failures+=1;continue
        key=name.casefold()
        if key in targets:targets[key]=None;failures+=1
        else:targets[key]=(p.name,name)
    for value in targets.values():
        if value is None:continue
        srcname,name=value;src=private/srcname;dst=private/name
        if not ordinary(src) or not src.is_file():failures+=1;continue
        wanted=sha(src)
        if dst.exists():
            if not ordinary(dst) or not dst.is_file():failures+=1;continue
            have=sha(dst)
            if have!=wanted and have!=owned.get(name):failures+=1;continue
        if not dst.exists() or sha(dst)!=wanted:
            with tempfile.NamedTemporaryFile(dir=private,delete=False) as handle:tmp=Path(handle.name)
            try:shutil.copyfile(src,tmp);tmp.replace(dst)
            finally:tmp.unlink(missing_ok=True)
        current[name]=wanted;sources[name]=srcname
    # Never remove unrecognized files. Persist only aliases created or verified.
    with tempfile.NamedTemporaryFile(dir=side,delete=False) as handle:tmp=Path(handle.name)
    try:tmp.write_text(json.dumps({'acp':acp,'files':current,'sources':sources},ensure_ascii=False),'utf8');tmp.replace(receipt)
    finally:tmp.unlink(missing_ok=True)
    worker.update(legacy_path_aliases=len(current),legacy_path_unresolved=failures)
    return {n.casefold() for n in sources.values()}

def prepare_map_alias_update(copy,side,canonical,raw):
    """Validate every alias before writing either name. Only translator-owned
    aliases with exact recorded contents can change; game originals are never
    linked or touched. On sharing violation the caller retries later."""
    private=copy/'Data'/'MapData';receipt=side/'wolf-path-aliases-v1.json'
    if (canonical.parent!=private or any(not ordinary(p) or not p.is_dir() for p in (copy,copy/'Data',private,side))
        or not ordinary(receipt) or not receipt.is_file() or receipt.stat().st_size>2<<20):
        raise PermissionError('ALIAS_RECIBO')
    try:
        rec=json.loads(receipt.read_text('utf8'));files=rec['files'];sources=rec['sources']
        if not isinstance(files,dict) or not isinstance(sources,dict) or set(files)!=set(sources):raise ValueError('ALIAS_RECIBO')
        desired=hashlib.sha256(raw).hexdigest();aliases=[]
        for name,source in sources.items():
            if not isinstance(source,str) or source.casefold()!=canonical.name.casefold():continue
            if (not windows_component(name) or name.casefold()==canonical.name.casefold()
                or Path(name).suffix.lower()!='.mps'):raise ValueError('ALIAS_RUTA')
            dest=private/name
            if not ordinary(dest) or not dest.is_file() or sha(dest) not in (files[name],desired):raise ValueError('ALIAS_COLISION')
            aliases.append((name,dest))
        if not aliases:raise ValueError('ALIAS_AUSENTE')
    except (OSError,ValueError,KeyError,TypeError) as exc:raise PermissionError('ALIAS_RECIBO') from exc
    def apply():
        changed=False
        for name,dest in aliases:
            if sha(dest) not in (files[name],desired):raise ValueError('ALIAS_COLISION')
            if sha(dest)!=desired:
                with tempfile.NamedTemporaryFile(dir=private,delete=False) as f:
                    tmp=Path(f.name);f.write(raw)
                try:tmp.replace(dest)
                finally:tmp.unlink(missing_ok=True)
                if sha(dest)!=desired:raise ValueError('ALIAS_LECTURA')
                changed=True
            files[name]=desired
        # Persist ownership even if a prior interrupted write already matched.
        with tempfile.NamedTemporaryFile(dir=side,delete=False) as f:tmp=Path(f.name)
        try:tmp.write_text(json.dumps(rec,ensure_ascii=False),'utf8');tmp.replace(receipt)
        finally:tmp.unlink(missing_ok=True)
        return changed
    return apply

def install_catalogs(home,copy,side,worker,verified_reader=False):
    """Materialize complete auxiliary archives as loose, verified local files."""
    from wolf_catalog import catalog_kind,ExternalCatalog
    root=side/'wolf-catalog-source-v1';receipt=side/'wolf-aux-receipt-v1.json'
    if not ordinary(receipt) or not receipt.is_file():return None
    records=json.loads(receipt.read_text('utf8'));applied={}
    for name in ('AddLanguage','Evtext'):
        pack=home/'Data'/(name+'.wolf');bundle=side/('wolf-aux-'+name+'.zip')
        if not ordinary(pack) or not pack.is_file() or not ordinary(bundle) or not bundle.is_file():continue
        record=records.get(name,{});status=record.get('status',{})
        report={'state':'unverified'};applied[name]=report
        try:
            if record.get('identity',{}).get('archive')!=sha(pack) or status.get('state')!='catalog_unverified':raise ValueError('CATALOGO_ORIGEN')
            with zipfile.ZipFile(bundle) as z:
                items=z.infolist();total=0;seen=set();selected=0
                if not items or len(items)!=status.get('files') or len(items)>3000:raise ValueError('CATALOGO_INCOMPLETO')
                entries=[]
                for i in items:
                    rel=Path(i.filename)
                    if i.is_dir() or rel.is_absolute() or '\\' in i.filename or any(part in ('..','.') or ':' in part for part in rel.parts) or not rel.parts or rel.parts[0]!=name or rel.suffix.lower() not in ('.txt','.csv','.tsv','.json') or i.file_size>4<<20 or (i.external_attr>>16)&0o170000==0o120000 or i.filename.casefold() in seen:
                        raise ValueError('CATALOGO_RUTA')
                    seen.add(i.filename.casefold());total+=i.file_size
                    if total>48<<20:raise ValueError('CATALOGO_LIMITE')
                    raw=z.read(i);kind=catalog_kind(rel,verified_reader=verified_reader)
                    if kind:
                        try:
                            doc=ExternalCatalog(raw,kind);selected+=len(doc.slots)
                            report['encoding_lines_isolated']=report.get('encoding_lines_isolated',0)+len(getattr(doc,'bad_lines',()))
                            report['recognized_files']=report.get('recognized_files',0)+1
                        except (ValueError,UnicodeError):report['unrecognized']=report.get('unrecognized',0)+1
                    else:report['not_selected']=report.get('not_selected',0)+1
                    entries.append((rel,raw))
                if not selected:raise ValueError('CATALOGO_SIN_CAMPOS_VERIFICADOS')
                # Stage all languages, not just ENG. Original archive remains
                # in the original game and is removed from private copy only
                # after every exact file is present at its expected path.
                for rel,raw in entries:
                    # Reuse only a private, already materialized script paired
                    # with this exact original and structurally identical
                    # controls/actor markers. The import source stays pristine.
                    source=root/'Data'/rel;private=copy/'Data'/rel;keep=None
                    if (verified_reader and name=='Evtext' and ordinary(source) and source.is_file() and ordinary(private) and private.is_file()
                            and source.resolve().is_relative_to(root.resolve()) and private.resolve().is_relative_to(copy.resolve())):
                        try:
                            if source.stat().st_size==len(raw) and source.read_bytes()==raw and private.stat().st_size<=4<<20:
                                old=private.read_bytes()
                                if old!=raw:
                                    kind=catalog_kind(rel,verified_reader=True)
                                    if kind:
                                        original=ExternalCatalog(raw,kind)
                                        from wolf_launch import retained_slot_coverage
                                        if retained_slot_coverage(original,old) is not None:
                                            keep=old;report['preserved_localized_files']=report.get('preserved_localized_files',0)+1
                        except (OSError,ValueError,UnicodeError):pass
                    for base in (root,copy):
                        target=base/'Data'/rel;target.parent.mkdir(parents=True,exist_ok=True)
                        if not target.resolve().is_relative_to(base.resolve()) or target.exists() and not ordinary(target):
                            raise ValueError('CATALOGO_DESTINO')
                        expected=keep if base==copy and keep is not None else raw
                        if not target.exists() or target.read_bytes()!=expected:
                            with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                                temp=Path(f.name);f.write(expected)
                            try:temp.replace(target)
                            finally:temp.unlink(missing_ok=True)
                    if private.read_bytes()!=(keep if keep is not None else raw):raise ValueError('CATALOGO_COPIA')
                dst=copy/'Data'/pack.name
                if dst.exists():
                    if sha(dst)!=sha(pack):raise ValueError('CATALOGO_PAQUETE_DISTINTO')
                    dst.unlink()
                report.update(state='loose_verified',files=len(entries),slots=selected,selected_language='ENG' if name=='AddLanguage' else 'original')
        except (OSError,ValueError,zipfile.BadZipFile,UnicodeError,RuntimeError) as exc:
            report.update(state='retained_archive',reason=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r'CATALOGO_[A-Z_]+',str(exc)) else type(exc).__name__)
            # Do not run an incomplete auxiliary copy, preserve the original
            # package if it was not safely materialized.
            dst=copy/'Data'/pack.name
            if not dst.exists():shutil.copyfile(pack,dst)
    if applied:worker['catalog_imports']=applied
    return root if any(x['state']=='loose_verified' for x in applied.values()) else None


def legacy_script_aliases(home,copy,side,worker,basic_folder,decoder=None):
    """Private script aliases only for an exact inspected legacy loader.

    No original writes and no file links. An existing alias may only be
    refreshed if it is identical to the canonical source or the previous
    translator-owned alias. During play, aliased scripts remain deferred.
    """
    from wolf_catalog import legacy_evtext_contract,legacy_evtext_directories,ExternalCatalog
    worker.update(legacy_script_aliases=0,legacy_script_alias_unresolved=0)
    if not legacy_evtext_contract(home,basic_folder):return set()
    acp,convert=ansi_codec() if decoder is None else (1252,decoder)
    if convert is None:return set()
    receipt=side/'wolf-script-aliases-v1.json';owned={}
    if receipt.exists() or receipt.is_symlink():
        if not ordinary(receipt) or receipt.stat().st_size>1<<20:raise ValueError('ARCHIVO_ALIAS_SCRIPT')
        previous=json.loads(receipt.read_text('utf8'))
        if previous.get('acp')==acp:owned=previous.get('files',{})
    data=home/'Data';private=copy/'Data';targets={};sources=set();current={};failed=0
    for directory in legacy_evtext_directories(data):
        dst_dir=private/directory.name
        if not ordinary(dst_dir) or not dst_dir.is_dir():continue
        originals={p.name.casefold() for p in directory.glob('*.txt')}
        for original in sorted(directory.glob('*.txt')):
            if original.name.isascii() or not ordinary(original) or not original.is_file():continue
            try:
                name=convert(original.name.encode('cp932'))
                if name==original.name:continue
                if not windows_component(name) or Path(name).suffix.casefold()!='.txt' or name.casefold() in originals:
                    failed+=1;continue
                key=(directory.name.casefold(),name.casefold())
                if key in targets:targets[key]=None;failed+=1;continue
                targets[key]=(original,dst_dir/original.name,dst_dir/name)
            except (UnicodeError,ValueError):failed+=1
    for pair in targets.values():
        if pair is None:continue
        original,src,dst=pair
        try:
            if not ordinary(src) or not src.is_file() or src.stat().st_size>8<<20 or original.stat().st_size>8<<20:raise ValueError('SCRIPT_RUTA')
            # Only verified physical grammar, and only if the private copy
            # still matches every original control line.
            before=ExternalCatalog(original.read_bytes(),'legacy_evtext')
            if not before.same_structure(before.reopen(src.read_bytes())):raise ValueError('SCRIPT_ESTRUCTURA')
            wanted=sha(src);rel=dst.relative_to(copy).as_posix()
            if dst.exists() or dst.is_symlink():
                if not ordinary(dst) or not dst.is_file():raise ValueError('SCRIPT_COLISION')
                have=sha(dst)
                if have not in (wanted,owned.get(rel),sha(original)):raise ValueError('SCRIPT_COLISION')
            if not dst.exists() or sha(dst)!=wanted:
                with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as f:tmp=Path(f.name)
                try:shutil.copyfile(src,tmp);tmp.replace(dst)
                finally:tmp.unlink(missing_ok=True)
            if sha(dst)!=wanted:raise ValueError('SCRIPT_RELECTURA')
            current[rel]=wanted;sources.add(src.relative_to(copy).as_posix().casefold())
        except (OSError,ValueError,UnicodeError):failed+=1
    with tempfile.NamedTemporaryFile(dir=side,delete=False) as f:tmp=Path(f.name)
    try:tmp.write_text(json.dumps({'acp':acp,'files':current},ensure_ascii=True),'utf8');tmp.replace(receipt)
    finally:tmp.unlink(missing_ok=True)
    worker.update(legacy_script_aliases=len(sources),legacy_script_alias_unresolved=failed)
    return sources
