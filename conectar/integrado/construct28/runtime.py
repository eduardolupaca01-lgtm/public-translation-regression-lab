"""Construct 3 native rendering adapter. No game clone. Reversible, verified temporary script patch."""
from pathlib import Path
import ctypes,hashlib,json,os,re,secrets,stat,subprocess,sys,threading,time,unicodedata
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import translate as opus
HERE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
REV='construct3-native-v01'; RECEIPT='.ia-construct-install-v1'
MAX_RUNTIME=64<<20
# Preserve BBCode, replacement tokens and gameplay numbers in addition to the shared OPUS control syntax.
opus.CONTROL=re.compile(r"(\[/?(?:b|i|u|s|color|size|font|tag|offsetx|offsety|opacity|outline|stroke|icon|shadow|img|br|url)(?:=[^\]\r\n]{0,128})?\]|\$\{[^{}\r\n]{1,80}\}|(?<!\w)[+-]?\d+(?:[.,]\d+)*(?:%)?(?!\w)|"+opus.CONTROL.pattern[1:-1]+r")",re.I)
def regular(p):
    try:s=p.lstat();return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def safe_dir(p):
    try:s=p.lstat();return stat.S_ISDIR(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400
    except OSError:return False
def read(p,limit=MAX_RUNTIME):
    if not regular(p) or p.stat().st_size>limit:raise ValueError('IA_CONSTRUCT_ARCHIVO_INVALIDO')
    return p.read_bytes()
def digest(b):return hashlib.sha256(b).hexdigest()
def filehash(p):
    if not regular(p):raise ValueError('IA_CONSTRUCT_ARCHIVO_INVALIDO')
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def atomic(p,b):opus.atomic(p,b)
def jsobj(x):return json.dumps(x,ensure_ascii=True,separators=(',',':'))
def report(side,**d):
    try:atomic(side/'status.json',jsobj(dict(revision=REV,**d)).encode())
    except OSError:pass
def visible(s):
    return isinstance(s,str) and opus.visible(s.strip()) and not re.fullmatch(r'[\w.-]+\.(?:js|json|png|webp|mp3|webm|ogg|exe|dll|mp4|wav|ttf|otf)',s.strip(),re.I) and not s.strip().startswith(('https:','http:','data:')) and not re.fullmatch(r'[\d\W]+',s.strip())
def array_from(source,pattern):
    m=re.search(pattern,source)
    if not m:return []
    start=m.end();last=start;level=0;q=None;esc=False;out=[]
    for i in range(start,len(source)):
        c=source[i]
        if q:
            if esc:esc=False
            elif c=='\\':esc=True
            elif c==q:q=None
        elif c in ('"',"'","`"):q=c
        elif c in '([{':level+=1
        elif c in ')]}':
            if c==']' and level==0:
                if source[last:i].strip():out.append(source[last:i].strip())
                return out
            level-=1
        elif c==',' and level==0:
            out.append(source[last:i].strip());last=i+1
    raise ValueError('IA_CONSTRUCT_ARRAY_INVALIDO')
def probe(app):
    for p in (app,app/'scripts'):
        if not safe_dir(p):raise ValueError('IA_CONSTRUCT_RUTA')
    runtime=read(app/'scripts/c3runtime.js').decode('utf-8-sig')
    html=read(app/'index.html',2<<20).decode('utf-8-sig')
    refs=read(app/'scripts/objRefTable.js',8<<20).decode('utf-8-sig')
    d=json.loads(read(app/'data.json',64<<20))
    if not isinstance(d,dict) or not isinstance(d.get('project'),list) or len(d['project'])<45 or 'scripts/main.js' not in html or 'C3_GetObjectRefTable' not in refs or 'C3_ExpressionFuncs' not in runtime:raise ValueError('IA_CONSTRUCT_NO_VERIFICADO')
    if 'this._rendererText.SetText(this._text)' not in runtime or not re.search(r'</(?:body|html)>',html,re.I):raise ValueError('IA_CONSTRUCT_RENDER_NO_VERIFICADO')
    if runtime.count('this._rendererText.SetText(this._text)')!=1:raise ValueError('IA_CONSTRUCT_RENDER_AMBIGUO')
    return d['project'],runtime,refs,html
def catalog(app,root,prj,rt,tbl):
    refs=array_from(tbl,r'C3_GetObjectRefTable\s*=\s*function\s*\([^)]*\)\s*\{\s*return\s*\[')
    if not refs:refs=array_from(tbl,r'return\s*\[')
    exp=array_from(rt,r'C3_ExpressionFuncs\s*=\s*\[');lits={}
    for i,s in enumerate(exp):
        m=re.fullmatch(r'\(\)\s*=>\s*("(?:[^"\\]|\\.)*")',s,re.S)
        if m:
            try:lits[i]=json.loads(m[1])
            except ValueError:pass
    refs_text={i for i,s in enumerate(refs) if s in ('C3.Plugins.Text','C3.Plugins.Spritefont2')}
    actions={i for i,s in enumerate(refs) if re.fullmatch(r'C3\.Plugins\.(?:Text|Spritefont2)\.Acts\.(?:SetText|AppendText|TypewriterText)',s)}
    objects=prj[3];types={i for i,x in enumerate(objects) if isinstance(x,list) and len(x)>1 and type(x[1]) is int and x[1] in refs_text}
    initial=[];events=[];other=[];stats={'layouts':len(prj[5]),'sheets':len(prj[6]),'textobjects':len(types),'actions':0,'static_actions':0,'dynamic':0,'mods':0}
    def layers(rows):
        for layer in rows:
            if not isinstance(layer,list) or len(layer)<15:continue
            for inst in layer[14] or []:
                if isinstance(inst,list) and len(inst)>5 and type(inst[1]) is int and inst[1] in types and isinstance(inst[5],list) and inst[5] and visible(inst[5][0]):initial.append(inst[5][0].strip())
            if len(layer)>20 and isinstance(layer[20],list):layers(layer[20])
    for layout in prj[5]:
        if isinstance(layout,list) and len(layout)>9 and isinstance(layout[9],list):layers(layout[9])
    def event(x,depth=0):
        if depth>100 or not isinstance(x,list):return
        if len(x) in (8,9) and isinstance(x[6],list) and isinstance(x[7],list):
            for a in x[7]:
                if not isinstance(a,list) or len(a)<7 or type(a[0]) is not int or a[0] not in types or type(a[1]) is not int or a[1] not in actions:continue
                stats['actions']+=1
                try:ex=a[6][0][1]
                except (IndexError,TypeError):stats['dynamic']+=1;continue
                if isinstance(ex,list) and len(ex)==1 and type(ex[0]) is int and ex[0] in lits:
                    stats['static_actions']+=1
                    if visible(lits[ex[0]]):events.append(lits[ex[0]].strip())
                else:stats['dynamic']+=1
            if len(x)==9 and isinstance(x[8],list):
                for y in x[8]:event(y,depth+1)
    for sheet in prj[6]:
        if isinstance(sheet,list) and len(sheet)>1 and isinstance(sheet[1],list):
            for x in sheet[1]:event(x)
    # Only known display-field names; not every JSON string and never rewrite these files.
    fields={'text','title','label','description','tooltip','message','notification','dialogue','dialog','caption','displayname','display_name','help','tutorial','summary','objective','hint','prompt','choice','choices'}
    def walk(x,display=False,depth=0):
        if depth>70 or len(other)>=65000:return
        if isinstance(x,dict):
            for k,v in x.items():walk(v,display or str(k).lower() in fields,depth+1)
        elif isinstance(x,list):
            for v in x:walk(v,display,depth+1)
        elif display and visible(x):other.append(x.strip())
    total=0;seen=set()
    for directory in [app,root/'Mods',root/'mods',root/'Data',root/'data']:
        if not safe_dir(directory):continue
        for base,dirs,files in os.walk(directory,followlinks=False):
            dirs[:]=[x for x in dirs if x.lower() not in ('media','images','audio','fonts','scripts','node_modules','save','saves','ia traductora','.git','cache','userdata') and safe_dir(Path(base)/x)]
            for name in files:
                p=Path(base)/name
                if p==app/'data.json' or p in seen or not name.lower().endswith('.json') or not regular(p):continue
                seen.add(p)
                if p.stat().st_size>20<<20 or total+p.stat().st_size>100<<20:continue
                total+=p.stat().st_size
                try:walk(json.loads(read(p,20<<20).decode('utf-8-sig')));stats['mods']+=1
                except (ValueError,UnicodeError):continue
    unique=lambda xs:list(dict.fromkeys(xs))
    return unique(initial),unique(events),unique(other),stats
def patched(rt,html,cfg):
    marker='__iaConstructV1.text'
    if marker in rt:raise ValueError('IA_CONSTRUCT_YA_PARCHEADO')
    a='this._rendererText.SetText(this._text)'
    if rt.count(a)!=1:raise ValueError('IA_CONSTRUCT_RENDER_NO_VERIFICADO')
    rt=rt.replace(a,'this._rendererText.SetText(globalThis.__iaConstructV1.text(this,this._text,"text"))',1)
    n=1
    a='this._spriteFontText.SetText(t)'
    if rt.count(a)==1:
        rt=rt.replace(a,'this._spriteFontText.SetText(globalThis.__iaConstructV1.text(this,t,"sprite"))',1);n+=1
    a='t.SetBBCodeEnabled(this._enableBBcode),t.SetText(this._text)'
    if rt.count(a)==1:
        rt=rt.replace(a,'t.SetBBCodeEnabled(this._enableBBcode),t.SetText(globalThis.__iaConstructV1.text(this,this._text,"sprite"))',1);n+=1
    a='this._typewriterLength=t.CountGraphemes(t.BBString.StripAnyTags(e))'
    if n>=3 and rt.count(a)==1:
        rt=rt.replace(a,'this._typewriterLength=t.CountGraphemes(t.BBString.StripAnyTags(globalThis.__iaConstructV1.text(this,e,"sprite")))',1)
    # Runtime functions are declared during module load; the adapter is present before any start events.
    rt+='\n;'+(HERE/'adapter.js').read_text('utf-8').replace('__IA_CONFIG__',jsobj(cfg),1)+'\n'
    ui=(HERE/'ui.js').read_text('utf-8').replace('__IA_CONFIG__',jsobj({'endpoint':cfg['endpoint'],'token':cfg['token']}),1)
    # External classic script rather than inline JS, to respect normal CSP.
    tag='<script src="ia-construct-ui.js"></script>'
    html,count=re.subn(r'</body>',lambda m:tag+m[0],html,count=1,flags=re.I)
    if not count:html,count=re.subn(r'</html>',lambda m:tag+m[0],html,count=1,flags=re.I)
    if not count:raise ValueError('IA_CONSTRUCT_HTML')
    return rt.encode(),html.encode(),ui.encode(),n
def lock(side):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True);k.CreateMutexW.restype=w.HANDLE;k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR]
    h=k.CreateMutexW(None,True,'Local\\IAConstruct-'+digest(str(side).lower().encode()))
    if not h or ctypes.get_last_error()==183:
        if h:k.CloseHandle(ctypes.c_void_p(h))
        raise ValueError('IA_CONSTRUCT_YA_ABIERTO')
    return h
