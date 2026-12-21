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

def archives(home):
    # Never treat image/audio packs as text or remove them from a split game.
    if (home/'Data.wolf').is_file():return [home/'Data.wolf']
    return [home/n for n in ('Data/BasicData.wolf','Data/MapData.wolf') if (home/n).is_file()]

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

def verify(data,worker=None):
    files=walk(data)
    common=data/'BasicData/CommonEvent.dat';maps=sorted((data/'MapData').glob('*.mps'))
    if not common.is_file() or not maps:raise ValueError('ARCHIVO_SIN_MAPAS_EVENTOS')
    sources=[common,*maps]
    for n in ('DataBase.dat','CDataBase.dat','SysDatabase.dat'):
        p=data/'BasicData'/n
        if p.is_file() and p.with_suffix('.project').is_file():sources.append(p)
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
            core=p==common or p in maps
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

def probe_archive(side,data,worker,identity):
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
                if not re.fullmatch(r'(?i)(?:BasicData/(?:CommonEvent\.dat|(?:CDataBase|DataBase|SysDatabase)\.(?:dat|project))|MapData/[^/]+\.mps|(?:Evtext|AddLanguage)/.+\.(?:txt|csv|json|dat|project|tsv))',rel):continue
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
                     timeout=300,creationflags=flags)
    if r.returncode:raise ValueError('ARCHIVO_LECTOR_FALLO')

def obtain(home,side,game,provider,worker,runner=provider_run):
    packs=archives(home)
    if not packs:return None
    worker.update(archive_formats={p.name:profile(p) for p in packs},archive_phase='inspect',
                  archive_auxiliary=[n for n in ('AddLanguage.wolf','Evtext.wolf') if (home/'Data'/n).is_file()])
    if not ordinary(provider) or not provider.is_file():raise ValueError('ARCHIVO_LECTOR_NO_DISPONIBLE')
    identity={'version':1,'game':sha(game),'archives':{p.relative_to(home).as_posix():sha(p) for p in packs}}
    cached=side/'wolf-export-v1'
    if cached.exists():
        # Never silently adopt an unrelated export or one changed by another tool.
        if not ordinary(cached) or not ordinary(cached/'receipt.json'):raise ValueError('ARCHIVO_EXPORTACION_DISTINTA')
        saved=json.loads((cached/'receipt.json').read_text('utf8'))
        if saved.get('identity')!=identity:raise ValueError('ARCHIVO_EXPORTACION_DISTINTA')
        files,count,slots=verify(cached/'Data',worker)
        if saved.get('files')!={p.relative_to(cached/'Data').as_posix():sha(p) for p in files}:raise ValueError('ARCHIVO_EXPORTACION_DISTINTA')
        worker.update(archive_phase='structurally_verified',archive_files=count,archive_slots=slots,archive_reused=True)
        return cached
    worker['archive_phase']='extract_private'
    with tempfile.TemporaryDirectory(prefix='wolf-import-',dir=side,ignore_cleanup_errors=True) as tmp:
        stage=Path(tmp);shutil.copyfile(game,stage/game.name)
        ini=home/'Game.ini'
        if ordinary(ini) and ini.is_file() and ini.stat().st_size<=1<<20:shutil.copyfile(ini,stage/'Game.ini')
        for p in packs:
            dst=stage/p.relative_to(home);dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dst)
        # No original path is given to the archive provider.
        runner(provider,stage,game)
        # Split packs may coexist with a loose companion directory. Import it
        # only when that component wasn't packed; never override extracted data.
        for n in ('BasicData','MapData'):
            dst=stage/'Data'/n;src=home/'Data'/n
            if not dst.exists() and src.is_dir() and not any(p.stem==n or p.stem=='Data' for p in packs):
                walk(src);shutil.copytree(src,dst)
        data=stage/'Data'
        worker['archive_phase']='validate_extracted'
        try:_,count,slots=verify(data,worker)
        except (ValueError,OSError,IndexError,KeyError) as exc:
            probe_archive(side,data,worker,identity)
            raise
        manifest={p.relative_to(data).as_posix():sha(p) for p in walk(data)}
        export=stage/'export';export.mkdir();data.rename(export/'Data')
        (export/'receipt.json').write_text(json.dumps({'identity':identity,'files':manifest},sort_keys=True),encoding='utf8')
        export.rename(cached)
    worker.update(archive_phase='structurally_verified',archive_files=count,archive_slots=slots,archive_reused=False)
    return cached

def apply_export(home,copy,export):
    data=export/'Data';files,_,_=verify(data)
    # Every write targets only the private copy. Keep non-text split packs.
    for p in files:
        relative=p.relative_to(data)
        # Keep existing private save data where games put saves under Data.
        target=copy/'Data'/relative
        if target.exists() and (p.suffix.lower() in ('.sav','.save') or any(part.casefold() in ('save','savedata','saves') for part in relative.parts)):continue
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.parent.resolve().is_relative_to(copy.resolve()) or (target.exists() and not ordinary(target)):
            raise ValueError('ARCHIVO_DESTINO')
        shutil.copyfile(p,target)
    # Only after full validation/copy, remove the duplicated packed files
    # competing with the loose resources. Original archives never change.
    for p in archives(home):
        dst=copy/p.relative_to(home)
        if dst.exists():
            if sha(dst)!=sha(p):raise ValueError('ARCHIVO_COPIA_DISTINTA')
            dst.unlink()
