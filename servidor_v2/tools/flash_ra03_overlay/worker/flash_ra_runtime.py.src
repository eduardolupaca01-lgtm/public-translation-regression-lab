"""Servidor FLASH RA03: authenticated loopback, AVM1/AVM2 adapters, local OPUS.
Only the new Flash entry point uses this module. No changes to other engines.
"""
from __future__ import annotations
import collections,contextlib,hashlib,hmac,json,mimetypes,os,queue,re,secrets,signal,socket,sqlite3,stat,struct,subprocess,sys,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path,PurePosixPath
from urllib.parse import urlsplit,unquote,quote,parse_qs,urlencode
from flash_ra_format import inspect,natural,swf_bytes,rect,MAX_INPUT,container_payload
from flash_ra_static import candidates as static_candidates,private_movie,movie_header,LIMIT as STATIC_LIMIT
SCHEMA='servidor-flash-ra01-v1' # Receipt schema remains readable; RA02 asset set is verified separately.
POLICY='flash-ra01-sentences-v1'
DATA='IA Traductora/Flash'
LAUNCHER='Jugar Flash con IA.exe'
TELEMETRY={'observed','applied','excluded','stale','clipped','fonts','failures','max_capture_ms','fields','walk'}
ASSETS={'.swf','.xml','.json','.txt','.png','.jpg','.jpeg','.gif','.webp','.mp3','.ogg','.wav','.flv','.mp4','.bin','.dat','.css','.fnt'}
class FlashError(RuntimeError):pass

def fail(code):raise FlashError('FLASH_'+code)

def ordinary(p:Path,*,directory=False):
    p=p.absolute()
    for x in (p,*p.parents):
        try:s=x.lstat()
        except OSError:fail('FILE_MISSING')
        if stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:fail('LINK_REFUSED')
        if x==p:
            if directory and not stat.S_ISDIR(s.st_mode):fail('FILE_TYPE')
            if not directory and (not stat.S_ISREG(s.st_mode) or s.st_nlink!=1):fail('FILE_TYPE')
        elif not stat.S_ISDIR(s.st_mode):fail('PATH')
    return p

def sha(p):
    ordinary(p);h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def bounded(p,limit):
    ordinary(p)
    if p.stat().st_size>limit:fail('SIZE_LIMIT')
    with p.open('rb') as f:r=f.read(limit+1)
    if len(r)>limit:fail('SIZE_LIMIT')
    return r

def atomic(p:Path,value):
    ordinary(p.parent,directory=True)
    if p.exists():ordinary(p)
    tmp=p.with_name('.flash-'+secrets.token_hex(8)+'.tmp')
    try:
        with tmp.open('xb') as f:f.write(json.dumps(value,ensure_ascii=True,separators=(',',':')).encode());f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if tmp.exists():tmp.unlink()

def safe_rel(s):
    return isinstance(s,str) and 0<len(s)<240 and not any(x in s for x in ('\\',':','\0')) and not s.startswith('/') and all(x not in ('','.','..') and not x.endswith((' ','.')) for x in s.split('/'))

def verify(game:Path,engine:Path):
    ordinary(game,directory=True);root=game/DATA;ordinary(root,directory=True)
    r=json.loads(bounded(root/'installation.json',256*1024))
    if r.get('schema')!=SCHEMA or r.get('backend') not in ('AVM1','AVM2') or not isinstance(r.get('files'),dict):fail('OWNER_INVALID')
    original=r.get('original','')
    if not safe_rel(original) or '/' in original:fail('ORIGINAL_PATH')
    if sha(game/original)!=r.get('original_sha256'):fail('ORIGINAL_CHANGED')
    required={'engine/IATraductora.exe','runtime/ruffle.exe','adapter.swf','adapter-avm1.swf','runtime/LICENSE.md',LAUNCHER}
    for lang in ('opus_ja_es','opus_en_es'):
        for name in ('model.bin','source.spm','target.spm','config.json','shared_vocabulary.json','source_vocabulary.json','target_vocabulary.json','OPUS_LICENSE.txt'):required.add('engine/models/'+lang+'/'+name)
    if set(r['files'])!=required:fail('DEPLOYMENT_FILES')
    if engine.absolute()!= (root/'engine').absolute():fail('ENGINE_PATH')
    for rel,h in r['files'].items():
        if not safe_rel(rel) or not re.fullmatch('[0-9a-f]{64}',h or ''):fail('OWNER_INVALID')
        p=game/rel if rel==LAUNCHER else root/rel
        if sha(p)!=h:fail('FILE_HASH')
    return root,r