def verified_engine(side,pins):
    root=side/'engine'
    if not isinstance(pins,dict) or len(pins)<11 or 'siglus/IATraductoraSiglus.exe' not in pins:raise ValueError('IA_CONSTRUCT_OPUS_PINS')
    for n,h in pins.items():
        if n=='siglus/IATraductoraSiglus.exe':p=root/'IATraductoraSiglus.exe'
        elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(c in n for c in '\\:') and '..' not in n.split('/'):p=root/n
        else:raise ValueError('IA_CONSTRUCT_OPUS_RUTA')
        if filehash(p)!=h:raise ValueError('IA_CONSTRUCT_OPUS_HASH')
    return root/'IATraductoraSiglus.exe'
class Transaction:
    def __init__(self,app,side):
        self.app=app;self.side=side;self.journal=side/'patch-journal.json'
        self.paths=[app/'scripts/c3runtime.js',app/'index.html',app/'ia-construct-ui.js']
    def recover(self):
        if not self.journal.exists():return
        j=json.loads(read(self.journal,65536))
        if j.get('schema')!='construct-patch-v1' or len(j.get('files',[]))!=3:raise ValueError('IA_CONSTRUCT_RECEIPTO_PARCHE')
        # Preflight all files before restoring any; never overwrite edits or game updates.
        for i,(p,row) in enumerate(zip(self.paths,j['files'])):
            if i<2:
                orig=read(self.side/('original-%d.bin'%i))
                if digest(orig)!=row['original'] or filehash(p) not in (row['original'],row['patched']):raise ValueError('IA_CONSTRUCT_RESTAURACION_CONFLICTO')
            elif p.exists() and filehash(p)!=row['patched']:raise ValueError('IA_CONSTRUCT_RESTAURACION_CONFLICTO')
        for i,(p,row) in enumerate(zip(self.paths,j['files'])):
            if i<2 and filehash(p)!=row['original']:atomic(p,read(self.side/('original-%d.bin'%i)))
            elif i==2 and p.exists():p.unlink()
        self.journal.unlink()
    def start(self,payload):
        if self.journal.exists() or os.path.lexists(self.paths[2]):raise ValueError('IA_CONSTRUCT_ARCHIVO_EXISTENTE')
        rows=[]
        for i,p in enumerate(self.paths):
            orig=read(p) if i<2 else b''
            if i<2:atomic(self.side/('original-%d.bin'%i),orig)
            rows.append({'original':digest(orig),'patched':digest(payload[i])})
        atomic(self.journal,jsobj({'schema':'construct-patch-v1','files':rows}).encode())
        try:
            for p,b in zip(self.paths,payload):atomic(p,b)
        except BaseException:self.recover();raise
