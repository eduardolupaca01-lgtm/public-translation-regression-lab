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
