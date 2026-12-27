"""Owned, hash-bound atomic resource swaps; recover after a crash."""
import hashlib,json,os,stat,re,tempfile
from pathlib import Path,PurePosixPath
REV='anim-v0.2';SCHEMA='ia-anim-install-v1';RECEIPT='.ia-anim-install-v1';ENTRY='Anim IA.exe'
JOURNAL='active-resources-v1.json';MAX=32<<20
HEX=re.compile(r'[0-9a-f]{64}\Z')
def regular(p):
    try:
        s=p.lstat();return stat.S_ISREG(s.st_mode) and not p.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def dirsafe(p):
    try:
        s=p.lstat();return stat.S_ISDIR(s.st_mode) and not p.is_symlink() and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def digest(b):return hashlib.sha256(b).hexdigest()
def filehash(p):
    if not regular(p):raise ValueError('ANIM_FILE_UNSAFE')
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p,limit=MAX):
    if not regular(p) or not 0<p.stat().st_size<=limit:raise ValueError('ANIM_FILE_INVALID')
    return p.read_bytes()
def read_json(p,limit=2<<20):return json.loads(read(p,limit))
def atomic(p,data):
    if not dirsafe(p.parent) or ((p.exists() or p.is_symlink()) and not regular(p)):raise ValueError('ANIM_UNSAFE_WRITE')
    fd,n=tempfile.mkstemp(prefix='.ia-anim-',suffix='.tmp',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(n,p)
    finally:
        if os.path.exists(n):os.unlink(n)
def jsonwrite(p,d):atomic(p,json.dumps(d,ensure_ascii=False,separators=(',',':')).encode())
def sidepath(root):
    p=root
    for name in ('IA Traductora','.local','ANIM'):
        p=p/name
        if not dirsafe(p):raise ValueError('ANIM_SIDE_UNSAFE')
    return p
def target(root,rel):
    if not isinstance(rel,str) or not rel or '\\' in rel or ':' in rel or '\x00' in rel:raise ValueError('ANIM_PATH')
    q=PurePosixPath(rel)
    if q.is_absolute() or '..' in q.parts or str(q)!=rel or len(q.parts)>3:raise ValueError('ANIM_PATH')
    p=root
    for part in q.parts[:-1]:
        p=p/part
        if not dirsafe(p):raise ValueError('ANIM_PATH')
    p=p/q.name
    if not regular(p):raise ValueError('ANIM_RESOURCE_NOT_REGULAR')
    return p
def owned(side,kind,sha):
    if not HEX.fullmatch(str(sha)) or kind not in ('original','snapshot'):raise ValueError('ANIM_PIN')
    return side/(kind+'-'+sha+'.bin')
def store(side,kind,data):
    sha=digest(data);p=owned(side,kind,sha)
    if p.exists() or p.is_symlink():
        if filehash(p)!=sha:raise ValueError('ANIM_CACHE_CONFLICT')
    else:atomic(p,data)
    return sha
def load(side,kind,sha):
    b=read(owned(side,kind,sha))
    if digest(b)!=sha:raise ValueError('ANIM_CACHE_HASH')
    return b
def validate_row(root,side,row):
    if set(row)!={'resource','original_sha256','applied_sha256'}:raise ValueError('ANIM_ROW')
    p=target(root,row['resource']);o=load(side,'original',row['original_sha256']);a=load(side,'snapshot',row['applied_sha256'])
    return p,o,a
def restore(root,side,scenario_rel):
    j=side/JOURNAL
    if not j.exists() and not j.is_symlink():return False
    d=read_json(j)
    if d.get('schema')!='ia-anim-active-v1' or d.get('scenario')!=scenario_rel or not isinstance(d.get('rows'),list) or len(d['rows'])>40:raise ValueError('ANIM_RECOVERY_JOURNAL')
    verified=[]
    for row in d['rows']:
        if set(row)!={'resource','original_sha256','applied_sha256'} or not HEX.fullmatch(str(row['applied_sha256'])):raise ValueError('ANIM_ROW')
        if row['resource']!=scenario_rel and PurePosixPath(row['resource']).suffix.lower() not in ('.gax','.png'):raise ValueError('ANIM_ROW_RESOURCE')
        p=target(root,row['resource']);o=load(side,'original',row['original_sha256']);actual=filehash(p)
        if actual not in (row['original_sha256'],row['applied_sha256']):raise ValueError('ANIM_RESOURCE_CAMBIO_EXTERNO')
        verified.append((p,o,actual,row['original_sha256']))
    for p,o,actual,pin in reversed(verified):
        if actual!=pin:atomic(p,o)
        if filehash(p)!=pin:raise ValueError('ANIM_RESTORE_HASH')
    j.unlink();return True
def apply(root,side,scenario_rel,rows):
    if (side/JOURNAL).exists() or (side/JOURNAL).is_symlink():raise ValueError('ANIM_JOURNAL_ACTIVE')
    if not rows:return
    if len(rows)>40 or len({r['resource'].casefold() for r in rows})!=len(rows):raise ValueError('ANIM_ROWS')
    verified=[]
    for row in rows:
        p,o,a=validate_row(root,side,row)
        if filehash(p)!=row['original_sha256']:raise ValueError('ANIM_RESOURCE_CAMBIO_EXTERNO')
        verified.append((p,a,row['applied_sha256']))
    jsonwrite(side/JOURNAL,{'schema':'ia-anim-active-v1','scenario':scenario_rel,'rows':rows})
    try:
        for p,a,pin in verified:
            atomic(p,a)
            if filehash(p)!=pin:raise ValueError('ANIM_APPLY_HASH')
    except BaseException:
        restore(root,side,scenario_rel);raise
def row(side,rel,original,patched):
    return {'resource':rel,'original_sha256':store(side,'original',original),'applied_sha256':store(side,'snapshot',patched)}
def report(side,name,**values):jsonwrite(side/name,dict(revision=REV,**values))