class Bridge:
    def __init__(self,q,stats,catalog_count):
        self.q=q;self.stats=stats;self.token=secrets.token_urlsafe(24);self.added=set();self.counts={};self.original=False;self.native=False;self.lock=threading.RLock();self.catalog_count=catalog_count;outer=self
        class H(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def headers_ok(self):
                self.send_header('Access-Control-Allow-Origin','*');self.send_header('Access-Control-Allow-Methods','POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type');self.send_header('Access-Control-Allow-Private-Network','true');self.send_header('Cache-Control','no-store')
            def do_OPTIONS(self):self.send_response(204);self.headers_ok();self.end_headers()
            def do_POST(self):
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    if not 1<=n<=512<<10:raise ValueError()
                    j=json.loads(self.rfile.read(n))
                    if j.get('token')!=outer.token:raise ValueError()
                    with outer.lock:
                        if self.path=='/exchange':
                            outer.native=True
                            c=j.get('counts',{})
                            if isinstance(c,dict):outer.counts={k:min(10**9,v) for k,v in c.items() if k in ('rendered','applied','requested','refreshed','spriteFallback','errors') and type(v) is int and v>=0}
                            result=[]
                            for s in j.get('requests',[])[:100]:
                                if not visible(s):continue
                                if s not in outer.added and len(outer.added)<100000:
                                    outer.added.add(s);outer.q.add(s,'visible',high=True,urgent=True)
                                t=outer.q.complete(s)
                                if t!=s:result.append([s,t])
                                elif all(opus.key(x) in outer.q.rejected or outer.q.lookup(x) is not None for x in opus.fragments(s)):result.append([s,s])
                            out={'results':result,'original':outer.original}
                        elif self.path=='/ui':
                            outer.original=j.get('original') is True;out=outer.state()
                        else:raise ValueError()
                    b=jsobj(out).encode();self.send_response(200);self.headers_ok();self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
                except (ValueError,TypeError,AttributeError,OSError):
                    try:self.send_response(400);self.headers_ok();self.end_headers()
                    except OSError:pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),H);self.server.daemon_threads=True
        self.endpoint='http://127.0.0.1:%d'%self.server.server_port;self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def state(self):
        return dict(self.stats,**self.q.count(),**self.counts,native=self.native,catalog=self.catalog_count)
    def close(self):self.server.shutdown();self.server.server_close();self.thread.join(timeout=2)
