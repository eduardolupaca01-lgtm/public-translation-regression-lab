"""SRPG RA02 SDTS 1209: typed project-tail translation in a private game copy.
Original game data, encryption flag, project identity and all resource bytes
are preserved. No archive extraction of executable scripts/assets.
"""
from __future__ import annotations
import contextlib,copy,hashlib,json,os,re,shutil,struct,subprocess,tempfile,threading,time
from pathlib import Path
from srpg_ra_runtime import ordinary,bounded,digest,atomic,unique,safe_base,language,translate_text,Memory,TOKEN,REQUIRED,SrpgError
SCHEMA='servidor-srpg-ra02-packed-v1'
STATE='IA Traductora/SRPG'
EXTRA={'engine/srpg-project-codec.exe','engine/SRPG_CODEC_LICENSE.txt','native/launcher.exe'}
FIELDS={'name','description','text','message','dialogue','title','caption','label','help','choice','choices','option','options','victorycondition','defeatcondition','objective','objectivetext','greeting','words','word','messages','texts','windowtitle','gametitle','commandname','displayname','information','explanation','question','answer','string','strings','textlist'}
DENIED={'custom','customparameters','script','code','formula','path','filename','file','url','id','key','type','condition','expression','parameter','parameters','resource','graphic','audio','font','switch','variable','comment','speaker','savefiletitle'}
MAX_PROJECT=128*1024*1024
MAX_ROWS=40000
def fail(code):raise SrpgError('SRPG_'+code)
def header(path):
    ordinary(path);size=path.stat().st_size
    with path.open('rb') as f:raw=f.read(168)
    if len(raw)!=168 or raw[:4]!=b'SDTS':fail('DTS_SIGNATURE')
    encrypted,version,load,flags,offset=struct.unpack_from('<5I',raw,4)
    if encrypted not in (0,1) or version!=1209 or flags!=63:fail('DTS_PROFILE_UNSUPPORTED')
    project=168+offset
    if size>4*1024**3 or not 32<=size-project<=MAX_PROJECT:fail('DTS_BOUNDS')
    if any(v>offset for v in struct.unpack_from('<36I',raw,24)):fail('DTS_OFFSETS')
    return raw,project
def safe_catalog_name(name):
    return isinstance(name,str) and 0<len(name)<=500 and name.lower().endswith('.json') and all(safe_base(p) for p in name.split('/'))
def catalog(root,expected=None):
    ordinary(root,True);out={};total=0
    for folder,dirs,names in os.walk(root,followlinks=False):
        for d in dirs:ordinary(Path(folder)/d,True)
        for n in sorted(names):
            p=Path(folder)/n;ordinary(p)
            rel=p.relative_to(root).as_posix()
            if not safe_catalog_name(rel) or len(out)>=4096:fail('CATALOG_PATH')
            raw=bounded(p,16*1024*1024);total+=len(raw)
            if total>MAX_PROJECT:fail('CATALOG_SIZE')
            if expected is not None and hashlib.sha256(raw).hexdigest()!=expected.get(rel):fail('CATALOG_CHANGED')
            out[rel]=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
    if not out or expected is not None and set(out)!=set(expected):fail('CATALOG_CHANGED')
    return out
def priority(name):
    n=name.lower()
    # Title/UI and the first map receive priority, followed by map/event
    # dialogue and database labels. No dependency on a particular game title.
    if 'title' in n or 'layout' in n:return (0,n)
    if re.search(r'(?:^|/)map_\d+\.json$',n):return (1,n)
    if 'event' in n:return (2,n)
    return (3,n)
