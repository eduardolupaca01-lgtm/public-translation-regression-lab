"""SRPG RA12: typed startup priority, scene hints and late native pages.
Only supported SDTS 1209 releases with the expected native script lifecycle.
No game process injection, network access, executable patch, or save writes.
"""
from __future__ import annotations
import collections,contextlib,hashlib,json,os,re,secrets,struct,subprocess,tempfile,threading,time,sqlite3
from pathlib import Path
from urllib.parse import quote,unquote
from srpg_ra_runtime import ordinary,bounded,digest,atomic,unique,TOKEN,REQUIRED,SrpgError
from srpg_packed_runtime import header,priority
from srpg_inplace_runtime import (verified_receipt,closed,write_json,read_state,publish_archive,
    locations,lang,glossary,translate_group,NativeMemory,SCHEMA,POLICY,STATE)
from srpg_live_payload import ADAPTER
from srpg_warm_index import valid_pair,display_term,memory_entries,publish_index,index_folder
from srpg_priority import ordered_sources,scene_sources,canonical,aliases,import_recovery,export_recovery,font_fit_bytes,page_inventory,recovery_sources,local_recovery_path,message_pages,derived_page_pairs,seed_pages,base_name
PLAN_SCHEMA='servidor-srpg-live-script-v1'
NAME='zz_Servidor_SRPG_RA12.js'
MAX_SCRIPT=32*1024*1024
MAX_REPLY=96*1024
PREFETCH_ROWS=32
TELEMETRY=('captured','applied','hud','hooks','reply_rows','reply_errors','fit_rejected','lookup_hits','message_applied','max_tick_ms','reply_bytes','f10_toggles','reply_applied','reply_revision','reply_reads','reply_header_errors','reply_missing','reply_unique','warm_reads','warm_hits','warm_unique','warm_errors','scroll_applied','late_pages','late_unique','message_missing','fit_unique','scene_hint','map_hint','fit_recovered','late_waiting','late_controls','late_geometry','late_parser','late_fit','focus_sent','page_requested','page_applied','page_unique','terminal_index')
def fail(code):raise SrpgError('SRPG_'+code)
def word(b,p):return struct.unpack_from('<I',b,p)[0]
def wide(s):
    data=(s+'\0').encode('utf-16le')
    return struct.pack('<I',len(data))+data
def script_plan(raw,section,offset):
    """Validate every length-prefixed UTF16 record and exact material tail.
    The game author scripts are never evaluated or emitted."""
    if len(section)<8 or len(section)>MAX_SCRIPT:fail('LIVE_SCRIPT_SIZE')
    count=word(section,0)
    if not 1<=count<=4096:fail('LIVE_SCRIPT_COUNT')
    p=4;names=[];evidence=set()
    def string():
        nonlocal p
        if p+4>len(section):fail('LIVE_SCRIPT_BOUNDS')
        n=word(section,p);p+=4
        if n<2 or n%2 or p+n>len(section):fail('LIVE_SCRIPT_BOUNDS')
        try:s=section[p:p+n].decode('utf-16le','strict')
        except UnicodeError:fail('LIVE_SCRIPT_ENCODING')
        p+=n
        if not s.endswith('\0') or '\0' in s[:-1]:fail('LIVE_SCRIPT_ENCODING')
        return s[:-1]
    for _ in range(count):
        name=string();source=string();names.append(name)
        if not name.lower().endswith('.js') or len(name)>1024:fail('LIVE_SCRIPT_NAME')
        if name.casefold()==NAME.casefold():fail('LIVE_SCRIPT_ALREADY_PRESENT')
        for marker in ('function ScriptCall_Setup(','function ScriptCall_Move(','function ScriptCall_Draw(','var TextRenderer','setMessageAnalyzerText:','TitleCommand.NewGame'):
            if marker in source:evidence.add(marker)
    at=p
    if p+4>len(section):fail('LIVE_MATERIAL_BOUNDS')
    n=word(section,p);p+=4
    if n>4096:fail('LIVE_MATERIAL_BOUNDS')
    for _ in range(n):
        string() # material name is UTF-16; contents can be opaque binary
        if p+4>len(section):fail("LIVE_MATERIAL_BOUNDS")
        size=word(section,p);p+=4
        if p+size>len(section):fail("LIVE_MATERIAL_BOUNDS")
        p+=size
    if p!=len(section) or len(evidence)!=6:fail('LIVE_PROFILE_UNSUPPORTED')
    script_offset=168+word(raw,164)
    if script_offset+len(section)!=offset:fail('LIVE_SCRIPT_OFFSET')
    record=wide(NAME)+wide(ADAPTER)
    if len(record)>1024*1024:fail('LIVE_SCRIPT_SIZE')
    return count,script_offset+at,record