class Memory:
    def __init__(self,root:Path,game_sha:str):
        self.game_sha=game_sha;self.lock=threading.RLock();p=root/'memory.sqlite3'
        for suffix in ('','-wal','-shm'):
            q=Path(str(p)+suffix)
            if q.exists():ordinary(q)
        self.db=sqlite3.connect(p,timeout=5,check_same_thread=False)
        self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS translations (k TEXT PRIMARY KEY, game TEXT, policy TEXT, lang TEXT, source TEXT, output TEXT)');self.db.commit()
    def key(self,lang,s):return hashlib.sha256((self.game_sha+'\0'+POLICY+'\0'+lang+'\0'+s).encode()).hexdigest()
    def get(self,lang,s):
        with self.lock:r=self.db.execute('SELECT output FROM translations WHERE k=? AND game=? AND policy=? AND lang=? AND source=?',(self.key(lang,s),self.game_sha,POLICY,lang,s)).fetchone()
        return r[0] if r else None
    def put(self,lang,s,out):
        with self.lock:self.db.execute('INSERT OR REPLACE INTO translations VALUES (?,?,?,?,?,?)',(self.key(lang,s),self.game_sha,POLICY,lang,s,out));self.db.commit()
    def close(self):
        with self.lock:self.db.close()

def translate_complete(neural,quality,lang,text):
    # Preserve sentence boundaries, whitespace and literal edge controls.
    parts=re.split(r'(?<=[.!?。！？])([ \t\r\n]+)|([\r\n]+)',text)
    output=[]
    for part in parts:
        if not part:continue
        if part.isspace():output.append(part);continue
        left=part[:len(part)-len(part.lstrip())];right=part[len(part.rstrip()):];core=part.strip()
        pieces=[]
        while len(core)>450:
            at=core.rfind(' ',0,450)
            if at<1:fail('TEXT_SEGMENT_LIMIT')
            pieces.append(core[:at]);core=core[at:];spaces=core[:len(core)-len(core.lstrip())];pieces.append(spaces);core=core.lstrip()
        if core:pieces.append(core)
        translated=[]
        for segment in pieces:
            if segment.isspace():translated.append(segment);continue
            prefix='';suffix=''
            while segment and segment[0] in '<([「『':prefix+=segment[0];segment=segment[1:]
            while segment and segment[-1] in '>)]」』':suffix=segment[-1]+suffix;segment=segment[:-1]
            if not segment.strip():translated.append(prefix+segment+suffix);continue
            out=neural.translate(lang,segment)
            if not isinstance(out,str) or not out.strip() or len(out)>12000 or quality(lang,segment,out):fail('TRANSLATION_REJECTED')
            translated.append(prefix+out+suffix)
        output.append(left+''.join(translated)+right)
    result=''.join(output)
    if not result.strip() or len(result)>16000:fail('TRANSLATION_REJECTED')
    return result

