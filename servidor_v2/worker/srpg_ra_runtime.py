"""Independent SRPG RA01: explicit JSON localization, local OPUS, native cache.
No game executable, data.dts, runtime.rts, script, save or source export is rewritten.
"""
from __future__ import annotations
import contextlib,hashlib,json,os,re,sqlite3,stat,subprocess,tempfile,threading,time
from pathlib import Path
from urllib.parse import quote
SCHEMA='servidor-srpg-ra01-v1'
POLICY='srpg-ra01-text-v1'
STATE='IA Traductora/SRPG'
PLUGIN='Plugin/ServidorSRPG_RA01.js'
CATEGORY='Material/ServidorSRPG'
MAX_TEXT=4800
MAX_ROWS=20000
MAX_CACHE=8*1024*1024
FIELDS={'name','description','text','message','dialogue','title','caption','label','help','comment','choice','choices','option','options','victorycondition','defeatcondition','objective','objectiveText'.lower(),'greeting','words','word','messages','texts'}
DENIED={'custom','script','code','formula','path','filename','file','url','id','key','type','condition','command','expression','parameter','parameters','resource','graphic','audio','font','switch','variable'}
MODEL_FILES=('model.bin','source.spm','target.spm','config.json','shared_vocabulary.json','source_vocabulary.json','target_vocabulary.json','OPUS_LICENSE.txt')
REQUIRED={'engine/IATraductora.exe'}|{'engine/models/'+lang+'/'+n for lang in ('opus_en_es','opus_ja_es') for n in MODEL_FILES}
TOKEN=re.compile(r'(\\[A-Za-z]+(?:\[[^\]\r\n]{0,160}\])?|\\[.!|^<>$\\]|%\d+\$[sdif]|%[sdif]|\{\d+\}|\{[A-Za-z_][A-Za-z0-9_]*\}|<[/]?[A-Za-z][^<>\r\n]{0,120}>|\r\n|\r|\n)')
JP=re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')
EN=re.compile(r'[A-Za-z]')
class SrpgError(RuntimeError):pass
def fail(code):raise SrpgError('SRPG_'+code)
def ordinary(p:Path,directory=False):
    p=p.absolute()
    for x in (p,*p.parents):
        try:s=x.lstat()
        except OSError:fail('FILE_MISSING')
        if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:fail('LINK_REFUSED')
        if x==p and not directory:
            if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1:fail('FILE_TYPE')
        elif not stat.S_ISDIR(s.st_mode):fail('PATH_TYPE')
    return p
def safe_base(s):
    return isinstance(s,str) and 0<len(s)<=200 and s not in ('.','..') and not any(c in s for c in ('/','\\',':','\0')) and not s.endswith((' ','.'))
def bounded(p,limit):
    ordinary(p)
    if p.stat().st_size>limit:fail('SIZE_LIMIT')
    with p.open('rb') as f:b=f.read(limit+1)
    if len(b)>limit:fail('SIZE_LIMIT')
    return b
def digest(p):
    ordinary(p);h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('duplicate key')
        out[k]=v
    return out