def native_prefix(game,r,dst=None):
    """Hash/write the exact original resource prefix from the injected file."""
    root=game/STATE;live=game/'data.dts';raw,offset=header(live)
    h=hashlib.sha256()
    with live.open('rb') as f:
        def emit(b):
            h.update(b)
            if dst:dst.write(b)
        def copy(n):
            if n<0:fail('LIVE_PLAN_BOUNDS')
            while n:
                b=f.read(min(n,1024*1024))
                if not b:fail('DTS_PREFIX_TRUNCATED')
                emit(b);n-=len(b)
        if offset==r['offset']:copy(offset)
        else:
            p=json.loads(bounded(root/'native-plan.json',4096),object_pairs_hook=unique)
            if p.get('schema')!=PLAN_SCHEMA or p.get('original')!=r['data_sha256'] or p.get('offset')!=r['offset']:fail('LIVE_PLAN_INVALID')
            s,i,n,c=(p.get(k) for k in ('script_offset','insert_offset','added','script_count'))
            if not all(type(v) is int for v in (s,i,n,c)) or not 168<=s<i<=r['offset']-4 or i<s+4 or not 16<=n<=1024*1024 or not 1<=c<=4096 or offset!=r['offset']+n or s!=168+word(raw,164):fail('LIVE_PLAN_BOUNDS')
            f.seek(168);canonical=bytearray(raw);struct.pack_into('<I',canonical,20,r['offset']-168);emit(canonical)
            copy(s-168)
            count=f.read(4)
            if len(count)!=4 or word(count,0)!=c+1:fail('LIVE_SCRIPT_COUNT')
            emit(struct.pack('<I',c));copy(i-s-4)
            record=f.read(n)
            if hashlib.sha256(record).hexdigest()!=p.get('record_sha256') or record!=wide(NAME)+wide(ADAPTER):fail('LIVE_SCRIPT_CHANGED')
            copy(r['offset']-i)
    if h.hexdigest()!=r['prefix_sha256']:fail('DTS_PREFIX_CHANGED')
    return offset
def ensure_native(game,root,r):
    live=game/'data.dts';raw,offset=header(live)
    # verified_receipt already checked the current/original archive hashes.
    if offset!=r['offset']:return
    script_offset=168+word(raw,164)
    if not 168<=script_offset<offset or offset-script_offset>MAX_SCRIPT:fail('LIVE_SCRIPT_OFFSET')
    with live.open('rb') as f:
        f.seek(script_offset);section=f.read(offset-script_offset)
    count,insert,record=script_plan(raw,section,offset)
    if offset+len(record)>0xffffffff:fail('LIVE_PLAN_BOUNDS')
    closed(r['original'])
    previous=read_state(root,live)
    plan={'schema':PLAN_SCHEMA,'original':r['data_sha256'],'offset':offset,'script_offset':script_offset,
          'insert_offset':insert,'added':len(record),'script_count':count,'record_sha256':hashlib.sha256(record).hexdigest()}
    with tempfile.TemporaryDirectory(prefix='.srpg-live-',dir=root) as d:
        staged=Path(d)/'data.dts'
        with live.open('rb') as f,staged.open('xb') as out:
            def copy(n):
                while n:
                    b=f.read(min(n,1024*1024))
                    if not b:fail('DTS_PREFIX_TRUNCATED')
                    out.write(b);n-=len(b)
            h=bytearray(f.read(168));struct.pack_into('<I',h,20,offset+len(record)-168);out.write(h)
            copy(script_offset-168);f.read(4);out.write(struct.pack('<I',count+1))
            copy(insert-script_offset-4);out.write(record)
            copy(live.stat().st_size-insert);out.flush();os.fsync(out.fileno())
        if header(staged)[1]!=offset+len(record):fail('LIVE_PLAN_BOUNDS')
        # Prove byte-for-byte reconstruction before publication, including
        # the unchanged project tail and all original scripts/materials.
        actual=hashlib.sha256()
        with staged.open('rb') as f:
            h=bytearray(f.read(168));struct.pack_into('<I',h,20,offset-168);actual.update(h)
            def add(n):
                while n:
                    b=f.read(min(n,1024*1024))
                    if not b:fail('LIVE_REVERSE')
                    actual.update(b);n-=len(b)
            add(script_offset-168);f.read(4);actual.update(struct.pack('<I',count))
            add(insert-script_offset-4);f.seek(len(record),1);add(staged.stat().st_size-f.tell())
        if actual.hexdigest()!=previous['current']:fail('LIVE_REVERSE')
        write_json(root/'native-plan.json',plan)
        publish_archive(root,live,staged,r['original'],previous.get('applied_fields',0),previous.get('published',0))
    native_prefix(game,r)
