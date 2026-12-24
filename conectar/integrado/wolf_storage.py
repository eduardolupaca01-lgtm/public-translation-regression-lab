"""Opt-in storage reclamation for identical private assets, never the original.
The receipt travels with the private copy and is written before any unlink.
Restore is mandatory even if the user disables compact mode later.
"""
import json,os,shutil,tempfile
from pathlib import Path
from wolf_archive import ordinary,sha

RECEIPT='.ia-wolf-storage-v1.json'
EXCLUDED={'basicdata.wolf','mapdata.wolf','data.wolf','evtext.wolf','addlanguage.wolf'}
MEDIA={'.png','.jpg','.jpeg','.bmp','.webp','.ogg','.wav','.mp3','.flac','.mid','.ico'}
SAVE_DIRS={'save','saves','savedata','savefile','savefiles'}

def storage_mode(side):
    """Explicit compact / keep switch; never share writable assets via links."""
    f=side/'wolf-storage.txt'
    try:
        if not f.exists() and not f.is_symlink():return 'keep'
        if not ordinary(f) or not f.is_file() or f.stat().st_size>=64:return 'keep'
        return 'compact' if f.read_text('ascii').strip()=='compact' else 'keep'
    except (OSError,UnicodeError):return 'keep'

def permitted(relative):
    parts=relative.parts
    return (len(parts)>=2 and parts[0]=='Data' and not any(x.casefold() in SAVE_DIRS or x in ('.','..') or ':' in x or '\\' in x for x in parts)
        and (relative.suffix.lower() in MEDIA or len(parts)==2 and relative.suffix.lower()=='.wolf' and relative.name.casefold() not in EXCLUDED))

MEDIA_PACKS=frozenset(('battleeffect','bgm','charachip','enemygraphic','ficon','fog_background','mapchip','picture','r18_charchip','r18_charachip','r18_enemygraphic','r18_picture','r18_se','se','transition','voice','sound','movie'))
def media_candidate(rel):
    return permitted(rel) and (rel.suffix.lower() in MEDIA or rel.suffix.lower()=='.wolf' and rel.stem.casefold() in MEDIA_PACKS)

def clone_extents(source,target):
    """Private copy-on-write extents if the volume supports them.
    No hard links, symbolic links, junctions, attribute or ACL changes.
    The target is exclusively created; on unsupported volume remove it
    before the caller falls back to an ordinary independent copy.
    """
    size=source.stat().st_size
    if size<65536 or source.stat().st_dev!=target.parent.stat().st_dev:return False
    if target.exists() or target.is_symlink() or not ordinary(source):return False
    created=False;success=False
    try:
        with source.open('rb') as a,target.open('x+b') as b:
            created=True
            if os.name=='nt':
                import ctypes,msvcrt
                from ctypes import wintypes as w
                class Extents(ctypes.Structure):
                    _fields_=[('FileHandle',w.HANDLE),('SourceFileOffset',ctypes.c_longlong),('TargetFileOffset',ctypes.c_longlong),('ByteCount',ctypes.c_longlong)]
                ioctl=ctypes.WinDLL('kernel32',use_last_error=True).DeviceIoControl
                ioctl.argtypes=[w.HANDLE,w.DWORD,ctypes.c_void_p,w.DWORD,ctypes.c_void_p,w.DWORD,ctypes.POINTER(w.DWORD),ctypes.c_void_p]
                ioctl.restype=w.BOOL
                b.truncate(size)
                # ReFS cluster size is 4 or 64 KiB. Copy the last partial
                # cluster normally. Never claim it as shared storage.
                aligned=size//65536*65536
                for offset in range(0,aligned,1<<30):
                    q=Extents(msvcrt.get_osfhandle(a.fileno()),offset,offset,min(1<<30,aligned-offset));returned=w.DWORD()
                    if not ioctl(msvcrt.get_osfhandle(b.fileno()),0x98344,ctypes.byref(q),ctypes.sizeof(q),None,0,ctypes.byref(returned),None):
                        return False
                a.seek(aligned);b.seek(aligned);shutil.copyfileobj(a,b)
            else:
                import fcntl
                # FICLONE. Filesystems without reflink reject it; no symlink
                # or hardlink fallback and no changes to the source file.
                fcntl.ioctl(b.fileno(),0x40049409,a.fileno())
            b.flush()
        success=ordinary(target) and target.stat().st_size==size and not os.path.samefile(source,target)
        return success
    except (OSError,ValueError,AttributeError,ImportError):return False
    finally:
        if created and not success:target.unlink(missing_ok=True)

