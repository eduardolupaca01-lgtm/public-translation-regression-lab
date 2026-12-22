"""WOLF-only local, per-game recovery vault. No publication or original-game writes."""
import os,re,sqlite3,time
from pathlib import Path

KEY=re.compile(r'[0-9a-f]{64}\Z')
LIMIT=64<<20
def ordinary(p):
    try:
        s=p.lstat()
        return not (p.is_symlink() or getattr(s,'st_file_attributes',0)&getattr(__import__('stat'),'FILE_ATTRIBUTE_REPARSE_POINT',0x400))
    except OSError:return False

def safe_dir(p):
    p=Path(p)
    if not p.exists():p.mkdir(parents=True,exist_ok=True)
    return p.is_dir() and ordinary(p)

def checked_rows(path):
    if not ordinary(path) or not path.is_file() or path.stat().st_size>LIMIT:return []
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=.5) as db:
        if db.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('MEMORIA_INTEGRIDAD')
        if [r[1] for r in db.execute('PRAGMA table_info(traduccion)')]!=['k','dst']:raise ValueError('MEMORIA_ESQUEMA')
        return [(k,v) for k,v in db.execute('SELECT k,dst FROM traduccion') if isinstance(k,str) and KEY.fullmatch(k) and isinstance(v,str) and 0<len(v)<=4096 and '\0' not in v]

class Vault:
    def __init__(self,root,sha,db,stats):
        self.db=db;self.stats=stats;self.root=Path(root);self.last=0
        if not KEY.fullmatch(sha) or not safe_dir(self.root):raise ValueError('MEMORIA_RUTA')
        self.path=self.root/('memoria-3-'+sha+'.sqlite')
        self.import_dir=self.root/'importar'
        self.seed=self.import_dir/self.path.name
        if not safe_dir(self.import_dir):raise ValueError('MEMORIA_RUTA')
    def merge(self):
        n=0
        for source in (self.path,self.seed):
            try:
                rows=checked_rows(source)
                if rows:
                    before=self.db.total_changes
                    self.db.executemany('INSERT OR IGNORE INTO traduccion VALUES (?,?)',rows)
                    self.db.commit();n+=self.db.total_changes-before
            except (OSError,ValueError,sqlite3.Error):self.stats['memory_recovery_error']='MEMORIA_NO_IMPORTADA'
        self.stats['memory_recovered']=self.stats.get('memory_recovered',0)+n
        return n
    def checkpoint(self,force=False):
        now=time.monotonic()
        if not force and now-self.last<10:return
        self.last=now
        try:
            if self.path.exists() and (not ordinary(self.path) or self.path.stat().st_size>LIMIT):raise ValueError('MEMORIA_RUTA')
            rows=self.db.execute('SELECT k,dst FROM traduccion').fetchall()
            with sqlite3.connect(str(self.path),timeout=.75) as out:
                out.execute('CREATE TABLE IF NOT EXISTS traduccion(k TEXT PRIMARY KEY,dst TEXT NOT NULL)')
                if [r[1] for r in out.execute('PRAGMA table_info(traduccion)')]!=['k','dst']:raise ValueError('MEMORIA_ESQUEMA')
                out.executemany('INSERT OR IGNORE INTO traduccion VALUES (?,?)',rows)
                out.commit()
                self.stats['memory_vault_entries']=out.execute('SELECT count(*) FROM traduccion').fetchone()[0]
        except (OSError,ValueError,sqlite3.Error):self.stats['memory_backup_error']='MEMORIA_NO_RESPALDADA'

def local_vault(sha,db,stats):
    if os.name!='nt' or not os.environ.get('LOCALAPPDATA'):return None
    root=Path(os.environ['LOCALAPPDATA'])/'IA Traductora'
    try:
        if not safe_dir(root):return None
        v=Vault(root/'WOLF',sha,db,stats);v.merge();return v
    except (OSError,ValueError,sqlite3.Error):stats['memory_recovery_error']='MEMORIA_NO_DISPONIBLE';return None