def atomic(p,data):
    ordinary(p.parent,True)
    if p.exists():ordinary(p)
    fd,tmp=tempfile.mkstemp(prefix='.srpg-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        with contextlib.suppress(FileNotFoundError):os.unlink(tmp)
def verify(game,engine):
    root=game/STATE;ordinary(root,True)
    r=json.loads(bounded(root/'installation.json',128*1024),object_pairs_hook=unique)
    if r.get('schema')!=SCHEMA or r.get('active') is not True or not safe_base(r.get('original')) or not safe_base(r.get('source')):fail('RECEIPT')
    if set(r.get('files',{}))!=REQUIRED:fail('ENGINE')
    ordinary(engine,True);ordinary(root/'engine',True)
    if not os.path.samefile(engine,root/'engine'):fail('ENGINE')
    if digest(game/r['original'])!=r.get('original_sha256') or digest(game/'data.dts')!=r.get('data_sha256') or digest(game/PLUGIN)!=r.get('plugin_sha256'):fail('ORIGINAL_OR_PLUGIN_CHANGED')
    for rel in REQUIRED:
        if digest(root/rel)!=r['files'][rel]:fail('ASSET_HASH')
    if bounded(game/CATEGORY/'owner.txt',128)!=(SCHEMA+'\n'+r['original_sha256']+'\n').encode():fail('CACHE_OWNERSHIP')
    ordinary(game/CATEGORY/'cache.txt');ordinary(game/'Localization'/r['source'],True)
    return root,r
def language(s):
    core=TOKEN.sub('',s)
    if not core.strip() or len(s)>MAX_TEXT or len(s)<2 or re.search(r'https?://|[A-Za-z]:[\\/]|[\w/.-]+\.(?:js|exe|dll|png|jpg|wav|json|dts|rts)\b',core,re.I):return None
    if any(ord(c)<32 and c not in '\r\n\t' for c in core) or any(c in core for c in '\\{}<>'):return None
    if re.fullmatch(r'[\d\s+\-.,:/%()]+',core) or re.fullmatch(r'[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+',core.strip()):return None
    if JP.search(core):return 'ja'
    if EN.search(core):return 'en'
    return None
def candidates(value):
    # Only explicit textual schema fields, not every JSON string.
    stack=[(value,False,0)];seen=0
    while stack:
        v,allowed,depth=stack.pop();seen+=1
        if depth>32 or seen>200000:raise ValueError('JSON budget')
        if isinstance(v,str):
            if allowed and language(v):yield v
        elif isinstance(v,list):
            stack.extend((x,allowed,depth+1) for x in reversed(v))
        elif isinstance(v,dict):
            for k,x in reversed(list(v.items())):
                key=k.lower()
                if key in DENIED:continue
                stack.append((x,key in FIELDS,depth+1))
def translate_text(neural,quality,source):
    lang=language(source)
    if not lang:return None
    out=[]
    for part in TOKEN.split(source):
        if not part:continue
        if TOKEN.fullmatch(part) or not part.strip() or not (JP.search(part) or EN.search(part)):
            out.append(part);continue
        l=len(part)-len(part.lstrip());r=len(part.rstrip());core=part[l:r]
        if len(core)>600:return None # whole source retained; no partial sentences
        translated=neural.translate(lang,core)
        if not isinstance(translated,str) or not translated.strip() or len(translated)>4000 or TOKEN.search(translated) or quality(lang,core,translated):return None
        if any(c in translated for c in '\\{}<>') or any(ord(c)<32 for c in translated):return None
        out.append(part[:l]+translated+part[r:])
    result=''.join(out)
    if TOKEN.findall(source)!=TOKEN.findall(result) or len(result)>12000 or result==source:return None
    return result
class Memory:
    def __init__(self,root,game_id):
        path=root/'memory.sqlite3'
        for p in (path,Path(str(path)+'-wal'),Path(str(path)+'-shm')):
            if p.exists():ordinary(p)
        self.db=sqlite3.connect(path,timeout=5)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS srpg_translation (game TEXT,policy TEXT,language TEXT,source TEXT,output TEXT,PRIMARY KEY(game,policy,language,source))')
        self.db.commit();self.game=game_id
    def get(self,lang,source):
        r=self.db.execute('SELECT output FROM srpg_translation WHERE game=? AND policy=? AND language=? AND source=?',(self.game,POLICY,lang,source)).fetchone()
        return r[0] if r else None
    def put(self,lang,source,out):
        self.db.execute('INSERT OR REPLACE INTO srpg_translation VALUES (?,?,?,?,?)',(self.game,POLICY,lang,source,out));self.db.commit()
    def close(self):self.db.close()
def snapshot(entries):
    rows=[];used=0
    for source,out in entries.items():
        if len(rows)>=MAX_ROWS:break
        line=(quote(source,safe='')+'\t'+quote(out,safe='')+'\n').encode('ascii')
        if used+len(line)>MAX_CACHE-64:break
        rows.append(line);used+=len(line)
    return b'SERVIDOR_SRPG_RA01\t'+str(len(rows)).encode()+b'\n'+b''.join(rows),len(rows)
class Preparation:
    def __init__(self,game,root,receipt,neural_factory,quality):
        self.game=game;self.root=root;self.receipt=receipt;self.neural_factory=neural_factory;self.quality=quality
        self.stop=threading.Event();self.done=threading.Event();self.lock=threading.RLock();self.phase='preparing'
        self.counts={'candidates':0,'ready':0,'memory':0,'rejected':0,'published':0,'skipped':0,'partial':0}
    def report(self,phase=None):
        with self.lock:
            if phase:self.phase=phase
            atomic(self.root/'status.json',json.dumps({'schema':SCHEMA,'phase':self.phase,'counts':self.counts,'time':int(time.time()),'runtime_certified':False,'gameplay_certified':False},separators=(',',':')).encode())
    def run(self):
        mem=None
        try:
            mem=Memory(self.root,self.receipt['original_sha256']+':'+self.receipt['data_sha256'])
            source=self.game/'Localization'/self.receipt['source'];ordinary(source,True)
            all_text={};files=0;total=0
            for folder,dirs,names in os.walk(source,followlinks=False):
                dirs[:]=sorted(x for x in dirs if not x.startswith('.') and not (Path(folder)/x).is_symlink())
                if len(Path(folder).relative_to(source).parts)>8:dirs[:]=[];continue
                for name in sorted(names):
                    if self.stop.is_set():return
                    if not name.lower().endswith('.json'):continue
                    p=Path(folder)/name
                    if files>=512 or total>=64*1024*1024 or len(all_text)>=MAX_ROWS:
                        self.counts['partial']=1;break
                    try:
                        raw=bounded(p,4*1024*1024);files+=1;total+=len(raw)
                        value=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
                        for text in candidates(value):
                            if len(all_text)>=MAX_ROWS:self.counts['partial']=1;break
                            all_text.setdefault(text,None)
                    except (OSError,ValueError,UnicodeError,SrpgError,RecursionError):self.counts['skipped']+=1
                if self.counts['partial']:break
            self.counts['candidates']=len(all_text)
            # Warm memory first, so cached translations become available before
            # expensive model initialization. Never use an unvalidated partial row.
            entries={};pending=[]
            for source in all_text:
                if self.stop.is_set():return
                lang=language(source);out=mem.get(lang,source)
                if out and TOKEN.findall(source)==TOKEN.findall(out) and len(out)<=12000:
                    entries[source]=out;self.counts['memory']+=1
                else:pending.append((lang,source))
            def publish():
                raw,n=snapshot(entries);atomic(self.game/CATEGORY/'cache.txt',raw)
                self.counts['published']=n
                if n<len(entries):self.counts['partial']=1
                self.report()
            publish()
            neural=None;last=time.monotonic()
            for lang,source in pending:
                if self.stop.is_set():break
                if neural is None:neural=self.neural_factory(self.root/'engine')
                try:out=translate_text(neural,self.quality,source)
                except Exception:out=None
                if out:
                    mem.put(lang,source,out);entries[source]=out;self.counts['ready']+=1
                else:self.counts['rejected']+=1
                if time.monotonic()-last>=1:
                    publish();last=time.monotonic()
            publish()
        except Exception:
            self.report('failed')
        finally:
            if mem:mem.close()
            self.done.set()

def run_srpg(game,engine,neural_factory,quality,mode):
    game=Path(game).absolute();root=game/STATE
    if mode=='batch-proof':
        # Internal packaged regression: use the actual frozen worker, actual
        # local models and a neutral fixed fixture, never a commercial game.
        # This path is admitted only on a verified loose installation.
        from srpg_inplace_runtime import translate_group
        root,receipt=verify(game,Path(engine))
        sentences={
            'en':['Open the door, please.','Thank you very much.','Where is the train station?','The sky is blue.','Good morning.','I need some water.','Close the window.','See you tomorrow.'],
            'ja':['おはようございます。','ありがとうございます。','駅はどこですか？','空が青いです。','水をください。','窓を閉めてください。','また明日。','今日はいい天気です。']
        }
        model=neural_factory(root/'engine');stats={}
        rows=translate_group(model,quality,[(lang,s) for lang,lines in sentences.items() for s in lines],stats)
        accepted={lang:sum(a==lang for a,_,_ in rows) for lang in sentences}
        if stats.get('opus_call_errors',0)!=0 or stats.get('opus_calls',0)!=4 or min(accepted.values())<4:raise SystemExit(1)
        atomic(root/'batch-proof.json',json.dumps({'schema':'srpg-ra04-batch-proof-v1','accepted':accepted,'calls':stats['opus_calls'],'errors':0,'inputs':16,'runtime_certified':False}).encode())
        return
    if (root/'inplace.json').exists():
        from srpg_inplace_runtime import run_inplace
        try:
            receipt=json.loads(bounded(root/'inplace.json',1024*1024),object_pairs_hook=unique)
            if receipt.get('launcher_name')=='SRPG IA.exe':
                if mode not in ('live','play','now','native-install'):fail('USE_NATIVE_LAUNCHER')
                from srpg_native_live import run_live
                return run_live(game,engine,neural_factory,quality,install_only=mode=='native-install')
            return run_inplace(game,engine,neural_factory,quality,mode)
        except Exception as e:
            # Busy/closed-game guards must not replace the previous owner's
            # session report, nor display that report as a giant error box.
            code=str(e) if isinstance(e,SrpgError) else ''
            raise SystemExit(3 if code=='SRPG_SESSION_BUSY' else 4 if code=='SRPG_CLOSE_GAME_FIRST' else 1) from None
    if (root/'packed.json').exists():
        from srpg_packed_runtime import run_packed
        return run_packed(game,engine,neural_factory,quality,mode)
    if mode not in ('prepare','play','now'):fail('MODE')
    ordinary(root,True)
    lock=root/'session.lock'
    try:fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except OSError:fail('SESSION_BUSY')
    os.close(fd)
    prep=None;thread=None;child=None
    try:
        root,receipt=verify(game,Path(engine))
        prep=Preparation(game,root,receipt,neural_factory,quality);prep.report()
        thread=threading.Thread(target=prep.run,daemon=True);thread.start()
        if mode=='prepare':
            prep.done.wait(600)
            if not prep.done.is_set():fail('PREPARATION_TIMEOUT')
            if prep.phase=='failed':fail('PREPARATION_FAILED')
            prep.report('prepared');return
        # Start at most 25 seconds after preparation begins (or immediately
        # in the explicit "Jugar sin espera" mode). No forced game pause.
        if mode=='play':prep.done.wait(25)
        if prep.phase=='failed':fail('PREPARATION_FAILED')
        child=subprocess.Popen([str(game/receipt['original'])],cwd=game,stdin=subprocess.DEVNULL)
        prep.report('playing')
        child.wait()
        prep.stop.set();thread.join(10)
        if thread.is_alive():fail('WORKER_SHUTDOWN_PENDING')
        prep.report('stopped')
    finally:
        if prep:prep.stop.set()
        if thread and thread.is_alive():thread.join(10)
        # A timed-out model must not race a restore. Leave the lock on an
        # incomplete shutdown, rather than writing after it is released.
        if not thread or not thread.is_alive():
            with contextlib.suppress(FileNotFoundError):lock.unlink()