def locations(v):
    """Yield paths of explicitly typed display strings. Preserve all other JSON."""
    stack=[(v,(),False,0)];count=0
    while stack:
        value,path,allowed,depth=stack.pop();count+=1
        if count>500000 or depth>48:fail('CATALOG_STRUCTURE')
        if isinstance(value,str):
            if allowed and language(value):yield path,value
        elif isinstance(value,list):
            stack.extend((x,path+(i,),allowed,depth+1) for i,x in reversed(list(enumerate(value))))
        elif isinstance(value,dict):
            for k,x in reversed(list(value.items())):
                if not isinstance(k,str) or k.lower() in DENIED:continue
                stack.append((x,path+(k,),k.lower() in FIELDS,depth+1))
def set_at(v,path,out):
    if not path:fail('CATALOG_STRUCTURE')
    for i in path[:-1]:v=v[i]
    v[path[-1]]=out
def normalized(v):
    # speaker is derived metadata from the native exporter, not an applied
    # field. Every other key, ID, value and array order remains comparable.
    if isinstance(v,dict):return {k:normalized(x) for k,x in v.items() if k!='speaker'}
    if isinstance(v,list):return [normalized(x) for x in v]
    return v
def make_patch(values,entries):
    result=copy.deepcopy(values);changed=0
    for name,base in values.items():
        for path,source in locations(base):
            target=entries.get(source)
            if not target or target==source or TOKEN.findall(source)!=TOKEN.findall(target):continue
            set_at(result[name],path,target);changed+=1
    return result,changed
def save_patch(root,values):
    for name,value in values.items():
        if not safe_catalog_name(name):fail('CATALOG_PATH')
        dest=root/Path(name);dest.parent.mkdir(parents=True,exist_ok=True)
        ordinary(dest.parent,True)
        dest.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
def copy_archive(original,encoded,destination):
    """Copy exact archive prefix; only the encrypted project tail is replaced."""
    raw,offset=header(original);ordinary(encoded)
    size=encoded.stat().st_size
    if not 32<=size<=MAX_PROJECT or offset+size>4*1024**3:fail('ENCODED_PROJECT_SIZE')
    prefix=hashlib.sha256()
    with original.open('rb') as src,destination.open('xb') as out:
        remain=offset
        while remain:
            b=src.read(min(remain,1024*1024))
            if not b:fail('DTS_PREFIX_TRUNCATED')
            out.write(b);prefix.update(b);remain-=len(b)
        with encoded.open('rb') as f:shutil.copyfileobj(f,out,1024*1024)
        out.flush();os.fsync(out.fileno())
    if header(destination)!=(raw,offset):fail('DTS_HEADER_CHANGED')
    with destination.open('rb') as f:
        h=hashlib.sha256();remain=offset
        while remain:
            b=f.read(min(remain,1024*1024))
            if not b:fail('DTS_PREFIX_TRUNCATED')
            h.update(b);remain-=len(b)
    if h.digest()!=prefix.digest():fail('DTS_RESOURCE_CHANGED')
def verified_receipt(game,engine):
    root=game/STATE;ordinary(root,True)
    r=json.loads(bounded(root/'packed.json',1024*1024),object_pairs_hook=unique)
    if r.get('schema')!=SCHEMA or r.get('active') is not True or not safe_base(r.get('original')):fail('PACKED_RECEIPT')
    if set(r.get('files',{}))!=REQUIRED|EXTRA:fail('PACKED_RECEIPT')
    ordinary(engine,True);ordinary(root/'engine',True)
    if not os.path.samefile(engine,root/'engine'):fail('ENGINE')
    for name,h in r['files'].items():
        if digest(root/Path(name))!=h:fail('ASSET_HASH')
    originals=r.get('original_files',{});required={r['original'],'data.dts','runtime.rts'}
    if not required<=set(originals) or set(originals)-required-{'system.dat'}:fail('PACKED_RECEIPT')
    if originals[r['original']]!=r.get('original_sha256') or originals['data.dts']!=r.get('data_sha256'):fail('PACKED_RECEIPT')
    clone=root/'juego';ordinary(clone,True)
    for n,h in originals.items():
        if digest(game/n)!=h:fail('ORIGINAL_CHANGED')
        if n!='data.dts' and digest(clone/n)!=h:fail('CLONE_CHANGED')
    if digest(game/'Jugar SRPG con IA.exe')!=r['files']['native/launcher.exe']:fail('LAUNCHER_HASH')
    # The clone may be a translated archive from a previous session. Verify
    # the complete owned file before running the original executable.
    expected=r['data_sha256'];snap=root/'playback.json'
    if snap.exists():
        s=json.loads(bounded(snap,4096),object_pairs_hook=unique)
        if s.get('schema')!=SCHEMA or s.get('original')!=expected or not re.fullmatch('[0-9a-f]{64}',s.get('sha256','')):fail('PLAYBACK_RECEIPT')
        expected=s['sha256']
    if digest(clone/'data.dts')!=expected:fail('CLONE_DTS_CHANGED')
    if header(game/'data.dts')!=header(clone/'data.dts'):fail('DTS_HEADER_CHANGED')
    return root,r,clone,catalog(root/'catalog',r['catalog'])
