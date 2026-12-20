"""Retira solo duplicados comprobados y conserva archivos que no tienen equivalente original."""
import json,os,re
from pathlib import Path
from bakin_inicio import DLL,CONFIG
PLAYER_EXE='aae25170fe832b6e5fc467a8cca97861ba7de0b102a4756bd9a352279b552e32'
def walk(root,safe):
    if not safe(root):raise ValueError('RUTA_RESPALDO')
    result=[]
    for folder,dirs,files in os.walk(root,followlinks=False):
        p=Path(folder)
        if any(not safe(p/n) for n in dirs+files):raise ValueError('ENLACE_RESPALDO')
        result.extend(p/n for n in files)
    return result
def empty_dirs(root):
    for folder,dirs,files in os.walk(root,topdown=False):
        try:Path(folder).rmdir()
        except OSError:pass
def cleanup(home,side,game,game_sha,digest,safe):
    if not safe(home) or not safe(side):raise ValueError('RUTA_RESPALDO')
    home=home.resolve();side=side.resolve()
    parent=side.parent;reclaimed=0;preserved=0
    def remove(p):
        nonlocal reclaimed
        n=p.stat().st_size;p.unlink();reclaimed+=n
    def keep(p,root,prefix):
        nonlocal preserved
        dst=side/'respaldo-recuperable'/prefix/p.relative_to(root)
        dst.parent.mkdir(parents=True,exist_ok=True)
        if not all(safe(d) for d in (dst.parent,*[a for a in dst.parents if a.is_relative_to(side)])):raise ValueError('RUTA_RESPALDO')
        if dst.exists():
            if digest(p)==digest(dst):remove(p);return
            dst=dst.with_name(dst.name+'.'+digest(p)[:12])
            if dst.exists():
                if digest(p)==digest(dst):remove(p);return
                raise ValueError('RESPALDO_EXISTENTE')
        p.rename(dst);preserved+=1
    copy=parent/('bakin-juego-'+game_sha[:16])
    if copy.exists():
        files=walk(copy,safe);receipt=copy/'.ia-copia-3'
        if receipt not in files or receipt.read_text()!=game_sha or digest(copy/game.name)!=game_sha:raise ValueError('COPIA_NO_VERIFICADA')
        own=copy/'data/.ia-bakin-managed.json';owned=set()
        if own in files:
            r=json.loads(own.read_text('utf8'))
            targets=[copy/DLL,copy/'data'/DLL]
            if r.get('config')==CONFIG and all(t in files and digest(t)==r.get('dll') for t in targets):owned.update([own,*targets])
        # Dejar el recibo y el ejecutable hasta el final para permitir reintentar una interrupción.
        for p in files:
            if p in (receipt,copy/game.name):continue
            rel=p.relative_to(copy);src=home/rel
            if p in owned or (src.is_file() and src.resolve().is_relative_to(home) and safe(src) and p.stat().st_size==src.stat().st_size and digest(p)==digest(src)) or (rel.as_posix()=='data/bakinplayer.exe' and digest(p)==PLAYER_EXE):
                remove(p)
            else:keep(p,copy,'partidas-y-archivos')
        remove(copy/game.name);remove(receipt);empty_dirs(copy)
    for old in sorted(parent.glob('anterior-Bakin-*')):
        if not old.is_dir() or not safe(old):continue
        files=walk(old,safe);rec=old/'recibo-previo.bak';launcher=old/'lanzador-previo.bak';worker=old/'engine/IATraductora.exe'
        try:
            r=json.loads(rec.read_text('utf8'))
            if r.get('game_sha256')!=game_sha or r.get('motor')!='RPG Bakin' or digest(worker)!=r.get('worker_sha256') or digest(launcher)!=r.get('launcher_sha256'):continue
        except (OSError,ValueError):continue
        for p in files:
            if p in (rec,launcher,worker):continue
            rel=p.relative_to(old);dst=side/rel
            if dst.is_file() and safe(dst) and p.stat().st_size==dst.stat().st_size and digest(p)==digest(dst):remove(p)
            elif rel.parent==Path('.') and re.fullmatch(r'(?:memoria-3-[0-9a-f]+\.sqlite|bakin-[0-9a-f]+\.tsv)',rel.name) and not dst.exists() and not Path(str(p)+'-wal').exists() and not Path(str(p)+'-shm').exists():p.rename(dst)
            else:keep(p,old,old.name)
        for p in (worker,launcher,rec):remove(p)
        empty_dirs(old)
    return reclaimed,preserved