class Session:
    def __init__(self,root,receipt,neural_factory,quality):
        self.root=root;self.receipt=receipt;self.quality=quality;self.neural_factory=neural_factory
        self.memory=Memory(root,receipt['original_sha256']);self.lock=threading.RLock();self.stop=threading.Event()
        self.jobs=queue.PriorityQueue(4096);self.order=0;self.queued={};self.complete={};self.visible=set();self.deliveries=[]
        self.status={'phase':'iniciando OPUS local','ready':0,'pending':0,'memory':0,'rejected':0,'prepared':0,'inventory_complete':False,'inventory_partial':True}
        self.telemetry={};self.last_activity=time.monotonic();self.ready=threading.Event()
        self.thread=threading.Thread(target=self.work,name='flash-local-opus',daemon=True);self.thread.start()
    def publish(self,mode,source,out):
        self.complete[(mode,source)]=out
        # Only results requested by visible fields are sent to the renderer.
        if (mode,source) in self.visible:self.deliveries.append({'id':len(self.deliveries)+1,'language':mode,'source':source,'output':out})
    def submit(self,source,mode='auto',visible=False):
        if mode not in ('auto','en','ja') or not isinstance(source,str) or len(source)>4800:fail('REQUEST_INVALID')
        key=(mode,source)
        with self.lock:
            # Background inventory cannot exhaust the slots reserved for visible fields.
            if not visible and (len(self.queued)>=512 or len(self.complete)+len(self.queued)>=10000):return False
            if visible and key not in self.visible and len(self.visible)>=16000:return False
            if key in self.complete:
                if visible and key not in self.visible:
                    self.visible.add(key)
                    self.deliveries.append({'id':len(self.deliveries)+1,'language':mode,'source':source,'output':self.complete[key]})
                return True
            lang=natural(source,mode)
            if not lang:
                if visible:self.visible.add(key)
                self.publish(mode,source,'');return True
            if key in self.queued:
                if visible and self.queued[key][0]!=0:
                    previous=self.queued[key];self.order+=1;self.queued[key]=(0,self.order,lang)
                    try:self.jobs.put_nowait((0,self.order,key,lang))
                    except queue.Full:self.queued[key]=previous;return False
                if visible:self.visible.add(key)
                return True
            mem=self.memory.get(lang,source)
            if mem and not self.quality(lang,source,mem):
                if visible:self.visible.add(key)
                self.status['memory']+=1;self.publish(mode,source,mem);return True
            self.order+=1;priority=0 if visible else 1;self.queued[key]=(priority,self.order,lang)
            try:self.jobs.put_nowait((priority,self.order,key,lang))
            except queue.Full:self.queued.pop(key,None);return False
            if visible:self.visible.add(key)
            self.status['pending']=len(self.queued)
            return True
    def static_lookup(self,source):
        lang=natural(source)
        if not lang:return None
        with self.lock:
            if ('auto',source) in self.complete:return self.complete[('auto',source)]
        out=self.memory.get(lang,source)
        return out if out and not self.quality(lang,source,out) else None
    def work(self):
        try:
            self.neural=self.neural_factory(self.root/'engine');self.ready.set()
            with self.lock:self.status['phase']='conectada'
        except Exception:
            with self.lock:self.status['phase']='FLASH_MODEL_START_FAILED'
            self.ready.set();return
        while not self.stop.is_set():
            try:priority,index,key,lang=self.jobs.get(timeout=.2)
            except queue.Empty:continue
            with self.lock:
                if self.queued.get(key)!=(priority,index,lang):continue
            mode,source=key
            try:
                output=translate_complete(self.neural,self.quality,lang,source)
                self.memory.put(lang,source,output)
                with self.lock:self.status['ready']+=1
            except Exception:
                output=''
                with self.lock:self.status['rejected']+=1
            with self.lock:self.queued.pop(key,None);self.status['pending']=len(self.queued);self.publish(mode,source,output)
    def respond(self,value):
        if not isinstance(value,dict) or value.get('version')!=1 or set(value)-{'version','language','texts','telemetry','after'}:fail('REQUEST_INVALID')
        mode=value.get('language','auto');texts=value.get('texts',[]);after=value.get('after',0)
        if mode not in ('auto','en','ja') or not isinstance(texts,list) or len(texts)>16 or type(after)!=int or after<0:fail('REQUEST_INVALID')
        retry=[s for s in texts if not self.submit(s,mode,True)]
        t=value.get('telemetry',{})
        if not isinstance(t,dict):fail('REQUEST_INVALID')
        clean={k:v for k,v in t.items() if k in TELEMETRY and type(v)==int and 0<=v<=1000000000}
        if type(t.get('game_loaded'))==bool:clean['game_loaded']=t['game_loaded']
        with self.lock:
            self.last_activity=time.monotonic();self.telemetry=clean
            return {'status':dict(self.status),'results':self.deliveries[after:after+64],'retry':retry}
    def report(self):
        with self.lock:return {'schema':SCHEMA,'pid':os.getpid(),'time':int(time.time()),'status':dict(self.status),'presentation':dict(self.telemetry)}
    def close(self):
        self.stop.set();self.thread.join(timeout=5)
        if not self.thread.is_alive():self.memory.close()

