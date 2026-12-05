"""SRPG RA03: typed native dialogue, original-directory playback and rollback.
No second executable or persistent duplicate resource archive is created.
"""
from __future__ import annotations
import contextlib,copy,hashlib,json,os,re,struct,subprocess,tempfile,threading,time
from pathlib import Path
from srpg_ra_runtime import ordinary,bounded,digest,atomic,unique,safe_base,language,Memory,TOKEN,JP,EN,REQUIRED,SrpgError
from srpg_packed_runtime import header,catalog,normalized,save_patch,copy_archive,priority,EXTRA,MAX_PROJECT
SCHEMA='servidor-srpg-ra03-inplace-v1'
POLICY='srpg-ra04-typed-events-v2'
OPUS_BATCH_LIMIT=6
STATE='IA Traductora/SRPG'
FIELDS={'name','description','desc','text','message','dialogue','title','caption','label','help','choice','choices','option','options','victorycondition','defeatcondition','victoryconds','defeatconds','objective','objectivetext','greeting','words','word','messages','texts','commandname','commandmsg','mapname','chaptername','infotext','msg','displayname','information','explanation','question','answer','string','strings','textlist'}
DENIED={'custom','customparameters','script','code','formula','path','filename','file','url','id','key','type','condition','expression','parameter','parameters','resource','graphic','audio','font','fontname','switch','variable','comment','speaker','savefiletitle','windowtitle','gametitle','command','rewarddata','data'}
MAX_ROWS=50000
# Exact standard interface terminology, not game dialogue or a substitute
# for OPUS. Preserve author decorations; protect original title/save identity.
TERMS={'SAVE':'GUARDAR','LOAD':'CARGAR','CONFIG':'AJUSTES','EXTRA':'EXTRAS','START':'EMPEZAR','SHUT DOWN':'SALIR',
       'セーブ':'Guardar','ロード':'Cargar','コンフィグ':'Ajustes','タイトルへ':'Título','ターン終了':'Fin del turno',
       'ユニット整理':'Organizar unidades','レベルアップ':'Subir nivel','ショップ':'Tienda','ショップ一覧':'Tiendas',
       '目標確認':'Objetivos','経験値配分':'Repartir EXP','スキル一覧':'Habilidades','ユニット概要':'Unidades',
       'クエストマップ':'Mapa de misiones','サブイベント':'Eventos secundarios','会話選択':'Conversaciones',
       '次の話へ進む':'Siguiente capítulo','ボーナス交換':'Canjear bonos','シーン回想':'Escenas',
       'キャラクター解説':'Personajes','用語解説':'Glosario','ギャラリー':'Galería','サウンドルーム':'Música'}
def fail(code):raise SrpgError('SRPG_'+code)
def glossary(s):
    marks='【】[]★☆≪≫《》*「」『』'
    left=len(s)-len(s.lstrip(marks));right=len(s.rstrip(marks))
    if right<=left:return None
    key=s[left:right]
    value=TERMS.get(key) or TERMS.get(key.upper())
    return s[:left]+value+s[right:] if value else None
def lang(s):
    value=language(s)
    if value:return value
    if isinstance(s,str) and len(s.strip())==1 and JP.fullmatch(s.strip()):return 'ja'
    return None
def locations(value):
    """Explicit text fields and typed message/choice event payloads only.
    A script event's data, identifiers, formulas and metadata never qualify.
    """
    stack=[(value,(),False,0)];count=0
    while stack:
        v,path,allowed,depth=stack.pop();count+=1
        if count>1000000 or depth>64:fail('CATALOG_STRUCTURE')
        if isinstance(v,str):
            if allowed and lang(v):yield path,v
        elif isinstance(v,list):
            stack.extend((x,path+(i,),allowed,depth+1) for i,x in reversed(list(enumerate(v))))
        elif isinstance(v,dict):
            event=v.get('type');payload=v.get('data')
            if event in ('message','choice') and isinstance(payload,list) and (event!='message' or len(payload)==1) and all(isinstance(x,str) for x in payload):
                for i,text in enumerate(payload):
                    if lang(text):yield path+('data',i),text
            for k,x in reversed(list(v.items())):
                if not isinstance(k,str) or k.lower() in DENIED:continue
                stack.append((x,path+(k,),k.lower() in FIELDS,depth+1))
