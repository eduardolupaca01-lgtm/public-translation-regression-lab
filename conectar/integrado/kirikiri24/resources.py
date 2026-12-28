"""Read-only inventory, safe clone, and native KAG replacement preparation."""
import os,json,hashlib,shutil,tempfile,re
from pathlib import Path
from collections import Counter
from dataclasses import dataclass
from xp3 import index,script,write_patch
from kag import decode,parse,apply,encode,is_scene
from option_catalog import labels_from_display_tables
SKIP={'ia traductora','.git','.ia','_ia_traductora'}
SAVE={'savedata','save','saves','save_data'}
MAX_FILES=250000;MAX_SCRIPT=16<<20;MAX_TOTAL=192<<20

def safe(path):
    if path.is_symlink() or getattr(path,'is_junction',lambda:False)():return False
    try:
        st=path.lstat()
        return not (getattr(st,'st_file_attributes',0)&0x400)
    except OSError:return False

def inside_regular(path,root):
    try:
        rel=path.relative_to(root)
        return path.resolve().is_relative_to(root.resolve()) and all(safe(root.joinpath(*rel.parts[:i])) for i in range(1,len(rel.parts)+1)) and path.is_file()
    except (OSError,ValueError):return False

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def write(path,data):
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.ia-kiri-')
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.remove(name)

def jwrite(path,obj):write(path,json.dumps(obj,ensure_ascii=True,sort_keys=True).encode())

def enumerate_files(root,save=True):
    out=[]
    for base,dirs,files in os.walk(root,followlinks=False):
        base=Path(base)
        dirs[:]=sorted([d for d in dirs if d.casefold() not in SKIP and (save or d.casefold() not in SAVE) and safe(base/d)],key=str.casefold)
        for f in sorted(files,key=str.casefold):
            p=base/f
            if not safe(p) or not p.is_file() or f.casefold()=='kirikiri ia.exe' or f.casefold().startswith('.ia-'):continue
            if len(out)>=MAX_FILES:raise ValueError('FILES_LIMIT')
            out.append(p)
    return out

@dataclass
class Scene:
    rel:str
    text:str
    spans:list
    graphics:set
    loose:bool

def priority(scene):
    stem=Path(scene.rel).stem.lower()
    opening=bool(re.search(r'(?:^|[_-])(?:prologue|intro|opening|start|chapter0?1|scene0?1|000|001)(?:$|[_-])',stem))
    return (not opening,stem.casefold(),scene.rel.casefold())