def verify():
    import psutil
    root=Path(sys.executable).resolve().parent;side=root/'IA Traductora'/'.local'/'CONSTRUCT'
    for p in (root,side.parent.parent,side.parent,side):
        if not safe_dir(p):raise ValueError('IA_CONSTRUCT_RUTA')
    r=json.loads(read(root/RECEIPT,65536));name=r.get('game');app=r.get('app')
    if r.get('schema')!='ia-construct-native-v1' or r.get('revision')!=REV or r.get('launcher_sha256')!=filehash(Path(sys.executable)):raise ValueError('IA_CONSTRUCT_RECIBO')
    if not isinstance(name,str) or Path(name).name!=name or not name.lower().endswith('.exe') or any(c in name for c in '/\\:'):raise ValueError('IA_CONSTRUCT_EXE')
    if app not in ('www','.','resources/app'):raise ValueError('IA_CONSTRUCT_APP')
    exe=root/name;app=root/app
    if filehash(exe)!=r.get('game_sha256'):raise ValueError('IA_CONSTRUCT_ORIGINAL_CAMBIADO')
    if not safe_dir(app) or not safe_dir(app/'scripts'):raise ValueError('IA_CONSTRUCT_RUTA')
    for p in psutil.process_iter(['exe']):
        try:
            if p.info['exe'] and Path(p.info['exe']).resolve()==exe.resolve():raise ValueError('CIERRA_EL_JUEGO_PRIMERO')
        except (psutil.NoSuchProcess,psutil.AccessDenied,OSError):pass
    return root,exe,side,app,r
