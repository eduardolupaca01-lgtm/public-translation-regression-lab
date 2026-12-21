"""Private WOLF archive import. No modification of the original or of protection flags."""
import hashlib,json,os,shutil,stat,subprocess,tempfile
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

def verify(data):
    files=walk(data)
    common=data/'BasicData/CommonEvent.dat';maps=sorted((data/'MapData').glob('*.mps'))
    if not common.is_file() or not maps:raise ValueError('ARCHIVO_SIN_MAPAS_EVENTOS')
    # Accept only readable, fully parsed events/maps. No guessing offsets or
    # attempting to alter any additional Pro-specific internal protection.
    sources=[common,*maps]
    for n in ('DataBase.dat','CDataBase.dat','SysDatabase.dat'):
        p=data/'BasicData'/n
        if p.is_file() and p.with_suffix('.project').is_file():sources.append(p)
    slots=0;total=0
    for p in sources:
        size=p.stat().st_size;total+=size
        if size>32<<20 or total>160<<20:raise ValueError('ARCHIVO_TEXTO_LIMITE')
        project=None
        if p.suffix=='.dat' and p!=common:
            meta=p.with_suffix('.project')
            if meta.stat().st_size>16<<20:raise ValueError('ARCHIVO_ESQUEMA_LIMITE')
            project=meta.read_bytes()
        try:doc=Resource(p.read_bytes(),project)
        except (ValueError,IndexError,UnicodeError,RecursionError):raise ValueError('ARCHIVO_RECURSOS_NO_COMPATIBLES') from None
        slots+=len(doc.slots)
    if not slots:raise ValueError('ARCHIVO_SIN_TEXTO_VERIFICABLE')
    return files,len(sources),slots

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
        files,count,slots=verify(cached/'Data')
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
        _,count,slots=verify(data)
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