def copy_game_file(source,target,relative,report):
    if not media_candidate(relative):
        shutil.copyfile(source,target);return
    size=source.stat().st_size
    # Cache unsupported volumes for this clone. A first small media file
    # does not establish support; large files are the only useful candidates.
    if size>=65536 and report.get('media_clone_supported') is not False:
        if clone_extents(source,target):
            report['media_clone_supported']=True
            report['media_clone_files']=report.get('media_clone_files',0)+1
            report['media_clone_bytes']=report.get('media_clone_bytes',0)+(size//65536*65536 if os.name=='nt' else size)
            return
        if 'media_clone_supported' not in report:report['media_clone_supported']=False
    shutil.copyfile(source,target)
    report['media_copy_files']=report.get('media_copy_files',0)+1
    report['media_copy_bytes']=report.get('media_copy_bytes',0)+size

def checked(root,rel):
    if not ordinary(root) or not root.is_dir() or not permitted(rel):raise ValueError('ALMACEN_RUTA')
    path=root
    for part in rel.parts:
        path=path/part
        if (path.exists() or path.is_symlink()) and not ordinary(path):raise ValueError('ALMACEN_RUTA')
    if not path.resolve().is_relative_to(root.resolve()):raise ValueError('ALMACEN_RUTA')
    return path

def receipt(copy,entries):
    f=copy/RECEIPT
    if f.exists() and not ordinary(f):raise ValueError('ALMACEN_RUTA')
    with tempfile.NamedTemporaryFile(dir=copy,delete=False) as h:
        t=Path(h.name);h.write(json.dumps({'schema':1,'files':entries},sort_keys=True).encode())
    try:t.replace(f)
    finally:t.unlink(missing_ok=True)

def restore_assets(home,copy):
    f=copy/RECEIPT
    if not f.exists() and not f.is_symlink():return 0
    if not ordinary(f) or f.stat().st_size>8<<20:raise ValueError('ALMACEN_RECIBO')
    try:
        data=json.loads(f.read_text('utf8'));entries=data['files']
        if data['schema']!=1 or not isinstance(entries,dict) or len(entries)>30000:raise ValueError()
    except (ValueError,KeyError,TypeError):raise ValueError('ALMACEN_RECIBO') from None
    total=0
    for name,digest in entries.items():
        rel=Path(name);src=checked(home,rel);dst=checked(copy,rel)
        if not isinstance(digest,str) or len(digest)!=64:raise ValueError('ALMACEN_RECIBO')
        if dst.exists():continue # an already restored/edited private file is never overwritten
        if not ordinary(src) or not src.is_file() or sha(src)!=digest:raise ValueError('ALMACEN_ORIGINAL_DISTINTO')
        dst.parent.mkdir(parents=True,exist_ok=True);checked(copy,rel)
        with tempfile.NamedTemporaryFile(dir=dst.parent,delete=False) as h:t=Path(h.name)
        try:
            shutil.copyfile(src,t)
            if sha(t)!=digest:raise ValueError('ALMACEN_ORIGINAL_DISTINTO')
            if not dst.exists():t.replace(dst);total+=dst.stat().st_size
        finally:t.unlink(missing_ok=True)
    f.unlink();return total

def compact_assets(home,copy):
    # Called after game exit and after all translator writes have finished.
    if (copy/RECEIPT).exists():return 0
    data=copy/'Data'
    if not ordinary(data) or not data.is_dir():return 0
    entries={};sizes={}
    for folder,dirs,names in os.walk(data,followlinks=False):
        directory=Path(folder)
        dirs[:]=[n for n in dirs if n.casefold() not in SAVE_DIRS and ordinary(directory/n)]
        for name in names:
            dst=directory/name;rel=dst.relative_to(copy)
            if not permitted(rel) or not ordinary(dst) or not dst.is_file():continue
            try:src=checked(home,rel);checked(copy,rel)
            except ValueError:continue
            if not src.is_file() or dst.stat().st_size!=src.stat().st_size:continue
            if dst.stat().st_nlink>1:continue # private alias still owns these blocks
            if dst.stat().st_size<32768:continue # avoid thousands of tiny I/O operations
            h=sha(dst)
            if sha(src)==h:entries[rel.as_posix()]=h;sizes[rel.as_posix()]=dst.stat().st_size
            if len(entries)>=30000:break
        if len(entries)>=30000:break
    if not entries:return 0
    receipt(copy,entries);total=0
    for name,digest in entries.items():
        rel=Path(name);src=checked(home,rel);dst=checked(copy,rel)
        # Recheck both paths and bytes immediately before reclaiming. A failed
        # deletion leaves the receipt, so next startup can safely recover.
        if ordinary(src) and ordinary(dst) and sha(src)==sha(dst)==digest:
            dst.unlink();total+=sizes[name]
    return total


def support_bundle(adapter,side,limit=256<<20):
    """Locally package only inspected text resources and diagnostic metadata.
    No media, executable, save, model, unrelated directory or automatic upload.
    Called once after the worker has stopped writing its private resources.
    """
    import zipfile,hashlib
    side=Path(side);root=adapter.copy.resolve()
    if not ordinary(side) or not ordinary(adapter.copy):raise ValueError('DIAGNOSTICO_RUTA')
    destination=side/'wolf-diagnostico.zip'
    if (destination.exists() or destination.is_symlink()) and not ordinary(destination):raise ValueError('DIAGNOSTICO_RUTA')
    with tempfile.NamedTemporaryFile(dir=side,delete=False) as f:tmp=Path(f.name)
    records=[];total=0;omitted=0;count=0
    def add(z,name,raw):
        nonlocal total,count,omitted
        if not isinstance(raw,bytes) or len(raw)>32<<20 or total+len(raw)>limit:
            omitted+=1;return False
        z.writestr(name,raw);total+=len(raw);count+=1;return True
    def read_safe(path,base):
        if not ordinary(path) or not path.is_file() or not path.resolve().is_relative_to(base.resolve()) or path.stat().st_size>32<<20:return None
        return path.read_bytes()
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
            for path,doc in sorted(adapter.docs.items(),key=lambda x:str(x[0]).casefold()):
                try:relative=path.relative_to(adapter.copy)
                except ValueError:omitted+=1;continue
                if (len(relative.parts)<2 or relative.parts[0]!='Data' or path.suffix.lower() not in ('.mps','.dat','.txt','.csv')
                    or any(part.casefold() in SAVE_DIRS or part in ('.','..') for part in relative.parts)):continue
                original=getattr(doc,'source',None);current=read_safe(path,root)
                if not isinstance(original,bytes) or current is None:omitted+=1;continue
                name=relative.as_posix()
                a=add(z,'original/'+name,original);b=add(z,'privado/'+name,current)
                if a and b:records.append({'path':name,'source_sha256':hashlib.sha256(original).hexdigest(),'private_sha256':hashlib.sha256(current).hexdigest()})
                project=getattr(doc,'project',None)
                if isinstance(project,bytes):add(z,'original/'+relative.with_suffix('.project').as_posix(),project)
            # Include previously unselected text-like resources for diagnosis,
            # not translation. This is what allows us to inspect a missed
            # loader/TXT/CSV/JSON without requesting all media in the game.
            known={r['path'].casefold() for r in records};audit_records=[];audit_bytes=0;audit_examined=0
            sources=list(dict.fromkeys([getattr(adapter,'home',root),getattr(adapter,'wolf_source',root),*getattr(adapter,'wolf_locale_sources',{}).values()]))
            for source in sources:
                data=source/'Data'
                if not ordinary(data) or not data.is_dir():continue
                for folder,dirs,files in os.walk(data,followlinks=False):
                    directory=Path(folder)
                    dirs[:]=[n for n in dirs if ordinary(directory/n) and n.casefold() not in SAVE_DIRS|{'picture','bgm','se','sound','voice','movie','models','backup','backups'}]
                    for name in files:
                        audit_examined+=1
                        if audit_examined>30000 or audit_bytes>=64<<20:break
                        path=directory/name;relative=path.relative_to(source);rel=relative.as_posix()
                        if rel.casefold() in known or path.suffix.lower() not in ('.txt','.csv','.tsv','.json','.dat','.project','.mps'):continue
                        if any(x.casefold() in SAVE_DIRS for x in relative.parts) or not ordinary(path) or not path.is_file():continue
                        size=path.stat().st_size
                        if not 0<size<=4<<20 or audit_bytes+size>64<<20:continue
                        raw=read_safe(path,source)
                        if raw is None:continue
                        if add(z,'audit-original/'+rel,raw):
                            known.add(rel.casefold());audit_bytes+=len(raw);audit_records.append({'path':rel,'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
                            private=root/relative
                            current=read_safe(private,root)
                            if current is not None and current!=raw and audit_bytes+len(current)<=64<<20 and add(z,'audit-private/'+rel,current):audit_bytes+=len(current)
                    if audit_examined>30000 or audit_bytes>=64<<20:break
                if audit_examined>30000 or audit_bytes>=64<<20:break
            for filename in ('worker.json','live.json','opus.json','session.json','launch.json','wolf-coverage-v1.json','wolf-selected-locale-v1.json'):
                raw=read_safe(side/filename,side)
                if raw is not None:add(z,'diagnostico/'+filename,raw)
            ini=read_safe(root/'Game.ini',root)
            if ini is not None:add(z,'privado/Game.ini',ini)
            identity=getattr(adapter,'wolf_content_id','')
            if isinstance(identity,str) and len(identity)==64 and all(c in '0123456789abcdef' for c in identity):
                name='memoria-3-'+identity+'.sqlite';raw=read_safe(side/name,side)
                if raw is not None:add(z,'memoria/'+name,raw)
            z.writestr('manifest.json',json.dumps({'schema':'ia-wolf-support-v1','resources':records,'audit_resources':audit_records,'audit_bytes':audit_bytes,'audit_limited':audit_examined>30000 or audit_bytes>=64<<20,'omitted':omitted,'contains_media':False,'contains_executables':False,'contains_saves':False},ensure_ascii=True,separators=(',',':')))
        tmp.replace(destination)
        return {'diagnostic_bundle_state':'complete' if not omitted else 'limited','diagnostic_bundle_file':destination.name,'diagnostic_bundle_bytes':destination.stat().st_size,'diagnostic_bundle_resources':len(records),'diagnostic_bundle_omitted':omitted,'diagnostic_audit_resources':len(audit_records),'diagnostic_audit_bytes':audit_bytes}
    finally:tmp.unlink(missing_ok=True)