def candidates_from_file(p):
    raw=bounded(p,MAX_INPUT)
    if p.suffix.lower()=='.swf':
        payload,_=container_payload(raw)
        if struct.unpack_from('<I',payload,4)[0]>STATIC_LIMIT:return []
        return list(dict.fromkeys(static_candidates(raw)+inspect(raw)['texts']))
    if p.suffix.lower()=='.json':
        value=json.loads(raw.decode('utf-8-sig'));out=[];todo=[(value,0)]
        while todo and len(out)<2000:
            v,depth=todo.pop()
            if depth>20:continue
            if isinstance(v,dict):
                for k,x in v.items():
                    if k.lower() in {'text','dialogue','caption','question','choice','label'} and isinstance(x,str) and natural(x):out.append(x)
                    elif isinstance(x,(list,dict)):todo.append((x,depth+1))
            elif isinstance(v,list):todo.extend((x,depth+1) for x in v[:4000])
        return out
    return []

def prepare(session,game,original):
    seen=set();deadline=time.monotonic()+20;total=0;files=0
    def submit(text):
        if text in seen or len(seen)>=12000:return
        seen.add(text)
        if session.submit(text):
            with session.lock:session.status['prepared']+=1
        else:
            with session.lock:session.status['inventory_deferred']=session.status.get('inventory_deferred',0)+1
    try:
        # A large movie is streamed compressed; never inflate it in parallel
        # solely for speculative inventory. Live capture is independent.
        main=game/original
        if main.stat().st_size<=STATIC_LIMIT:
            raw=bounded(main,STATIC_LIMIT);payload,_=container_payload(raw)
            if struct.unpack_from('<I',payload,4)[0]<=STATIC_LIMIT:
                labels=static_candidates(raw)
                with session.lock:session.status['static_candidates']=len(labels)
                for text in labels:
                    if session.stop.is_set() or time.monotonic()>deadline:return
                    submit(text)
                for text in inspect(raw)['texts']:
                    if session.stop.is_set() or time.monotonic()>deadline:return
                    submit(text)
            else:
                with session.lock:session.status['inventory_large_deferred']=1
        else:
            with session.lock:session.status['inventory_large_deferred']=1
        for folder,dirs,names in os.walk(game,followlinks=False):
            dirs[:]=[x for x in dirs if not x.startswith('.') and x.lower() not in {'ia traductora','saves','save','cache'} and not (Path(folder)/x).is_symlink()]
            if len(Path(folder).relative_to(game).parts)>6:dirs[:]=[];continue
            for name in sorted(names):
                p=Path(folder)/name
                if p==game/original or p.suffix.lower() not in {'.swf','.json'}:continue
                if session.stop.is_set() or time.monotonic()>deadline or files>=256 or total>768*1024*1024 or len(seen)>=12000:return
                try:
                    ordinary(p);size=p.stat().st_size;total+=size;files+=1
                    if size>STATIC_LIMIT:continue
                    for text in candidates_from_file(p):
                        if session.stop.is_set() or time.monotonic()>deadline:return
                        submit(text)
                except (OSError,ValueError,FlashError):continue
    except (OSError,ValueError,FlashError):
        with session.lock:session.status['inventory_error']='FLASH_INVENTORY_PARTIAL'
    finally:
        with session.lock:session.status['inventory_complete']=True

