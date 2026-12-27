"""Hash-bound snapshot publishing and recoverable replacement of one resource."""
import hashlib,json,os,re,stat,tempfile
from pathlib import Path
from codec import header,MAX_ENC
REV='gust-v0.3';SCHEMA='ia-gust-install-v1'
ENTRY='Gust Engine IA.exe';RECEIPT='.ia-gust-install-v1'
ORIGINAL='original-message.xml.e';JOURNAL='active-resource-v1.json';LATEST='snapshot-v1.json'
HEX=re.compile(r'[0-9a-f]{64}\Z')
def regular(p):
    try:
        s=p.lstat();return stat.S_ISREG(s.st_mode) and not p.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def dirsafe(p):
    try:s=p.lstat();return stat.S_ISDIR(s.st_mode) and not p.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def digest(data):return hashlib.sha256(data).hexdigest()
def filehash(p):
    if not regular(p):raise ValueError('GUST_FILE_NOT_REGULAR')
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def bounded(p,n=MAX_ENC):
    if not regular(p) or not 0<p.stat().st_size<=n:raise ValueError('GUST_FILE_INVALID')
    return p.read_bytes()
def read_json(p,n=1<<20):return json.loads(bounded(p,n))
def atomic(p,data):
    if not dirsafe(p.parent):raise ValueError('GUST_DIR_UNSAFE')
    if p.exists() or p.is_symlink():
        if not regular(p):raise ValueError('GUST_TARGET_UNSAFE')
    fd,name=tempfile.mkstemp(prefix='.ia-gust-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,p)
    finally:
        if os.path.exists(name):os.unlink(name)
def atomic_json(p,data):atomic(p,json.dumps(data,ensure_ascii=False,separators=(',',':')).encode())
def paths(root):
    root=Path(root)
    tree=[root,root/'MASTER',root/'MASTER'/'ENG',root/'MASTER'/'ENG'/'fixed_data',root/'MASTER'/'ENG'/'fixed_data'/'message',root/'IA Traductora',root/'IA Traductora'/'.local',root/'IA Traductora'/'.local'/'GUST']
    if not all(dirsafe(p) for p in tree):raise ValueError('GUST_DIR_UNSAFE')
    return tree[4]/'message.xml.e',tree[-1]
def original(side,pin):
    b=bounded(side/ORIGINAL);header(b)
    if digest(b)!=pin:raise ValueError('GUST_BACKUP_HASH')
    return b
def journal(side,pin):
    p=side/JOURNAL
    if not p.exists() and not p.is_symlink():return None
    d=read_json(p,65536)
    if d.get('schema')!='ia-gust-active-v1' or d.get('original_sha256')!=pin or not HEX.fullmatch(str(d.get('applied_sha256',''))):raise ValueError('GUST_JOURNAL_NOT_OWNED')
    return d
def restore(root,pin):
    msg,side=paths(root);backup=original(side,pin);j=journal(side,pin)
    actual=filehash(msg)
    if j is None:
        if actual!=pin:raise ValueError('GUST_RESOURCE_CHANGED_EXTERNALLY')
        return False
    if actual==j['applied_sha256']:
        atomic(msg,backup)
        if filehash(msg)!=pin:raise ValueError('GUST_RESTORE_HASH')
    elif actual!=pin:raise ValueError('GUST_RESOURCE_CHANGED_EXTERNALLY')
    (side/JOURNAL).unlink();return actual!=pin
def publish(side,blob,meta):
    header(blob);sha=digest(blob);name='snapshot-'+sha+'.e';target=side/name
    if target.exists():
        if filehash(target)!=sha:raise ValueError('GUST_SNAPSHOT_CONFLICT')
    else:atomic(target,blob)
    m={**meta,'schema':'ia-gust-snapshot-v1','revision':REV,'name':name,'sha256':sha}
    atomic_json(side/LATEST,m)
    # Keep two recent previous snapshots to avoid racing a launcher reading
    # the old manifest. Never remove a game resource or original backup.
    old=sorted((p for p in side.glob('snapshot-*.e') if regular(p) and re.fullmatch(r'snapshot-[0-9a-f]{64}\.e',p.name)),key=lambda p:p.stat().st_mtime_ns,reverse=True)
    for p in old[3:]:
        if p!=target:
            try:p.unlink()
            except OSError:pass
    return m
def snapshot(side,pin):
    p=side/LATEST
    try:
        m=read_json(p);sha=m.get('sha256','')
        if m.get('schema')!='ia-gust-snapshot-v1' or m.get('revision')!=REV or m.get('original_sha256')!=pin or not HEX.fullmatch(str(sha)) or m.get('name')!='snapshot-'+sha+'.e':return None
        b=bounded(side/m['name']);header(b)
        if digest(b)!=sha:return None
        return m,b
    except (OSError,ValueError,TypeError):return None
def apply(root,pin,m,b):
    msg,side=paths(root)
    if journal(side,pin) is not None or filehash(msg)!=pin or digest(b)!=m.get('sha256') or m.get('original_sha256')!=pin:raise ValueError('GUST_APPLY_CONFLICT')
    original(side,pin);header(b)
    atomic_json(side/JOURNAL,{'schema':'ia-gust-active-v1','original_sha256':pin,'applied_sha256':digest(b)})
    try:
        atomic(msg,b)
        if filehash(msg)!=digest(b):raise ValueError('GUST_APPLY_HASH')
    except BaseException:
        restore(root,pin)
        raise
    return digest(b)