def build_snapshot(game,root,r,clone,values,entries,counts):
    values_out,changed=make_patch(values,entries)
    if not changed:return False
    # No authored script or original file is touched. The helper is already
    # verified by the receipt and only receives paths inside the owned stage.
    with tempfile.TemporaryDirectory(prefix='.srpg-native-',dir=root) as td:
        temp=Path(td);patch=temp/'patch';out=temp/'out';patch.mkdir();out.mkdir()
        save_patch(patch,values_out)
        codec=root/'engine'/'srpg-project-codec.exe'
        result=subprocess.run([str(codec),'apply',str(game/'data.dts'),str(out),str(patch),str(root/'catalog')],cwd=root/'engine',stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:fail('TYPED_APPLY_FAILED')
        checked=catalog(out/'verify')
        if normalized(checked)!=normalized(values_out):fail('TYPED_REEXPORT_MISMATCH')
        stage=temp/'data.dts'
        copy_archive(game/'data.dts',out/'project.enc',stage)
        if digest(game/'data.dts')!=r['data_sha256']:fail('ORIGINAL_CHANGED')
        # Do not replace a running game's archive. Only called before launch
        # or after the owned child has exited. Keep a previous valid snapshot
        # for rollback if publishing the receipt fails.
        live=clone/'data.dts';ordinary(live);previous=temp/'previous.dts'
        new_hash=digest(stage)
        os.replace(live,previous)
        try:
            os.replace(stage,live)
            atomic(root/'playback.json',json.dumps({'schema':SCHEMA,'original':r['data_sha256'],'sha256':new_hash,'applied_fields':changed},separators=(',',':')).encode())
        except BaseException:
            os.replace(previous,live);raise
        counts['applied_fields']=changed;counts['published']=len(entries)
        return True
class Work:
    def __init__(self,root,r,values,neural_factory,quality):
        self.root=root;self.r=r;self.values=values;self.factory=neural_factory;self.quality=quality
        self.counts={'candidates':0,'ready':0,'memory':0,'rejected':0,'deferred':0,'published':0,'applied_fields':0}
        self.entries={};self.stop=threading.Event();self.done=threading.Event();self.error=None
        self.guard=threading.RLock();self.phase='preparing'
    def report(self,phase=None):
        with self.guard:
            if phase:self.phase=phase
            atomic(self.root/'packed-status.json',json.dumps({'schema':SCHEMA,'phase':self.phase,'counts':self.counts,'time':int(time.time()),'runtime_certified':False,'gameplay_certified':False,'mode':'native_static_snapshot'},separators=(',',':')).encode())
    def run(self,seconds=None,max_new=None):
        mem=None
        try:
            texts={}
            for name in sorted(self.values,key=priority):
                for _,source in locations(self.values[name]):
                    if len(texts)>=MAX_ROWS:self.counts['deferred']+=1;continue
                    texts.setdefault(source,None)
            self.counts['candidates']=len(texts)
            mem=Memory(self.root,self.r['original_sha256']+':'+self.r['data_sha256'])
            pending=[]
            for source in texts:
                lang=language(source);out=mem.get(lang,source)
                if out and out!=source and len(out)<=12000 and TOKEN.findall(out)==TOKEN.findall(source):
                    self.entries[source]=out;self.counts['memory']+=1
                else:pending.append((lang,source))
            self.report()
            deadline=time.monotonic()+seconds if seconds is not None else float('inf')
            neural=None;last=time.monotonic();attempts=0
            for i,(lang,source) in enumerate(pending):
                if self.stop.is_set() or time.monotonic()>=deadline or max_new is not None and attempts>=max_new:
                    self.counts['deferred']+=len(pending)-i;break
                attempts+=1
                if neural is None:neural=self.factory(self.root/'engine')
                try:out=translate_text(neural,self.quality,source)
                except Exception:out=None
                if out:mem.put(lang,source,out);self.entries[source]=out;self.counts['ready']+=1
                else:self.counts['rejected']+=1
                if time.monotonic()-last>=1:self.report();last=time.monotonic()
            self.report()
        except Exception as e:
            self.error='SRPG_PACKED_WORKER_FAILED';self.report(self.error)
        finally:
            if mem:mem.close()
            self.done.set()
def run_packed(game,engine,neural_factory,quality,mode):
    game=Path(game).absolute();root=game/STATE;ordinary(root,True)
    if mode not in ('prepare','play','now'):fail('MODE')
    lock=root/'session.lock'
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except OSError:fail('SESSION_BUSY')
    os.close(fd);worker=None;thread=None;child=None
    try:
        root,r,clone,values=verified_receipt(game,Path(engine))
        worker=Work(root,r,values,neural_factory,quality);worker.report()
        if mode=='prepare':
            # Installation uses this path: initial native Spanish snapshot,
            # not a launcher-only "success". More text is prepared in play.
            worker.run(seconds=45,max_new=192)
            if worker.error or not build_snapshot(game,root,r,clone,values,worker.entries,worker.counts):fail('INITIAL_NATIVE_TRANSLATION_FAILED')
            worker.report('prepared');return
        # The installed copy already contains a verified initial snapshot.
        # Continue the remaining inventory while the user plays. A closed
        # native archive cannot refresh in place, so the next snapshot is
        # published only after the game closes (or before launch if ready).
        thread=threading.Thread(target=worker.run,daemon=True);thread.start()
        if mode=='play':worker.done.wait(25)
        if worker.error:fail('PACKED_WORKER_FAILED')
        child=subprocess.Popen([str(clone/r['original'])],cwd=clone,stdin=subprocess.DEVNULL)
        worker.report('playing');child.wait()
        worker.stop.set();thread.join(20)
        if thread.is_alive():fail('WORKER_SHUTDOWN_PENDING')
        if worker.error:fail('PACKED_WORKER_FAILED')
        if worker.counts['ready']>0:
            build_snapshot(game,root,r,clone,values,worker.entries,worker.counts)
        else:
            snap=root/'playback.json'
            if snap.exists():
                old=json.loads(bounded(snap,4096));worker.counts['applied_fields']=old.get('applied_fields',0)
        worker.report('stopped')
    except Exception as e:
        if worker:
            worker.report('SRPG_TYPED_APPLY_FAILED' if str(e) in ('SRPG_TYPED_APPLY_FAILED','SRPG_TYPED_REEXPORT_MISMATCH','SRPG_INITIAL_NATIVE_TRANSLATION_FAILED') else 'SRPG_PACKED_WORKER_FAILED')
        raise
    finally:
        if worker:worker.stop.set()
        if thread and thread.is_alive():thread.join(10)
        if not thread or not thread.is_alive():
            with contextlib.suppress(FileNotFoundError):lock.unlink()