class BridgeServer(ThreadingHTTPServer):
    # Large movie transfers must not block live control requests.
    daemon_threads=True
    block_on_close=False
    allow_reuse_address=False
    def __init__(self,session,game,original,adapter,ticket,port=0):
        self.session=session;self.game=game;self.original=original;self.adapter=adapter;self.ticket=ticket
        self.entry=Path(original).stem+'.swf'
        self.slots=threading.BoundedSemaphore(8)
        self.movie_lock=threading.Lock();self.main=None;self.main_path=game/original
        ordinary(self.main_path);size=self.main_path.stat().st_size
        if not 12<=size<=MAX_INPUT:fail('SIZE_LIMIT')
        # Projector trailer identifies the validated SWF byte span. No executable
        # code is served or executed. Keep the original CWS/ZWS compression.
        with self.main_path.open('rb') as stream:
            magic=stream.read(3);self.main_offset=0;self.main_size=size
            if magic[:2]==b'MZ':
                stream.seek(-8,2);trailer=stream.read(8)
                if trailer[:4]==b'\x56\x34\x12\xfa':
                    self.main_size=struct.unpack_from('<I',trailer,4)[0]
                    if not 12<=self.main_size<=size-72:fail('PROJECTOR_LENGTH')
                    self.main_offset=size-8-self.main_size
                else:
                    self.main,_=container_payload(bounded(self.main_path,MAX_INPUT))
                    self.main_size=len(self.main)
            stream.seek(self.main_offset);prefix=self.main[:65536] if self.main is not None else stream.read(min(65536,self.main_size))
        head=movie_header(prefix)
        self.static_allowed=session.receipt.get('backend')=='AVM1' and struct.unpack_from('<I',head,4)[0]<=STATIC_LIMIT
        if len(adapter)>=12:
            a=swf_bytes(adapter);_,_,pos=rect(a);_,_,moviepos=rect(head)
            a=bytearray(a[:8]+head[8:moviepos+2]+a[pos+2:])
            struct.pack_into('<I',a,4,len(a));self.adapter=bytes(a)
        with session.lock:
            session.status['movie_bytes']=self.main_size
            session.status['movie_uncompressed_bytes']=struct.unpack_from('<I',head,4)[0]
        super().__init__(('127.0.0.1',port),Handler);self.timeout=.5
    def process_request(self,request,address):
        if not self.slots.acquire(False):
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()
    def movie_copy(self):
        if not self.static_allowed:return self.main
        with self.movie_lock:
            if self.main is None:
                with self.main_path.open('rb') as f:
                    f.seek(self.main_offset);raw=f.read(self.main_size)
                try:
                    self.main,count=private_movie(raw,self.session.static_lookup)
                    with self.session.lock:self.session.status['static_replacements']=count
                except (ValueError,OSError,FlashError,struct.error):
                    self.main=raw
                    with self.session.lock:self.session.status['static_copy_failed']=1
            return self.main
    def server_bind(self):
        # Never take over a Windows port already held by another process.
        if os.name=='nt':self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