def legacy_dirs(root):
    return sorted(root.parent.glob('SRPG-RA[0-9][0-9]-respaldo*'),key=lambda d:d.stat().st_mtime,reverse=True)[:20]
def marker_ok(root,r):
    expected={'schema':'srpg-initial-scan-v1','game':r['data_sha256'],'policy':POLICY}
    for path in (root,*legacy_dirs(root)):
        try:
            if path!=root:
                receipt=json.loads(bounded(path/'inplace.json',1024*1024),object_pairs_hook=unique)
                if receipt.get('data_sha256')!=r['data_sha256'] or receipt.get('original_sha256')!=r.get('original_sha256'):continue
            m=json.loads(bounded(path/'initial-scan.json',4096),object_pairs_hook=unique)
            if m==expected:
                if path!=root:write_json(root/'initial-scan.json',expected)
                return True
        except (OSError,ValueError,SrpgError):continue
    return False
def parse_request(raw,nonce,last):
    if len(raw)>128*1024 or not raw.endswith(b'\n'):return None
    try:
        rows=raw.decode('ascii').splitlines();h=rows[0].split('\t')
        if len(h)!=45 or h[0]!='SRPG_LIVE_REQUEST3' or h[1]!=nonce:return None
        seq,n=map(int,h[2:4])
        if not last<seq<=1000000000 or not 0<=n<=8 or len(rows)!=n+1 or h[8] not in ('none','done','skip'):return None
        counters=list(map(int,h[4:8]+h[9:45]))
        if len(counters)!=len(TELEMETRY) or not all(0<=x<=1000000000 for x in counters):return None
        if counters[-13]>3 or counters[-12]>65536:return None
        texts=[unquote(x,encoding='utf-8',errors='strict') for x in rows[1:]]
        if any(not t or len(t.encode('utf-16le'))//2>4800 or '\0' in t for t in texts):return None
        return seq,texts,dict(zip(TELEMETRY,counters)),h[8]
    except (ValueError,UnicodeError,IndexError):return None

def reply_frame(nonce,revision,results):
    """Source-keyed ASCII UTF16 frames; explicit END and no empty rows.
    Limit normal pages to 32 KiB, allowing one bounded longer dialogue.
    """
    rows=[];included=[];size=128;seen=set()
    for source,out in results:
        if len(rows)>=PREFETCH_ROWS:break
        if source in seen or not isinstance(source,str) or not isinstance(out,str):continue
        try:
            a=source.encode('utf-16be').hex();b=out.encode('utf-16be').hex() or '-'
        except UnicodeError:continue
        if not a or len(a)>19200 or len(b)>48000:continue
        row=(a+'\t'+b+'\n').encode('ascii')
        if size+len(row)>MAX_REPLY:continue
        if rows and size+len(row)>32*1024:continue
        rows.append(row);included.append(source);seen.add(source);size+=len(row)
    if not rows:return None,()
    raw=('SRPG_LIVE_REPLY3\t%s\t%d\t%d\n'%(nonce,revision,len(rows))).encode()+b''.join(rows)+b'END\n'
    return raw,tuple(included)

class ReplyPump:
    """One immutable frame in flight, retried until native receipt ACK.
    No overwrite of an unacknowledged response and no request-index race.
    Ready visible strings have priority, then warm/translated prefetch.
    """
    def __init__(self,nonce):
        self.nonce=nonce;self.revision=0;self.acked=0;self.sent=None;self.last_send=0
        self.delivered={};self.cursor=0;self.published=0;self.retries=0
    def acknowledge(self,revision):
        if self.sent is not None and revision==self.revision:
            _,rows=self.sent;self.delivered.update(rows)
            self.acked=revision;self.sent=None
    def publish(self,work,latest,path,clock):
        if self.sent is not None:
            if clock-self.last_send>=1.5:
                atomic(path,self.sent[0]);self.last_send=clock;self.retries+=1
            return
        with work.lock:
            while self.cursor<len(work.delivery):
                s=work.delivery[self.cursor]
                if self.delivered.get(s)!=work.cache.get(s):break
                self.cursor+=1
            rows=[]
            for s in dict.fromkeys(latest):
                source=work.resolve(s)
                if source in work.cache:
                    out=canonical(work.cache[source])
                    if self.delivered.get(s)!=out:rows.append((s,out))
            # A small lookahead bounds each poll even with 50,000 entries.
            for s in work.delivery[self.cursor:self.cursor+96]:
                if s in work.cache and work.cache[s] and self.delivered.get(s)!=work.cache[s]:rows.append((s,work.cache[s]))
        raw,included=reply_frame(self.nonce,self.revision+1,rows)
        if not raw:return
        atomic(path,raw)
        self.revision+=1;self.published+=1
        # ACK the actual values in this immutable frame, not a source-only
        # terminal flag. A later verified page can replace an empty result.
        sent_rows={}
        for s,out in rows:
            if s in included and s not in sent_rows:sent_rows[s]=out
        self.sent=(raw,sent_rows);self.last_send=clock

def foreground_f10(pid):
    if os.name!='nt':return False
    import ctypes as c
    from ctypes import wintypes as w
    u=c.WinDLL('user32',use_last_error=True);u.GetForegroundWindow.restype=w.HWND
    u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
    u.GetAsyncKeyState.argtypes=[c.c_int];u.GetAsyncKeyState.restype=c.c_short
    owner=w.DWORD();hwnd=u.GetForegroundWindow()
    if not hwnd:return False
    u.GetWindowThreadProcessId(hwnd,c.byref(owner))
    # Only the designated F10 key and only while the owned game has focus.
    return owner.value==pid and bool(u.GetAsyncKeyState(0x79)&0x8000)
def import_legacy_memory(root,mem,r):
    # Read only exact owned legacy memory; do not execute the older worker.
    for d in legacy_dirs(root):
        try:
            receipt=json.loads(bounded(d/'inplace.json',1024*1024),object_pairs_hook=unique)
            if receipt.get('data_sha256')!=r['data_sha256'] or receipt.get('original_sha256')!=r['original_sha256']:continue
            path=ordinary(d/'memory.sqlite3')
            if path.stat().st_size>64*1024*1024:continue
            with contextlib.closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
                rows=db.execute('SELECT language,source,output FROM srpg_translation WHERE game=? AND policy=? LIMIT 50000',(mem.game,POLICY))
                batch=[]
                for la,source,out in rows:
                    if valid_pair(source,out) and lang(source)==la and not valid_pair(source,mem.get(la,source)):
                        batch.append((la,source,out))
                        if len(batch)>=128:mem.put_many(batch);batch=[]
                if batch:mem.put_many(batch)
        except (OSError,ValueError,sqlite3.Error,SrpgError):continue
def typed_entries(values,entries):
    result={}
    for value in values.values():
        for _,s in locations(value):
            out=display_term(s) or entries.get(s)
            if valid_pair(s,out):result[s]=out
    return result

def persist_memory(game,root,r,values,counts,initial=False):
    """Publish durable warm pages independently of native archive encoding.
    Keep a verified typed snapshot for the next launch, only while closed.
    A failed serializer never discards the reusable warm pages.
    """
    from srpg_inplace_runtime import build_snapshot
    mem=None;entries={}
    try:
        mem=NativeMemory(root,r['original_sha256']+':'+r['data_sha256'])
        if initial:
            import_legacy_memory(root,mem,r)
            sources=recovery_sources(values)
            counts['recovery_rows']=import_recovery(game,mem,r,values,sources)
            vault=local_recovery_path(r)
            counts['local_recovered']=import_recovery(game,mem,r,values,sources,path=vault) if vault else 0
        entries=memory_entries(mem)
        counts['derived_pages']=seed_pages(mem,entries,set(page_inventory(values)[0]))
        entries=memory_entries(mem)
        counts['recovery_saved']=export_recovery(game,r,values,entries)
        vault=local_recovery_path(r,create=True)
        counts['local_saved']=export_recovery(game,r,values,entries,path=vault) if vault else 0
        current_folder,old_count=index_folder(root,r)
        if initial or current_folder=='-' or counts.get('ready',0)>0:
            _,n=publish_index(root,r,entries)
        else:n=old_count
        counts['warm_index_rows']=n
    except Exception:
        counts['warm_index_failed']=1
    finally:
        if mem:mem.close()
    typed=typed_entries(values,entries)
    try:
        current=read_state(root,game/'data.dts')
        counts['published']=current.get('published',0);counts['applied_fields']=current.get('applied_fields',0)
        if typed and (initial or len(typed)>counts['published'] or not counts['applied_fields']):
            if build_snapshot(game,root,r,values,typed,counts):
                counts['static_snapshot']=1
        counts['warm_seed_fields']=counts.get('applied_fields',0)
        counts['warm_seed_texts']=counts.get('published',0)
    except Exception:
        counts['static_snapshot_failed']=1
    return counts

def seed_verified_memory(game,root,r,values):
    counts=persist_memory(game,root,r,values,{},True)
    write_json(root/'inplace-status.json',{'schema':SCHEMA,'phase':'prepared','counts':counts,'error':'SRPG_WARM_INDEX_NOT_APPLIED' if counts.get('warm_index_failed') else 'SRPG_WARM_SEED_NOT_APPLIED' if counts.get('static_snapshot_failed') else None,'runtime_certified':False,'mode':'verified_warm_seed'})

def event_neighbors(values):
    # Consecutive typed messages/choices within the same event page.
    # No guesses about chapter numbers or a particular game title.
    groups={}
    for name,value in values.items():
        for path,source in locations(value):
            if len(path)>=3 and path[-2]=='data':
                groups.setdefault((name,path[:-3]),[]).append(source)
    result={}
    ambiguous=set()
    for group in groups.values():
        for i,s in enumerate(group):
            if s not in result and len(result)>=50000:break
            following=tuple(dict.fromkeys(group[i+1:i+13]))
            if s in result and result[s]!=following:ambiguous.add(s)
            elif s not in result:result[s]=following
    return {s:v for s,v in result.items() if s not in ambiguous}

class LiveWork:
    def __init__(self,root,r,values,factory,quality):
        self.root=root;self.r=r;self.values=values;self.factory=factory;self.quality=quality
        self.lock=threading.RLock();self.stop=threading.Event();self.wake=threading.Event()
        self.cache={};self.delivery=[];self.outputs=set();self.neighbors={};self.hinted=set();self.alias={};self.visible_queue=collections.deque();self.visible_set=set();self.last_context=None;self.last_focus=None;self.reverse_outputs={};self.page_neighbors={};self.page_parents={};self.page_keys=set();self.pending={};self.background=collections.deque();self.urgent=collections.deque();self.urgent_set=set()
        self.counts={k:0 for k in ('candidates','ready','memory','glossary','rejected','opus_calls','opus_call_errors','service_deferred','quality_errors','unsupported_text','captured','applied','hud','hooks','scan_complete','initial_complete','pending')}
        self.version=0;self.scan=False;self.error=None
    def add(self,text,urgent=False):
        la=lang(text)
        with self.lock:
            if text in self.cache:return
            if not la or text in self.outputs:
                # A terminal identity response releases the native queue slot
                # without ever sending an already translated output to OPUS.
                if urgent and len(self.cache)+len(self.pending)<50000:self.put(text,'')
                return
            if text in self.pending:
                if urgent and text not in self.urgent_set:
                    self.urgent.append(text);self.urgent_set.add(text)
            elif len(self.cache)+len(self.pending)<50000:
                self.pending[text]=la
                if urgent:self.urgent.append(text);self.urgent_set.add(text)
                else:self.background.append(text)
            self.wake.set()
    def resolve(self,text):
        k=canonical(text)
        if k in self.alias:return self.alias[k]
        if k in self.reverse_outputs and self.reverse_outputs[k]:return self.reverse_outputs[k]
        return text
    def visible(self,text,focus=False):
        with self.lock:text=self.resolve(text)
        self.add(text,True)
        with self.lock:
            if focus and self.last_focus!=text:
                self.last_focus=text
                if text in self.pending:
                    if text in self.visible_set:
                        with contextlib.suppress(ValueError):self.visible_queue.remove(text)
                    self.visible_queue.appendleft(text);self.visible_set.add(text)
            elif text in self.pending and text not in self.visible_set:
                self.visible_queue.append(text);self.visible_set.add(text)
            if text in self.hinted or len(self.hinted)>=50000:return
            self.hinted.add(text);following=self.neighbors.get(text,())+self.page_neighbors.get(text,())
            parent=self.page_parents.get(text)
            if parent and parent!=text:following+=self.neighbors.get(parent,())[:3]
        self.promote_pages(text)
        for source in dict.fromkeys(following):
            self.add(source,True)
            self.promote_pages(source,1)
    def promote_pages(self,text,limit=3):
        for s in message_pages(text)[:limit]:
            if s!=canonical(text) and s in self.page_keys:self.add(s,True)
    def context(self,scene,map_hint):
        if not scene and not map_hint:return
        with self.lock:
            if self.last_context==(scene,map_hint):return
            self.last_context=(scene,map_hint)
        for source in scene_sources(self.values,scene,map_hint):
            self.promote_pages(source,2)
            self.add(source,True)

    def put(self,s,out):
        previous=self.cache.get(s)
        self.cache[s]=out or ''
        if out:
            self.outputs.add(out)
            normalized=canonical(out)
            if normalized not in self.reverse_outputs:self.reverse_outputs[normalized]=s
            elif self.reverse_outputs[normalized]!=s:self.reverse_outputs[normalized]=None
            if previous!=out:self.delivery.append(s)
        self.pending.pop(s,None);self.version+=1
    def run(self):
        mem=None
        try:
            mem=NativeMemory(self.root,self.r['original_sha256']+':'+self.r['data_sha256'])
            import_legacy_memory(self.root,mem,self.r)
            texts=ordered_sources(self.values)
            pages,parents=page_inventory(self.values);allowed=set(texts)|set(pages)
            game=self.root.parent.parent
            imported=import_recovery(game,mem,self.r,self.values,allowed)
            vault=local_recovery_path(self.r)
            local=import_recovery(game,mem,self.r,self.values,allowed,path=vault) if vault else 0
            derived=seed_pages(mem,memory_entries(mem),set(pages))
            with self.lock:self.counts['recovery_rows']=imported;self.counts['local_recovered']=local;self.counts['derived_pages']=derived
            with self.lock:
                self.neighbors=event_neighbors(self.values);self.alias=aliases(texts)
                self.page_neighbors=pages;self.page_parents=parents;self.page_keys=set(pages)
                self.counts['page_candidates']=len(pages)
            # Keep original early choice ordering, but queue safe page
            # pieces alongside the first 256 missing full messages. This
            # avoids starving the first playable event behind long parents.
            for rank,s in enumerate(texts):
                if self.stop.is_set():return
                la=lang(s);out=display_term(s)
                kind='glossary' if out else 'memory'
                if not out:out=mem.get(la,s)
                if valid_pair(s,out):
                    with self.lock:self.put(s,out);self.counts[kind]+=1
                else:
                    if rank<256:
                        for page in message_pages(s)[:2]:
                            if page!=canonical(s) and page in pages:self.add(page)
                    self.add(s)
            # Recover exact independent pages already accepted in earlier
            # sessions. Do not queue all speculative page variants.
            for s in pages:
                if self.stop.is_set():return
                la=lang(s);out=mem.get(la,s)
                if valid_pair(s,out):
                    with self.lock:
                        if s not in self.cache:self.put(s,out);self.counts['page_memory']=self.counts.get('page_memory',0)+1
            with self.lock:self.counts['candidates']=len(texts);self.scan=True;self.counts['scan_complete']=1
            model=None
            while not self.stop.is_set():
                with self.lock:
                    batch=[]
                    while len(batch)<6 and (self.visible_queue or self.urgent or self.background):
                        q=self.visible_queue if self.visible_queue else self.urgent if self.urgent else self.background;s=q.popleft()
                        self.visible_set.discard(s);self.urgent_set.discard(s)
                        la=self.pending.get(s)
                        if la and all(v!=s for _,v in batch):batch.append((la,s))
                    self.wake.clear()
                if not batch:self.wake.wait(.25);continue
                warm=[];cold=[]
                for la,s in batch:
                    with self.lock:already_spanish=s in self.outputs or canonical(s) in self.reverse_outputs and canonical(s) not in self.alias
                    if already_spanish:
                        with self.lock:self.put(s,'')
                        continue
                    out=mem.get(la,s)
                    if valid_pair(s,out):warm.append((la,s,display_term(s) or out))
                    else:cold.append((la,s))
                if cold and model is None:model=self.factory(self.root/'engine')
                stats={};rows=translate_group(model,self.quality,cold,stats) if cold else []
                rows=[(la,s,out) for la,s,out in rows if valid_pair(s,out)]
                mem.put_many(rows)
                # Full-source translations can satisfy a pending page now,
                # not just after the next game close. Only exact safe pairs.
                derived={};ambiguous=set()
                for _,s,out in rows:
                    for page,target in derived_page_pairs(s,out):
                        if page not in self.page_keys or valid_pair(page,mem.get(lang(page),page)):continue
                        if page in derived and derived[page]!=target:ambiguous.add(page)
                        else:derived[page]=target
                extra=[(lang(s),s,t) for s,t in derived.items() if s not in ambiguous]
                if extra:mem.put_many(extra)
                with self.lock:
                    accepted={s:out for _,s,out in rows+warm}
                    for _,s in batch:self.put(s,accepted.get(s))
                    for _,s,t in extra:
                        if not self.cache.get(s):self.put(s,t)
                    self.counts['derived_pages']=self.counts.get('derived_pages',0)+len(extra)
                    self.counts['ready']+=len(rows);self.counts['memory']+=len(warm)
                    self.counts['page_ready']=self.counts.get('page_ready',0)+sum(s in self.page_keys for _,s,_ in rows)
                    self.counts['rejected']+=len(cold)-len(rows)-stats.get('service_deferred',0)
                    for k,n in stats.items():self.counts[k]=self.counts.get(k,0)+n
                    if stats.get('service_deferred',0):
                        self.error='SRPG_LIVE_OPUS_SERVICE_ERROR';return
        except Exception:self.error='SRPG_LIVE_WORKER_FAILED'
        finally:
            if mem:mem.close()
    def snapshot(self):
        with self.lock:return self.version,dict(self.cache),len(self.pending),dict(self.counts),self.scan
    def summary(self,texts=()):
        with self.lock:
            counts=dict(self.counts);counts['pending']=len(self.pending)
            results=[(i,self.cache[s]) for i,s in enumerate(texts) if s in self.cache]
            ready=counts['ready']+counts['memory']+counts['glossary']
            return counts,self.scan,ready,results
def acquire_live_lock(root,original,install_only=False,seconds=90,clock=time.monotonic,sleep=time.sleep,check_closed=closed):
    """Do not start a second worker during the previous close transaction.
    No deletion of stale/foreign locks; no termination of another process.
    A new launch can wait for a closed game's owned save/finalization work."""
    lock=root/'session.lock';deadline=clock()+(0 if install_only else seconds)
    while True:
        check_closed(original)
        try:
            fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError:
            if clock()>=deadline:fail('SESSION_BUSY')
            sleep(.35);continue
        except OSError:fail('SESSION_LOCK_IO')
        os.close(fd);return lock

def run_live(game,engine,factory,quality,install_only=False):
    game=Path(game).absolute();root=game/STATE;ordinary(root,True)
    preliminary=json.loads(bounded(root/'inplace.json',1024*1024),object_pairs_hook=unique)
    from srpg_ra_runtime import safe_base
    if not safe_base(preliminary.get('original')):fail('INPLACE_RECEIPT')
    lock=acquire_live_lock(root,preliminary['original'],install_only)
    work=None;thread=None;child=None;last_report={};error=None
    try:
        root,r,values=verified_receipt(game,Path(engine));closed(r['original'])
        if r.get('launcher_name')!='SRPG IA.exe':fail('LIVE_PROFILE_UNSUPPORTED')
        ensure_native(game,root,r)
        if install_only:
            seed_verified_memory(game,root,r,values)
            return
        live=root/'live'
        if not live.exists():live.mkdir()
        ordinary(live,True)
        atomic(live/'fit-fonts.txt',font_fit_bytes(values))
        nonce=secrets.token_hex(16);initial=marker_ok(root,r);last_seq=0;toggle=0;down=False;last_beat=0
        warm_folder,warm_count=index_folder(root,r)
        last_control=0;last_status=0;last_read=0;latest=[];pump=ReplyPump(nonce)
        work=LiveWork(root,r,values,factory,quality)
        def report(phase,counts):
            nonlocal last_report
            last_report={'schema':SCHEMA,'phase':phase,'counts':counts,'time':int(time.time()),'runtime_certified':False,'gameplay_certified':False,'mode':'native_live_acknowledged_v3','error':work.error if work else error}
            write_json(root/'inplace-status.json',last_report)
        def publish(force=False):
            nonlocal last_control
            clock=time.monotonic()
            pump.publish(work,latest,live/'reply.txt',clock)
            counts,scan,ready,_=work.summary()
            counts.update(reply_published=pump.published,reply_acked=pump.acked,reply_retries=pump.retries,warm_index_rows=warm_count)
            if force or clock-last_control>=.25:
                control=['SRPG_LIVE3',nonce,str(pump.revision),'1' if scan else '0','1' if initial else '0',str(ready),str(counts['pending']),str(counts.get('opus_call_errors',0)),'1' if not work.error else '0',str(toggle),str(int(time.time()*1000)),warm_folder]
                atomic(live/'control.txt',('\t'.join(control)+'\n').encode('ascii'));last_control=clock
            counts['initial_complete']=int(initial)
            return counts
        report('native-starting',publish(True))
        # No translation or full cache serialization delays original startup.
        child=subprocess.Popen([str(game/r['original'])],cwd=game,stdin=subprocess.DEVNULL)
        thread=threading.Thread(target=work.run,daemon=True);thread.start()
        started=time.monotonic()
        while child.poll() is None:
            clock=time.monotonic()
            if clock-last_read>=.12:
                last_read=clock
                try:request=parse_request(bounded(live/'requests.txt',128*1024),nonce,last_seq)
                except (OSError,SrpgError):request=None
                if request:
                    last_seq,latest,telemetry,ack=request;last_beat=clock
                    with work.lock:work.counts.update(telemetry)
                    pump.acknowledge(telemetry['reply_revision'])
                    for i,s in enumerate(latest):work.visible(s,focus=i==0)
                    work.context(telemetry['scene_hint'],telemetry['map_hint'])
                    if ack=='done' and work.scan and not initial:
                        write_json(root/'initial-scan.json',{'schema':'srpg-initial-scan-v1','game':r['data_sha256'],'policy':POLICY});initial=True
            pressed=foreground_f10(child.pid)
            edge=pressed and not down
            if edge:toggle+=1
            down=pressed
            try:counts=publish(edge)
            except OSError:time.sleep(.05);continue
            if clock-last_status>=1:
                phase='native-connected' if last_beat and clock-last_beat<6 else 'native-not-observed' if clock-started>8 else 'native-starting'
                report(phase,counts);last_status=clock
            time.sleep(.05)
        work.stop.set();work.wake.set();thread.join(20)
        _,_,pending,counts,_=work.snapshot();counts['pending']=pending;counts['initial_complete']=int(initial)
        counts.update(reply_published=pump.published,reply_acked=pump.acked,reply_retries=pump.retries)
        if thread.is_alive():fail('WORKER_SHUTDOWN_PENDING')
        # Persist accepted memory even when live rendering succeeded.
        # The game is closed; never rebuild an open archive. Publication is
        # reversible and warm pages survive a typed serializer failure.
        report('native-saving',counts)
        persist_memory(game,root,r,values,counts)
        if not last_beat:work.error=work.error or 'SRPG_NATIVE_LINK_NOT_OBSERVED'
        elif not counts.get('reply_applied',0) and not counts.get('warm_unique',0) and not counts.get('late_unique',0):work.error=work.error or 'SRPG_NATIVE_NO_OPUS_APPLY'
        report('stopped' if last_beat else 'native-not-observed',counts)
    except Exception as e:
        error=str(e) if isinstance(e,SrpgError) and re.fullmatch('SRPG_[A-Z0-9_]{1,90}',str(e)) else 'SRPG_LIVE_SESSION_FAILED'
        if work:work.error=work.error or error
        write_json(root/'inplace-status.json',{'schema':SCHEMA,'phase':'failed','counts':last_report.get('counts',{}),'error':error,'runtime_certified':False})
        raise SrpgError(error) from None
    finally:
        if work:work.stop.set();work.wake.set()
        if thread and thread.is_alive():thread.join(10)
        # Heartbeat expires even on unexpected termination. Never remove
        # session ownership while the original game or model is still running.
        if (not thread or not thread.is_alive()) and (not child or child.poll() is not None):
            with contextlib.suppress(FileNotFoundError):lock.unlink()