class Catalog:
    def __init__(self,root,prefetch_only=False):
        self.prefetch_only=prefetch_only;self.root=Path(root);self.stats=Counter();self.scenes=[];self.graphics=set();self.option_labels=set();self.patch_enabled=False;self.patch_next=None
        self.files=enumerate_files(self.root,save=False);self.signed=any(p.suffix.lower()=='.sig' and (p.name.lower().endswith(('.xp3.sig','.exe.sig','.ks.sig','.tjs.sig'))) for p in self.files)
        self.stats['firmas']=sum(p.suffix.lower()=='.sig' for p in self.files)
        self.stats['xp3']=sum(p.suffix.lower()=='.xp3' for p in self.files)
        self.stats['sueltos_ks']=sum(p.suffix.lower()=='.ks' for p in self.files)
        self.stats['tjs_preservados']=sum(p.suffix.lower()=='.tjs' for p in self.files)
        # Signed game: no catalogue reads or changes. Only the active parser can supply text.
        if self.signed:
            self.stats['perfil_firmado']=1;return
        used=0;loose=[];archive={};patch_candidates=[];blocked=set();uncertain=False
        names={};name_rank={}
        for p in self.files:
            suffix=p.suffix.lower()
            if self.prefetch_only and suffix in ('.ks','.tjs') and p.stat().st_size<=MAX_SCRIPT and len(self.option_labels)<4000:
                try:
                    raw=p.read_bytes()
                    if b'drawText' in raw or 'drawText'.encode('utf-16le') in raw:
                        self.option_labels.update(labels_from_display_tables(decode(raw) or ''))
                except OSError:pass
            if suffix=='.ks' and is_scene(p.relative_to(self.root).as_posix()):
                n=p.stat().st_size
                if n>MAX_SCRIPT or used+n>MAX_TOTAL:self.stats['limite']+=1;continue
                data=p.read_bytes();used+=len(data);text=decode(data)
                if text is None:self.stats['guion_no_legible']+=1;continue
                spans,g=parse(text,linked_ch=self.prefetch_only);self.graphics.update(g)
                if spans:loose.append(Scene(p.relative_to(self.root).as_posix(),text,spans,g,True))
            if suffix=='.tjs' and p.name.casefold()=='initialize.tjs' and p.stat().st_size<=MAX_SCRIPT:
                t=decode(p.read_bytes()) or ''
                if 'patch.xp3' in t.lower() and 'addAutoPath' in t:self.patch_enabled=True
        # KAG patch load order: base data, ordinary archives, contiguous patches.
        archives=[p for p in self.files if p.suffix.lower()=='.xp3' and p.parent==self.root]
        def rank(p):
            m=re.fullmatch(r'patch(\d*)',p.stem.lower())
            return (1,int(m.group(1) or 1)) if m else (0,0 if p.stem.lower()=='data' else 1)
        archives.sort(key=lambda p:(rank(p),p.name.casefold()))
        patch_nums={rank(p)[1] for p in archives if rank(p)[0]==1}
        nxt=1
        while nxt in patch_nums:nxt+=1
        if any(n>=nxt for n in patch_nums):self.stats['patch_gap']=1
        else:self.patch_next='patch.xp3' if nxt==1 else 'patch%d.xp3'%nxt
        for p in archives:
            # Scope static reader to scripts in readable archives. Never bypass flags.
            try:rows,other=index(p)
            except (ValueError,OSError,OverflowError):self.stats['xp3_no_legible']+=1;uncertain=True;continue
            self.stats['xp3_legibles']+=1
            if other: self.stats['xp3_campos_desconocidos']+=1;uncertain=True
            for rec in rows:
                name=rec[0].replace('\\','/');basename=Path(name).name;key=basename.casefold();ext=Path(name).suffix.casefold()
                if ext=='.tjs' and basename.casefold()=='initialize.tjs' and not rec[1] and not other and not rec[6]:
                    try:
                        t=decode(script(p,rec)) or ''
                        if 'patch.xp3' in t.lower() and 'addAutoPath' in t:self.patch_enabled=True
                    except (ValueError,OSError,OverflowError):pass
                if self.prefetch_only and ext in ('.tjs','.ks') and not other and rec[1] in (0,0x80000000) and not rec[6] and rec[2]<=MAX_SCRIPT and not is_scene(name) and len(self.option_labels)<4000:
                    try:self.option_labels.update(labels_from_display_tables(decode(script(p,rec,allow_plain_flag=True)) or ''))
                    except (OSError,ValueError,OverflowError):pass
                if ext!='.ks':continue
                self.stats['xp3_guiones']+=1
                if key in names and names[key].casefold()!=name.casefold() and (rank(p)[0]==0 or name_rank.get(key)==rank(p)):blocked.add(key)
                names[key]=name;name_rank[key]=rank(p)
                if other or (rec[1] and not (self.prefetch_only and rec[1]==0x80000000)) or rec[6]:
                    self.stats['xp3_protegidos']+=1;archive.pop(key,None);continue
                if not is_scene(name):continue
                if rec[2]>MAX_SCRIPT or used+rec[2]>MAX_TOTAL:
                    self.stats['limite']+=1;archive.pop(key,None);continue
                try:data=script(p,rec,allow_plain_flag=self.prefetch_only);used+=len(data)
                except (ValueError,OSError,OverflowError):
                    self.stats['xp3_integridad']+=1;archive.pop(key,None);continue
                t=decode(data)
                if t is None:self.stats['guion_no_legible']+=1;archive.pop(key,None);continue
                spans,g=parse(t,linked_ch=self.prefetch_only);self.graphics.update(g)
                if spans:archive[key]=Scene(basename,t,spans,g,False)
                else:archive.pop(key,None)
        # Only flat patch when a standard loader is evidenced and no ambiguous
        # unrecognized package could override the same basename.
        self.scenes=loose
        if archives and self.patch_enabled and self.patch_next and not uncertain and not self.prefetch_only:
            loose_names={Path(s.rel).name.casefold() for s in loose}
            self.scenes.extend(s for k,s in archive.items() if k not in blocked and k not in loose_names)
        elif archive:
            self.stats['xp3_sin_ruta_patch']=len(archive)
            if self.prefetch_only:
                # Translation memory is keyed by the verified source text.
                # Read-only anticipation is safe even without a patch loader:
                # no archive is rewritten and no choice of effective file is
                # made here; the runtime's actual scenario remains authoritative.
                loose_names={Path(s.rel).name.casefold() for s in loose}
                candidates=[s for k,s in archive.items() if k not in blocked and k not in loose_names]
                self.scenes.extend(candidates)
                self.stats['xp3_prefetch_solo_lectura']=len(candidates)
        self.stats['xp3_ambiguos']=len(blocked)
        self.scenes.sort(key=priority)
        self.stats['escenas']=len(self.scenes)
        self.stats['fragmentos']=sum(len(s.spans) for s in self.scenes)
        self.stats['opciones']=sum(x.choice for s in self.scenes for x in s.spans)
        self.stats['graficos_candidatos']=len(self.graphics)
        if self.prefetch_only:
            linked={sp.text for s in self.scenes for sp in s.spans if sp.linked_ch}
            self.stats['rotulos_enlaces']=len(linked)
            self.option_labels.update(linked)
            # Explicit choices get priority even far beyond the initial scenes.
            for scene in self.scenes:
                for sp in scene.spans:
                    if sp.choice and len(self.option_labels)<4000:self.option_labels.add(sp.text)

    def enqueue(self,work):
        # Preserve scene order: opening candidates first, choices within scene.
        for i,s in enumerate(self.scenes):
            for span in s.spans:work.add(span.text,str(i),high=(i<3 or span.choice and i<10))

    def fingerprint(self):
        h=hashlib.sha256()
        for p in self.files:
            st=p.stat();h.update(p.relative_to(self.root).as_posix().encode('utf-8'));h.update(str((st.st_size,st.st_mtime_ns)).encode())
        return h.hexdigest()

    def clone(self,side,progress=lambda a,b:None):
        if self.prefetch_only:raise ValueError('PREFETCH_READ_ONLY')
        fp=self.fingerprint();clone=side/('juego-'+fp[:16]);marker=clone/'.ia-kirikiri-copy.json'
        if clone.exists():
            if not safe(clone) or not safe(marker) or json.loads(marker.read_text('utf-8'))!={'schema':'kiri-copy-v1','source':fp}:raise ValueError('COPIA_EXISTENTE_NO_VERIFICADA')
            return clone
        files=enumerate_files(self.root,save=True)
        need=sum(p.stat().st_size for p in files)
        if shutil.disk_usage(side).free<need+(64<<20):raise ValueError('ESPACIO_INSUFICIENTE_PARA_COPIA')
        stage=Path(tempfile.mkdtemp(dir=side,prefix='copia-parcial-'))
        try:
            for i,p in enumerate(files,1):
                rel=p.relative_to(self.root);dst=stage/rel;dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(p,dst)
                if i%30==0 or i==len(files):progress(i,len(files))
            if fp!=self.fingerprint():raise ValueError('ORIGINAL_CAMBIO_DURANTE_COPIA')
            jwrite(stage/marker.name,{'schema':'kiri-copy-v1','source':fp})
            stage.rename(clone);return clone
        except BaseException:
            shutil.rmtree(stage,ignore_errors=True);raise

    def prepare(self,clone,work):
        if self.prefetch_only:raise ValueError('PREFETCH_READ_ONLY')
        counts=Counter();patch=[];records=[]
        journal=clone/'.ia-kirikiri-patch.json'
        if journal.exists():
            if not safe(journal):raise ValueError('PATCH_RECEIPT')
            rec=json.loads(journal.read_text('utf-8'))
            if rec.get('schema')!='kiri-patch-v1' or rec.get('name')!=self.patch_next:raise ValueError('PATCH_RECEIPT')
            old=clone/rec['name']
            if not inside_regular(old,clone) or digest(old)!=rec['sha256']:raise ValueError('PATCH_AJENO')
            old.unlink();journal.unlink()
        for s in self.scenes:
            # Only translate if the output passes KAG syntax guard.
            translated,n,choices=apply(s.text,s.spans,work.lookup)
            if n:
                b=encode(translated)
                if s.loose:
                    p=clone/s.rel
                    if not inside_regular(p,clone):raise ValueError('COPIA_SCRIPT_PATH')
                    write(p,b);counts['archivos_sueltos']+=1
                else:patch.append((s.rel,b))
                counts['fragmentos']=counts['fragmentos']+n;counts['opciones']+=choices
            elif s.loose:
                # Refresh from source on each preparation; never retranslate a
                # previously translated copy or retain a stale result.
                src=self.root/s.rel;dst=clone/s.rel
                if not inside_regular(dst,clone):raise ValueError('COPIA_SCRIPT_PATH')
                raw=src.read_bytes()
                if raw!=dst.read_bytes():write(dst,raw)
        if patch:
            if not self.patch_next:raise ValueError('PATCH_ROUTE')
            dst=clone/self.patch_next
            if dst.exists() or dst.is_symlink():raise ValueError('PATCH_AJENO')
            try:write_patch(dst,patch)
            except BaseException:
                if dst.exists():dst.unlink()
                raise
            jwrite(journal,{'schema':'kiri-patch-v1','name':self.patch_next,'sha256':digest(dst)})
            counts['guiones_patch']=len(patch)
        return dict(counts)