class Handler(BaseHTTPRequestHandler):
    server_version='ServidorFlash/2'
    def log_message(self,*args):pass
    def setup(self):super().setup();self.connection.settimeout(3)
    def route(self):
        if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}':fail('HOST_DENIED')
        origin=self.headers.get('Origin')
        if origin and origin!=f'http://127.0.0.1:{self.server.server_port}':fail('ORIGIN_DENIED')
        parts=urlsplit(self.path)
        if parts.fragment or len(parts.query)>1024:fail('PATH_DENIED')
        if parts.query and not parts.path.startswith('/'+self.server.ticket+'/game/'):fail('PATH_DENIED')
        p=unquote(parts.path).split('/')
        if len(p)<3 or not hmac.compare_digest(p[1],self.server.ticket):fail('AUTH_DENIED')
        return '/'.join(p[2:])
    def send(self,status,data,kind='application/json'):
        self.headers_for(status,len(data),kind)
        with contextlib.suppress(OSError):self.wfile.write(data)
    def headers_for(self,status,length,kind):
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(length));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
    def send_movie(self):
        movie=self.server.movie_copy()
        if movie is not None:return self.send(200,movie,'application/x-shockwave-flash')
        ordinary(self.server.main_path)
        self.headers_for(200,self.server.main_size,'application/x-shockwave-flash')
        with contextlib.suppress(OSError),self.server.main_path.open('rb') as f:
            f.seek(self.server.main_offset);remaining=self.server.main_size
            while remaining:
                b=f.read(min(1024*1024,remaining))
                if not b:break
                self.wfile.write(b);remaining-=len(b)
    def do_GET(self):
        try:
            path=self.route()
            if path=='adapter.swf':return self.send(200,self.server.adapter,'application/x-shockwave-flash')
            if not path.startswith('game/'):fail('PATH_DENIED')
            rel=path[5:]
            if not safe_rel(rel) or any(x.startswith('.') or x.lower() in {'ia traductora','saves','save'} for x in rel.split('/')):fail('PATH_DENIED')
            if rel==self.server.entry:
                with self.server.session.lock:self.server.session.status['movie_requests']=self.server.session.status.get('movie_requests',0)+1
                return self.send_movie()
            p=self.server.game/rel
            if p.suffix.lower() not in ASSETS:fail('PATH_DENIED')
            raw=bounded(p,64*1024*1024)
            kind='application/x-shockwave-flash' if p.suffix.lower()=='.swf' else mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
            self.send(200,raw,kind)
        except Exception:
            with self.server.session.lock:self.server.session.status['asset_failures']=self.server.session.status.get('asset_failures',0)+1
            with contextlib.suppress(OSError):self.send(404,b'{}')
    def do_POST(self):
        try:
            route=self.route()
            if route not in ('api','api-avm1') or self.headers.get('Transfer-Encoding'):fail('REQUEST_INVALID')
            n=int(self.headers.get('Content-Length','0'))
            if not 1<=n<=128*1024:fail('REQUEST_SIZE')
            raw=self.rfile.read(n)
            if len(raw)!=n:fail('REQUEST_SIZE')
            content_type=self.headers.get('Content-Type','').split(';')[0]
            if route=='api':
                if content_type!='application/json':fail('REQUEST_INVALID')
                value=json.loads(raw)
            else:
                if content_type!='application/x-www-form-urlencoded':fail('REQUEST_INVALID')
                q=parse_qs(raw.decode('utf8','strict'),keep_blank_values=True,max_num_fields=80)
                allowed={'version','language','after','count','game_loaded'}|TELEMETRY|{'t'+str(i) for i in range(16)}
                if set(q)-allowed or any(len(v)!=1 for v in q.values()):fail('REQUEST_INVALID')
                count=int(q.get('count',['0'])[0])
                if not 0<=count<=16:fail('REQUEST_INVALID')
                telemetry={k:int(q[k][0]) for k in TELEMETRY if k in q}
                telemetry['game_loaded']=q.get('game_loaded',['false'])[0]=='true'
                value={'version':int(q.get('version',['0'])[0]),'language':q.get('language',['auto'])[0],
                       'after':int(q.get('after',['0'])[0]),'texts':[q['t'+str(i)][0] for i in range(count)],'telemetry':telemetry}
            reply=self.server.session.respond(value)
            if route=='api':
                self.send(200,json.dumps(reply,ensure_ascii=True,separators=(',',':')).encode())
            else:
                out={k:str(v).lower() if type(v)==bool else str(v) for k,v in reply['status'].items()}
                out['count']=str(len(reply['results']))
                out['retry_count']=str(len(reply['retry']))
                for i,source in enumerate(reply['retry']):out['retry'+str(i)]=source
                for i,row in enumerate(reply['results']):
                    for short,key in [('s','source'),('o','output'),('l','language'),('i','id')]:out[short+str(i)]=row[key]
                self.send(200,urlencode(out).encode('ascii'),'application/x-www-form-urlencoded')
        except Exception:self.send(400,b'{"error":"FLASH_REQUEST_INVALID"}')

