"""KAG's documented -ovr/onScenarioLoad extension, with local bounded IPC.
No EXE, XP3, original KS/TJS, or signature is rewritten. Model output is data only.
"""
import collections,hashlib,json,os,re,time,threading,uuid
from pathlib import Path
from kag import decode,parse,valid_target,is_scene,candidate,encode
from xp3 import index,script
from resources import safe,inside_regular,write

MAX_SCENE=12<<20
ID=re.compile(r'[0-9a-f]{64}\Z')
SC=re.compile(r'sc[0-9]{1,12}\.src\Z')
REQ=re.compile(r'([0-9a-f]{64})\.rq\Z')
ALLOWED={
 '-debugwin':{'no','yes'},'-dbstyle':{'auto','dib','ddraw','gdi'},
 '-waitvsync':{'yes','no'},'-wsmute':{'never','minimize','deactivate'},
}
def required_flags(text):
    # Only literal, allowlisted system options in an actual startup self-relaunch
    # pattern. Never evaluate the original script or copy arbitrary arguments.
    if not all(x in text for x in ('function set_cmdline_opts','System.getArgument','System.shellExecute','System.exeName','System.exit')):return []
    m=re.findall(r'(?m)^\s*set_cmdline_opts\(\s*\[(.*?)\]\s*\)\s*;',text,re.S)
    if len(m)!=1:return []
    xs=re.findall(r'"(-[a-z]+=[a-z]+)"',m[0])
    if not xs or re.sub(r'"-[a-z]+=[a-z]+"|[\s,]','',m[0]):return []
    return xs if len({x.split('=')[0] for x in xs})==len(xs) and all(v in ALLOWED.get(k,set()) for k,v in (x.split('=') for x in xs)) else []

def profile(root):
    """Read startup and initialize only, preserving unsigned-readable limits."""
    root=Path(root);files={};signed=any(p.is_file() and p.suffix.lower()=='.sig' for p in root.iterdir())
    for d in (root,root/'data',root/'system',root/'data'/'system'):
        if not d.is_dir() or not safe(d):continue
        for n in ('startup.tjs','Initialize.tjs','Conductor.tjs','MainWindow.tjs'):
            p=d/n
            if inside_regular(p,root) and p.stat().st_size<MAX_SCENE:files.setdefault(n.casefold(),decode(p.read_bytes()) or '')
    # An ordinary readable data.xp3 may expose standard startup; don't try
    # unknown flags, failed checksums, custom archive protection, or signatures.
    if not signed:
        for p in sorted(root.iterdir(),key=lambda p:(p.name.casefold()!='data.xp3',p.name.casefold())):
            if p.suffix.casefold()!='.xp3' or not inside_regular(p,root):continue
            try:rows,unknown=index(p)
            except (OSError,ValueError,OverflowError):continue
            if unknown:continue
            for row in rows:
                k=Path(row[0].replace('\\','/')).name.casefold()
                if k not in ('startup.tjs','initialize.tjs','conductor.tjs','mainwindow.tjs') or k in files:continue
                try:files[k]=decode(script(p,row)) or ''
                except (ValueError,OSError,OverflowError):pass
            if all(x in files for x in ('startup.tjs','initialize.tjs','conductor.tjs','mainwindow.tjs')):break
    init=files.get('initialize.tjs','');main=files.get('mainwindow.tjs','');cond=files.get('conductor.tjs','')
    supported=all(x in init for x in ("System.getArgument('-ovr')","Scripts.eval(ovr)","global.kag","kag.process")) and 'function onConductorScenarioLoad(' in main and 'tagHandlers' in main and 'owner.onConductorScenarioLoad' in cond and 'case -5:' in cond and 'pendings.insert(0, obj)' in cond
    return {'native_verified':supported and not signed,'signed':signed,'flags':required_flags(files.get('startup.tjs',''))}