def set_at(v,path,out):
    for i in path[:-1]:v=v[i]
    v[path[-1]]=out
def make_patch(values,entries):
    result=copy.deepcopy(values);changed=0
    for name,base in values.items():
        for path,source in locations(base):
            target=entries.get(source)
            if target and target!=source and TOKEN.findall(source)==TOKEN.findall(target):
                set_at(result[name],path,target);changed+=1
    return result,changed
class NativeMemory(Memory):
    def get(self,language,source):
        r=self.db.execute('SELECT output FROM srpg_translation WHERE game=? AND policy=? AND language=? AND source=?',(self.game,POLICY,language,source)).fetchone()
        return r[0] if r else None
    def put_many(self,rows):
        self.db.executemany('INSERT OR REPLACE INTO srpg_translation VALUES (?,?,?,?,?)',[(self.game,POLICY,a,b,c) for a,b,c in rows]);self.db.commit()
def translate_group(neural,quality,rows,diagnostics=None):
    """Use the actual shared OPUS contract: at most 6 source segments.
    Preserve native controls and outer author punctuation. Distinguish
    infrastructure errors from quality rejections; never discard good peers.
    """
    diagnostics=diagnostics if diagnostics is not None else {}
    def bump(name,n=1):diagnostics[name]=diagnostics.get(name,0)+n
    plans={};segments={};failed=set()
    opens="(（[［【「『《〈〔";closes=")）]］】」』》〉〕"
    for language,source in rows:
        parts=[];valid=True
        for part in TOKEN.split(source):
            if not part:continue
            if TOKEN.fullmatch(part) or not part.strip() or not (JP.search(part) or EN.search(part)):
                parts.append((part,None,''));continue
            l=len(part)-len(part.lstrip());r=len(part.rstrip());core=part[l:r]
            # Outer delimiters are literal, not sent to OPUS. The shared
            # native quality guard expects consistent boundary punctuation.
            left=len(core)-len(core.lstrip(opens))
            right=len(core.rstrip(closes))
            if right>left:
                l+=left;r=l+right-left;core=part[l:r]
            if len(core)>600 or not core.strip():valid=False;break
            k=(language,core);segments[k]=None;parts.append((part[:l],k,part[r:]))
        if valid:plans[(language,source)]=parts
        else:bump('unsupported_text')
    def accept(k,out):
        if not isinstance(out,str) or not out.strip() or len(out)>4000 or TOKEN.search(out) or any(c in out for c in '\\{}<>') or any(ord(c)<32 for c in out):return
        try:reason=quality(k[0],k[1],out)
        except Exception:
            failed.add(k);bump('quality_errors');return
        if reason:return
        segments[k]=out
    def call(group):
        if not group:return
        language=group[0][0];texts=[k[1] for k in group]
        if len(group)>OPUS_BATCH_LIMIT:raise AssertionError('SRPG_OPUS_BATCH_CONTRACT')
        bump('opus_calls')
        try:
            if hasattr(neural,'translate_many'):out=neural.translate_many(language,texts)
            else:out=[neural.translate(language,t) for t in texts]
            if not isinstance(out,(list,tuple)) or len(out)!=len(group):raise RuntimeError('SRPG_OPUS_RESPONSE_CONTRACT')
        except Exception:
            bump('opus_call_errors')
            # Isolate the failing request rather than poisoning the whole batch.
            if len(group)>1:
                middle=len(group)//2;call(group[:middle]);call(group[middle:]);return
            failed.add(group[0]);return
        for k,value in zip(group,out):accept(k,value)
    for language in ('en','ja'):
        keys=[k for k in segments if k[0]==language]
        for at in range(0,len(keys),OPUS_BATCH_LIMIT):call(keys[at:at+OPUS_BATCH_LIMIT])
    result=[]
    for (language,source),parts in plans.items():
        if any(k is not None and k in failed for _,k,_ in parts):
            bump('service_deferred');continue
        if any(k is not None and segments[k] is None for _,k,_ in parts):continue
        out=''.join(a+(segments[k] if k is not None else '')+b for a,k,b in parts)
        if out!=source and len(out)<=12000 and TOKEN.findall(source)==TOKEN.findall(out):result.append((language,source,out))
    return result