def run_flash(game,engine,neural_factory,quality):
    game=Path(game).absolute();root=game/DATA
    if not root.is_dir():fail('NOT_INSTALLED')
    ordinary(root,directory=True)
    # Lock only our own installation. Never terminate a process from a stale PID.
    lockfile=root/'session.lock'
    if lockfile.exists():ordinary(lockfile)
    with lockfile.open('a+b') as lock:
        try:
            if os.name=='nt':
                import msvcrt
                lock.seek(0);lock.write(b'0');lock.flush();lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:fail('SESSION_ALREADY_RUNNING')
        s=None;p=None;server=None;server_thread=None;preparation_thread=None
        try:
            atomic(root/'status.json',{'schema':SCHEMA,'pid':os.getpid(),'time':int(time.time()),'status':{'phase':'verificando instalacion'}})
            root,r=verify(game,engine)
            s=Session(root,r,neural_factory,quality)
            # Ruffle 0.8.0 keys SharedObject by host+path, not TCP port. Keep
            # the private path stable and let the OS pick a fresh exclusive port.
            # This avoids TIME_WAIT conflicts without hijacking another listener.
            connection=root/'local-bridge.json';ticket=secrets.token_hex(32)
            if connection.exists():
                saved=json.loads(bounded(connection,1024));ticket=saved.get('ticket','')
                if not re.fullmatch('[a-f0-9]{64}',ticket):fail('BRIDGE_DESCRIPTOR')
            try:server=BridgeServer(s,game,r['original'],bounded(root/('adapter-avm1.swf' if r['backend']=='AVM1' else 'adapter.swf'),1024*1024),ticket,0)
            except OSError:fail('BRIDGE_BIND_FAILED')
            atomic(connection,{'ticket':ticket,'port':server.server_port})
            server_thread=threading.Thread(target=server.serve_forever,daemon=True);server_thread.start()
            preparation_thread=threading.Thread(target=prepare,args=(s,game,r['original']),daemon=True);preparation_thread.start()
            for d in ('saves','config','cache'):
                (root/d).mkdir(exist_ok=True);ordinary(root/d,directory=True)
            base=f'http://127.0.0.1:{server.server_port}';profile=r['profile']
            args=[str(root/'runtime/ruffle.exe'),'--no-gui','--width',str(int(profile['width'])),'--height',str(int(profile['height'])),
                  '--save-directory',str(root/'saves'),'--config',str(root/'config'),'--cache-directory',str(root/'cache'),
                  '--open-url-mode','deny','--tcp-connections','deny','--filesystem-access-mode','deny',
                  '-Pbase='+base,'-Pticket='+ticket,'-Pentry='+quote(server.entry),'-Pw='+str(profile['width']),'-Ph='+str(profile['height']),'-Pfps='+str(profile['fps']),
                  base+'/'+ticket+'/adapter.swf']
            # Explicit root-only compatibility test: no claim of dynamic translation.
            direct=os.environ.get('IA_FLASH_DIRECT_ROOT')=='1'
            if direct:
                args=[arg for arg in args if not arg.startswith('-P')];args[-1]=base+'/'+ticket+'/game/'+quote(server.entry)
                with s.lock:s.status['compatibility_only']=1
            p=subprocess.Popen(args,cwd=game,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            while p.poll() is None:
                atomic(root/'status.json',s.report());time.sleep(1)
            if p.returncode not in (0,None):
                with s.lock:s.status['phase']='FLASH_PLAYER_EXITED_ERROR'
            else:
                with s.lock:
                    if direct:s.status['phase']='FLASH_DIRECT_ROOT_NO_DYNAMIC_TRANSLATION'
                    elif not s.telemetry.get('game_loaded'):s.status['phase']='FLASH_GAME_NOT_LOADED'
                    else:s.status['phase']='stopped'
            atomic(root/'status.json',s.report())
        except Exception as e:
            code=str(e) if re.fullmatch('FLASH_[A-Z0-9_]{1,80}',str(e)) else 'FLASH_STARTUP_FAILED'
            atomic(root/'status.json',{'schema':SCHEMA,'pid':os.getpid(),'time':int(time.time()),'status':{'phase':code}})
            raise FlashError(code) from None
        finally:
            if server:
                if server_thread and server_thread.is_alive():server.shutdown()
                server.server_close()
            if s:s.stop.set()
            if preparation_thread:preparation_thread.join(timeout=5)
            if s:s.close()
            if p is not None and p.poll() is None:
                p.terminate()
                try:p.wait(timeout=5)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