def main():
    if '--self-test' in sys.argv:return 0 if (HERE/'adapter.js').is_file() and (HERE/'ui.js').is_file() else 1
    root,exe,side,app,r=verify();h=lock(side);q=None;bridge=None;game=None;tx=Transaction(app,side)
    try:
        tx.recover()
        for n,k in [('data.json','data_sha256'),('scripts/c3runtime.js','runtime_sha256'),('index.html','html_sha256'),('scripts/objRefTable.js','refs_sha256')]:
            if filehash(app/n)!=r.get(k):raise ValueError('IA_CONSTRUCT_REINSTALAR')
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        if ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000:subprocess.Popen([str(exe)],cwd=root);return 0
        prj,rt,tbl,html=probe(app);initial,events,other,stats=catalog(app,root,prj,rt,tbl)
        rows=list(dict.fromkeys(initial+events+other))
        q=opus.Work(side,verified_engine(side,r['opus']))
        for i,s in enumerate(rows):q.add(s,'catalogo',high=i<100)
        q.start();report(side,state='PREPARANDO',**stats,catalog=len(rows))
        first=side/'first-launch-v1.json'
        if not first.exists():
            end=time.monotonic()+15
            while time.monotonic()<end:
                if q.state.startswith('worker-error'):break
                time.sleep(.2)
        seed={}
        for s in rows[:60000]:
            t=q.complete(s)
            if t!=s and len(seed)<12000:seed[s]=t
        bridge=Bridge(q,stats,len(rows))
        newrt,newhtml,newui,hooks=patched(rt,html,dict(endpoint=bridge.endpoint,token=bridge.token,seed=seed))
        tx.start((newrt,newhtml,newui))
        game=subprocess.Popen([str(exe)],cwd=root)
        if not first.exists():atomic(first,jsobj({'schema':1,'time':int(time.time())}).encode())
        while game.poll() is None:
            report(side,state='EN_JUEGO',hooks=hooks,**bridge.state());time.sleep(.7)
        report(side,state='CERRADO',hooks=hooks,**bridge.state())
    finally:
        recovery_error=None
        try:
            if game is None or game.poll() is not None:tx.recover()
        except Exception as e:recovery_error=e
        if bridge:bridge.close()
        if q:
            owned=[]
            try:
                import psutil
                if q.proc:owned=psutil.Process(q.proc.pid).children(recursive=True)
            except Exception:pass
            q.close()
            for child in owned:
                try:
                    if child.is_running():child.terminate()
                except Exception:pass
            try:
                _,alive=psutil.wait_procs(owned,timeout=2)
                for child in alive:child.kill()
            except Exception:pass
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(h));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(h))
        if recovery_error:raise recovery_error
    return 0
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        if os.name=='nt':ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | CONSTRUCT',0x10)
        sys.exit(1)