def closed(name):
    # The game is Windows-native. Refuse any running matching basename
    # (including a legacy clone). Never terminate another process.
    if os.name!='nt':return
    import ctypes as c
    from ctypes import wintypes as w
    class Entry(c.Structure):
        _fields_=[('dwSize',w.DWORD),('cntUsage',w.DWORD),('th32ProcessID',w.DWORD),('th32DefaultHeapID',c.c_size_t),('th32ModuleID',w.DWORD),('cntThreads',w.DWORD),('th32ParentProcessID',w.DWORD),('pcPriClassBase',w.LONG),('dwFlags',w.DWORD),('szExeFile',w.WCHAR*260)]
    k=c.WinDLL('kernel32',use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
    for fn in (k.Process32FirstW,k.Process32NextW):fn.argtypes=[w.HANDLE,c.POINTER(Entry)];fn.restype=w.BOOL
    k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
    h=k.CreateToolhelp32Snapshot(2,0)
    if h==c.c_void_p(-1).value:fail('PROCESS_CHECK')
    try:
        p=Entry();p.dwSize=c.sizeof(p)
        if not k.Process32FirstW(h,c.byref(p)):fail('PROCESS_CHECK')
        while True:
            if p.szExeFile.casefold()==name.casefold():fail('CLOSE_GAME_FIRST')
            if not k.Process32NextW(h,c.byref(p)):
                if c.get_last_error()!=18:fail('PROCESS_CHECK')
                break
    finally:k.CloseHandle(h)
def write_json(path,value):
    atomic(path,json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf8'))
def hash_prefix(path,offset):
    ordinary(path);h=hashlib.sha256()
    with path.open('rb') as f:
        remaining=offset
        while remaining:
            b=f.read(min(remaining,1024*1024))
            if not b:fail('DTS_PREFIX_TRUNCATED')
            h.update(b);remaining-=len(b)
    return h.hexdigest()
def hash_ok(s):return isinstance(s,str) and re.fullmatch('[0-9a-f]{64}',s) is not None
def read_state(root,live):
    p=root/'archive-state.json';s=json.loads(bounded(p,4096),object_pairs_hook=unique)
    if s.get('schema')!=SCHEMA or not hash_ok(s.get('current')) or s.get('pending') and not hash_ok(s['pending']):fail('ARCHIVE_RECEIPT')
    for n in ('applied_fields','published'):
        if type(s.get(n,0)) is not int or not 0<=s.get(n,0)<=10000000:fail('ARCHIVE_RECEIPT')
    actual=digest(live)
    pending=s.get('pending')
    if actual==s['current']:
        if pending:
            s.pop('pending',None);s.pop('next_fields',None);s.pop('next_published',None);write_json(p,s)
    elif pending and actual==pending:
        s={'schema':SCHEMA,'current':pending,'applied_fields':s.get('next_fields',0),'published':s.get('next_published',0)}
        write_json(p,s)
    else:fail('DTS_FOREIGN_CHANGE')
    return s
def publish_archive(root,live,staged,original_name,fields,published,check_closed=closed):
    # Single atomic replacement, with a durable before/after receipt.
    # A crash before or after the rename is recoverable by the hash ledger.
    check_closed(original_name)
    s=read_state(root,live);new=digest(staged)
    if new==s['current']:return s
    p=root/'archive-state.json'
    journal=dict(s,pending=new,next_fields=fields,next_published=published)
    write_json(p,journal)
    check_closed(original_name)
    if digest(live)!=s['current']:fail('DTS_FOREIGN_CHANGE')
    os.replace(staged,live)
    result=read_state(root,live)
    if result['current']!=new:fail('ARCHIVE_COMMIT')
    return result
def verified_receipt(game,engine):
    root=game/STATE;ordinary(root,True)
    r=json.loads(bounded(root/'inplace.json',1024*1024),object_pairs_hook=unique)
    if r.get('schema')!=SCHEMA or r.get('active') is not True or not safe_base(r.get('original')):fail('INPLACE_RECEIPT')
    if set(r.get('files',{}))!=REQUIRED|EXTRA:fail('INPLACE_RECEIPT')
    ordinary(engine,True);ordinary(root/'engine',True)
    if not os.path.samefile(engine,root/'engine'):fail('ENGINE')
    for name,h in r['files'].items():
        if not hash_ok(h) or digest(root/Path(name))!=h:fail('ASSET_HASH')
    originals=r.get('original_files',{});required={r['original'],'runtime.rts'}
    if not required<=set(originals) or set(originals)-required-{'system.dat'}:fail('INPLACE_RECEIPT')
    if originals[r['original']]!=r.get('original_sha256'):fail('INPLACE_RECEIPT')
    for n,h in originals.items():
        if digest(game/n)!=h:fail('ORIGINAL_CHANGED')
    for n in ('data_sha256','prefix_sha256','backup_sha256'):
        if not hash_ok(r.get(n)):fail('INPLACE_RECEIPT')
    launcher=r.get('launcher_name','Jugar SRPG con IA.exe')
    if launcher not in ('Jugar SRPG con IA.exe','SRPG IA.exe') or digest(game/launcher)!=r['files']['native/launcher.exe']:fail('LAUNCHER_HASH')
    live=game/'data.dts';raw,offset=header(live)
    if offset!=r.get('offset'):
        if launcher!='SRPG IA.exe':fail('DTS_PREFIX_CHANGED')
        from srpg_native_live import native_prefix
        native_prefix(game,r)
    elif hash_prefix(live,offset)!=r['prefix_sha256']:fail('DTS_PREFIX_CHANGED')
    backup=root/'original-project.bin'
    if digest(backup)!=r['backup_sha256'] or not 32<=backup.stat().st_size<=MAX_PROJECT:fail('BACKUP_CHANGED')
    # Verify that the exact original archive can be recovered from current
    # resources and the small encrypted tail, without copying its assets.
    h=hashlib.sha256()
    if offset!=r['offset']:
        class HashWriter:
            def write(self,data):h.update(data)
        native_prefix(game,r,HashWriter())
    else:
        with live.open('rb') as f:
            remaining=offset
            while remaining:
                data=f.read(min(remaining,1024*1024))
                if not data:fail('DTS_PREFIX_TRUNCATED')
                h.update(data);remaining-=len(data)
    with backup.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    if h.hexdigest()!=r['data_sha256']:fail('BACKUP_IDENTITY')
    read_state(root,live)
    return root,r,catalog(root/'catalog',r['catalog'])
def codec_source(live,backup,dst):
    # The native codec reads only SDTS header/version/flags and project tail.
    # A private header+tail envelope avoids duplicating 768 MB of assets.
    raw,_=header(live);h=bytearray(raw);struct.pack_into('<I',h,20,0)
    h[24:168]=bytes(144)
    with dst.open('xb') as out:
        out.write(h)
        with backup.open('rb') as f:
            for b in iter(lambda:f.read(1024*1024),b''):out.write(b)
def build_snapshot(game,root,r,values,entries,counts):
    desired,changed=make_patch(values,entries)
    if not changed:return False
    live=game/'data.dts';closed(r['original'])
    if header(live)[1]!=r['offset']:
        from srpg_native_live import native_prefix
        native_prefix(game,r)
    elif hash_prefix(live,r['offset'])!=r['prefix_sha256']:fail('DTS_PREFIX_CHANGED')
    with tempfile.TemporaryDirectory(prefix='.srpg-native-',dir=root) as td:
        temp=Path(td);patch=temp/'patch';out=temp/'out';patch.mkdir();out.mkdir()
        source=temp/'original.dts';codec_source(live,root/'original-project.bin',source)
        save_patch(patch,desired)
        codec=root/'engine'/'srpg-project-codec.exe'
        result=subprocess.run([str(codec),'apply',str(source),str(out),str(patch),str(root/'catalog')],cwd=root/'engine',stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:fail('TYPED_APPLY_FAILED')
        if normalized(catalog(out/'verify'))!=normalized(desired):fail('TYPED_REEXPORT_MISMATCH')
        stage=temp/'data.dts';copy_archive(live,out/'project.enc',stage)
        # The copy_archive routine has already verified the complete
        # existing prefix (including any independently verified native hook).
        if header(stage)[1]!=header(live)[1]:fail('DTS_PREFIX_CHANGED')
        result=publish_archive(root,live,stage,r['original'],changed,len(entries))
        counts['applied_fields']=result['applied_fields'];counts['published']=result['published']
    return True
def restore(game,root,r):
    live=game/'data.dts';closed(r['original'])
    with tempfile.TemporaryDirectory(prefix='.srpg-restore-',dir=root) as td:
        stage=Path(td)/'data.dts';copy_archive(live,root/'original-project.bin',stage)
        if digest(stage)!=r['data_sha256']:fail('RESTORE_IDENTITY')
        publish_archive(root,live,stage,r['original'],0,0)
    if digest(live)!=r['data_sha256']:fail('RESTORE_IDENTITY')
    r['active']=False;write_json(root/'inplace.json',r)
    write_json(root/'inplace-status.json',{'schema':SCHEMA,'phase':'restored','counts':{},'runtime_certified':False})
class Work:
    def __init__(self,root,r,values,factory,quality):
        self.root=root;self.r=r;self.values=values;self.factory=factory;self.quality=quality
        self.counts={'candidates':0,'ready':0,'memory':0,'glossary':0,'rejected':0,'deferred':0,'published':0,'applied_fields':0,'opus_calls':0,'opus_call_errors':0,'service_deferred':0,'quality_errors':0,'unsupported_text':0}
        self.entries={};self.stop=threading.Event();self.done=threading.Event();self.error=None
        self.guard=threading.RLock();self.phase='preparing'
    def report(self,phase=None):
        with self.guard:
            if phase:self.phase=phase
            write_json(self.root/'inplace-status.json',{'schema':SCHEMA,'phase':self.phase,'counts':dict(self.counts),'time':int(time.time()),'runtime_certified':False,'gameplay_certified':False,'mode':'native_inplace_snapshot','error':self.error})
    def snapshot(self):
        with self.guard:return dict(self.entries)
    def run(self):
        mem=None
        try:
            texts={};menu=set()
            for name in sorted(self.values,key=priority):
                for path,source in locations(self.values[name]):
                    if source not in texts and len(texts)>=MAX_ROWS:
                        with self.guard:self.counts['deferred']+=1
                        continue
                    texts.setdefault(source,None)
                    if path and path[-1]=='commandName':menu.add(source)
            with self.guard:self.counts['candidates']=len(texts)
            mem=NativeMemory(self.root,self.r['original_sha256']+':'+self.r['data_sha256']);pending=[]
            for source in texts:
                language=lang(source);out=glossary(source) if source in menu else None
                if out and out!=source:
                    with self.guard:self.entries[source]=out;self.counts['glossary']+=1
                    continue
                out=mem.get(language,source)
                if out and out!=source and len(out)<=12000 and TOKEN.findall(out)==TOKEN.findall(source):
                    with self.guard:self.entries[source]=out;self.counts['memory']+=1
                else:pending.append((language,source))
            self.report();neural=None;consecutive_errors=0
            for i in range(0,len(pending),16):
                if self.stop.is_set():
                    with self.guard:self.counts['deferred']+=len(pending)-i
                    break
                if neural is None:
                    try:neural=self.factory(self.root/'engine')
                    except Exception:
                        self.error='SRPG_OPUS_INITIALIZATION_FAILED'
                        with self.guard:self.counts['deferred']+=len(pending)-i
                        break
                batch=pending[i:i+16];stats={};rows=translate_group(neural,self.quality,batch,stats)
                mem.put_many(rows)
                with self.guard:
                    for _,source,out in rows:self.entries[source]=out
                    deferred=stats.get('service_deferred',0)
                    self.counts['ready']+=len(rows)
                    self.counts['rejected']+=len(batch)-len(rows)-deferred
                    self.counts['deferred']+=deferred
                    for key,n in stats.items():self.counts[key]=self.counts.get(key,0)+n
                consecutive_errors=consecutive_errors+1 if deferred==len(batch) else 0
                if consecutive_errors>=3:
                    self.error='SRPG_OPUS_SERVICE_UNAVAILABLE'
                    with self.guard:self.counts['deferred']+=len(pending)-i-len(batch)
                    break
                self.report()
            self.report('failed' if self.error else None)
        except Exception as e:
            # No raw game text, paths, SQL or credentials in the report.
            name=type(e).__name__
            self.error={'OperationalError':'SRPG_MEMORY_IO','UnicodeEncodeError':'SRPG_TEXT_ENCODING','OSError':'SRPG_WORKER_IO','ValueError':'SRPG_WORKER_VALUE','TypeError':'SRPG_WORKER_TYPE'}.get(name,'SRPG_INPLACE_WORKER_FAILED')
            with self.guard:self.counts['deferred']=max(self.counts['deferred'],self.counts['candidates']-sum(self.counts[k] for k in ('ready','memory','glossary','rejected')))
            self.report('failed')
        finally:
            if mem:mem.close()
            self.done.set()
def run_inplace(game,engine,neural_factory,quality,mode):
    game=Path(game).absolute();root=game/STATE;ordinary(root,True)
    if mode not in ('prepare','play','now','restore'):fail('MODE')
    lock=root/'session.lock'
    try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except OSError:fail('SESSION_BUSY')
    os.close(fd);work=None;thread=None
    try:
        root,r,values=verified_receipt(game,Path(engine));closed(r['original'])
        if mode=='restore':restore(game,root,r);return
        work=Work(root,r,values,neural_factory,quality);work.report()
        if mode=='prepare':
            # Explicit maintenance/QA only. Ordinary installation never waits
            # for this inventory. A controlled session owns the native archive.
            work.run()
            if work.error:raise SrpgError(work.error)
            if not build_snapshot(game,root,r,values,work.snapshot(),work.counts):fail('NO_VALID_TRANSLATIONS')
            work.report('prepared');return
        thread=threading.Thread(target=work.run,daemon=True);thread.start()
        if mode=='play':
            work.done.wait(25)
            entries=work.snapshot()
            state=read_state(root,game/'data.dts')
            if len(entries)>state.get('published',0):build_snapshot(game,root,r,values,entries,work.counts)
        closed(r['original'])
        child=subprocess.Popen([str(game/r['original'])],cwd=game,stdin=subprocess.DEVNULL)
        work.report('playing');child.wait()
        work.stop.set();thread.join(30)
        if thread.is_alive():fail('WORKER_SHUTDOWN_PENDING')
        if work.error:raise SrpgError(work.error)
        entries=work.snapshot();state=read_state(root,game/'data.dts')
        if len(entries)>state.get('published',0):build_snapshot(game,root,r,values,entries,work.counts)
        else:
            work.counts['published']=state.get('published',0);work.counts['applied_fields']=state.get('applied_fields',0)
        work.report('stopped')
    except Exception as e:
        code=str(e) if isinstance(e,SrpgError) and re.fullmatch(r'SRPG_[A-Z0-9_]{1,90}',str(e)) else 'SRPG_SESSION_IO_OR_RUNTIME'
        if work:
            work.error=work.error or code;work.report('failed')
        else:write_json(root/'inplace-status.json',{'schema':SCHEMA,'phase':'failed','counts':{},'error':code,'runtime_certified':False})
        raise SrpgError(code) from None
    finally:
        if work:work.stop.set()
        if thread and thread.is_alive():thread.join(10)
        if not thread or not thread.is_alive():
            with contextlib.suppress(FileNotFoundError):lock.unlink()