def conservative_spans(text):
    # Do not publish text from lines containing embedded scripts, macros or
    # ambiguous unterminated tags. Entire protected blocks remain unchanged.
    spans,_=parse(text)
    excluded=[];block=None;offset=0
    pattern=re.compile(r'^\s*(?:@|\[)\s*(iscript|macro|ignore)\b',re.I)
    ends={'iscript':'endscript','macro':'endmacro','ignore':'endignore'}
    for raw in text.splitlines(keepends=True):
        s=raw.strip();m=pattern.match(raw)
        if block:
            excluded.append((offset,offset+len(raw)))
            if re.fullmatch(r'(?:@'+block+r'|\[\s*'+block+r'\s*\])(?:\s*;.*)?',s,re.I):block=None
        elif m:
            excluded.append((offset,offset+len(raw)))
            if not re.search(r'\[\s*'+ends[m.group(1).lower()]+r'\s*\]',s,re.I):block=ends[m.group(1).lower()]
        elif re.search(r'\[\s*(?:iscript|macro|ignore)\b',raw,re.I):
            excluded.append((offset,offset+len(raw)))
            m=re.search(r'\[\s*(iscript|macro|ignore)\b',raw,re.I)
            if m and not re.search(r'\[\s*'+ends[m.group(1).lower()]+r'\s*\]',raw,re.I):block=ends[m.group(1).lower()]
        offset+=len(raw)
    # O(n) interval scan of the sorted spans.
    i=0;out=[]
    for sp in spans:
        while i<len(excluded) and excluded[i][1]<=sp.start:i+=1
        if i<len(excluded) and excluded[i][0]<sp.end:continue
        if not candidate(sp.text,sp.choice) or '\t' in sp.text:continue
        out.append(sp)
    return out

def transformed(text):
    spans=conservative_spans(text);parts=[];last=0;mapping={};choices=0
    for sp in spans:
        # Only fixed hex IDs are interpolated into KAG/TJS syntax. Text
        # itself is never code, and original command/tag fragments are copied.
        k=hashlib.sha256(sp.text.encode('utf8')).hexdigest()
        parts.append(text[last:sp.start])
        parts.append('[ia24wait key='+k+'][emb exp="global.IA24Text(\''+k+'\','+str(int(sp.choice))+')"]')
        mapping[k]=sp.text;choices+=sp.choice;last=sp.end
    parts.append(text[last:])
    return ''.join(parts),mapping,choices

class Session:
    def __init__(self,side,live,template=None,wait_enabled=True):
        self.side=Path(side);self.live=live;self.nonce=uuid.uuid4().hex
        top=side/'native-v3';top.mkdir(exist_ok=True)
        if not safe(top):raise ValueError('NATIVE_SIDE')
        self.path=top/self.nonce;self.path.mkdir()
        self.relative='IA Traductora/.local/KIRIKIRI/native-v3/'+self.nonce+'/'
        for n in ('scenes','requests','answers'):(self.path/n).mkdir()
        src=Path(template or Path(__file__).with_name('bridge.tjs'))
        if not src.is_file():
            import sys
            src=Path(getattr(sys,'_MEIPASS',''))/'bridge.tjs'
        code=src.read_text('utf8').replace('__IA_SESSION_PATH__',self.relative).replace('__IA_WAIT_ENABLED__','true' if wait_enabled else 'false')
        write(self.path/'bridge.tjs',encode(code))
        guard='try { Scripts.execStorage(System.exePath + "'+self.relative+'bridge.tjs"); } catch(e) { try { ["bridge-error"].save(System.exePath + "'+self.relative+'bridge.err"); } catch(e2) {} }'
        write(self.path/'guard.tjs',encode(guard))
        self.known={};self.seen=set();self.pending={};self.response_count=0;self.scene_count=0;self.choices=0;self.rejected=0;self.errors=0;self.stop=threading.Event();self.stats={}
    def argument(self):return "-ovr=Scripts.execStorage(System.exePath+'"+self.relative+"guard.tjs')"
    def start(self):
        self.thread=threading.Thread(target=self.loop,daemon=True,name='KAG-native-IPC');self.thread.start()
    def read_input(self,p,limit=MAX_SCENE):
        if not inside_regular(p,self.path) or p.stat().st_size>limit:raise ValueError('NATIVE_INPUT')
        data=p.read_bytes();t=decode(data)
        if t is None:raise ValueError('NATIVE_ENCODING')
        return t
    def scene(self,p):
        t=self.read_input(p)
        # Array.save input first line is engine storage name. Exclude internal
        # and non-KAG files even if a game asks for them.
        n,sep,body=t.partition('\n');n=n.rstrip('\r')
        if not sep or not is_scene(n) or len(n)>512 or '\x00' in n:raise ValueError('NATIVE_SCENE_NAME')
        new,mapping,choices=transformed(body)
        self.known.update(mapping)
        # Source is validated locally and is not executed as TJS.
        map_data='\r\n'.join(x for k,v in mapping.items() for x in (k,v))
        write(p.with_suffix('.map'),encode(map_data))
        write(p.with_suffix('.ks'),encode(new))
        self.scene_count+=1;self.choices+=choices
        # Only closely-following lines: no giant ahead-of-player queue.
        first=list(mapping.items())[:36]
        for k,v in reversed(first):
            self.live.add(v,'kag-prefetch',high=True,urgent=True);self.pending.setdefault(k,(v,False,time.monotonic()))
        self.seen.add(p.name)
        # Do not retain the complete source/translated scene after TJS has read
        # it; normal cleanup at close removes the private IPC session.
    def requests(self):
        for p in list((self.path/'requests').glob('*.rq'))[:256]:
            m=REQ.fullmatch(p.name)
            if not m or not inside_regular(p,self.path):continue
            k=m.group(1);v=self.known.get(k)
            if v:
                self.live.add(v,'kag-visible',high=True,urgent=True,force=True)
                self.pending[k]=(v,True,time.monotonic())
            try:p.unlink()
            except OSError:pass
    def answers(self):
        for k,(src,urgent,started) in list(self.pending.items()):
            value=self.live.lookup(src)
            if valid_target(src,value):
                write(self.path/'answers'/(k+'.txt'),encode(value))
                self.response_count+=1;self.pending.pop(k,None)
            elif time.monotonic()-started>30:
                self.pending.pop(k,None)
    def step(self):
        # Scene requests are small scripts written by engine; inputs have a
        # separate ready marker so no partial read can become a scenario.
        for p in list((self.path/'scenes').glob('sc*.src'))[:512]:
            if p.name in self.seen or not SC.fullmatch(p.name) or not p.with_suffix('.ready').is_file():continue
            try:self.scene(p)
            except (OSError,ValueError,UnicodeError):self.errors+=1;self.seen.add(p.name)
        self.requests();self.answers()
        state=self.path/'state.txt'
        if state.is_file():
            try:
                vals=self.read_input(state,256).splitlines()
                if len(vals)==6 and all(x.isdigit() for x in vals):self.stats=dict(zip(('scenes','transformed','applied','choices','fallback','errors'),map(int,vals)))
            except (OSError,ValueError):pass
    def loop(self):
        while not self.stop.is_set():
            try:self.step()
            except (OSError,ValueError):self.errors+=1
            self.stop.wait(.04 if self.pending else .08)
    def diagnostics(self):
        return {'handshake':(self.path/'bridge.ok').is_file(),'bridge_error':(self.path/'bridge.err').is_file(),'prepared':self.scene_count,'indexed':len(self.known),'responses':self.response_count,'ipc_errors':self.errors,**self.stats}
    def close(self):
        self.stop.set()
        if hasattr(self,'thread'):self.thread.join(2)
        # Only own ephemeral scene and message files; no saves or old copies.
        import shutil
        if safe(self.path):shutil.rmtree(self.path,ignore_errors=True)
