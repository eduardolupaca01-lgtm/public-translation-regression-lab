"""KAG's documented -ovr/onScenarioLoad extension, with local bounded IPC.
No EXE, XP3, original KS/TJS, or signature is rewritten. Model output is data only.
"""
import collections,hashlib,json,os,re,time,threading,uuid
from pathlib import Path
from kag import decode,parse,valid_target,is_scene,candidate,encode
import parser11
from xp3 import index,script
from resources import safe,inside_regular,write
from option_catalog import display_spans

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
    xp3=any(p.suffix.casefold()=='.xp3' and inside_regular(p,root) for p in root.iterdir())
    cp932=set()
    def inspect_script(k,raw):
        text=decode(raw) or ''
        if text and not raw.startswith((b'\xff\xfe',b'\xfe\xff',b'\xfe\xfe')) and re.search('[ぁ-ヿ一-鿿]',text):
            try:raw.decode('utf8')
            except UnicodeError:cp932.add(k)
        return text
    for d in (root,root/'data',root/'system',root/'data'/'system'):
        if not d.is_dir() or not safe(d):continue
        for n in ('startup.tjs','Initialize.tjs','Conductor.tjs','MainWindow.tjs'):
            p=d/n
            if inside_regular(p,root) and p.stat().st_size<MAX_SCENE:files.setdefault(n.casefold(),inspect_script(n.casefold(),p.read_bytes()))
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
                try:files[k]=inspect_script(k,script(p,row,allow_plain_flag=True))
                except (ValueError,OSError,OverflowError):pass
            if all(x in files for x in ('startup.tjs','initialize.tjs','conductor.tjs','mainwindow.tjs')):break
    init=files.get('initialize.tjs','');main=files.get('mainwindow.tjs','');cond=files.get('conductor.tjs','')
    supported=all(x in init for x in ("System.getArgument('-ovr')","Scripts.eval(ovr)","global.kag","kag.process")) and 'function onConductorScenarioLoad(' in main and 'tagHandlers' in main and 'owner.onConductorScenarioLoad' in cond and 'case -5:' in cond and 'pendings.insert(0, obj)' in cond
    return {'has_xp3':xp3,'cp932_scripts':len(cp932),'native_verified':supported and not signed,'signed':signed,'flags':required_flags(files.get('startup.tjs',''))}

def conservative_spans(text):
    # Do not publish text from lines containing embedded scripts, macros or
    # ambiguous unterminated tags. Entire protected blocks remain unchanged.
    spans,_=parse(text,linked_ch=True)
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

def transformed(text,display_only=False):
    spans=[] if display_only else conservative_spans(text)
    parts=[];last=0;mapping={};choices=0;display={}
    edits=[]
    for sp in spans:
        k=hashlib.sha256(sp.text.encode('utf8')).hexdigest()
        raw=sp.text.encode('utf-16be').hex()
        if sp.linked_ch:
            # KAG evaluates the attribute to plain display data. Only hashes
            # and hex are inserted into the expression, never model output.
            edits.append((sp.start,sp.end,f"&global.IA24Text('{k}',1,'{raw}')"))
        else:
            edits.append((sp.start,sp.end,'[ia24wait key='+k+'][emb exp="global.IA24Text(\''+k+'\','+str(int(sp.choice))+',\''+raw+'\')"]'))
        mapping[k]=sp.text;choices+=sp.choice
    for start,end,labels in display_spans(text):
        edits.append((start,end,'global.IA24Display('+text[start:end]+')'))
        for label in sorted(labels):
            k=hashlib.sha256(label.encode('utf8')).hexdigest()
            mapping[k]=label;display[k]=label
    for start,end,replace in sorted(edits):
        if start<last:raise ValueError('OVERLAP')
        parts.extend((text[last:start],replace));last=end
    parts.append(text[last:])
    return ''.join(parts),mapping,choices+len(display)


def sync_hud(hud,session,locale,now):
    # A borderless monitor-sized client may hide layered Win32 windows.
    # CP932 selects text encoding, never the HUD owner in a window.
    g=hud.geometry or {}
    client=g.get('client',[]);monitor=g.get('monitor',[])
    full=len(client)==len(monitor)==4 and all(abs(x-y)<8 for x,y in zip(client,monitor))
    active=bool(full and hud.window and getattr(hud,"display_mode","monitor-sized")=="monitor-sized" and getattr(hud,"foreground_pid",hud.request[0])==hud.request[0])
    session.set_hud(active,hud.expanded,hud.request[1])
    st=session.stats
    ticks=st.get('hud_ticks',0)
    if not active or not st.get('hud_active'):
        hud.native_until=0;hud.native_rect=None
    elif ticks!=getattr(hud,'last_native_tick',0):
        hud.native_until=now+1.6
        hud.last_native_tick=ticks
        sw=st.get('screen_w',0);sh=st.get('screen_h',0)
        if sw and sh and len(client)==4:
            cw=client[2]-client[0];ch=client[3]-client[1]
            scale=min(cw/sw,ch/sh)
            right=round((cw+sw*scale)/2);top=round((ch-sh*scale)/2)
            hud.native_rect=(max(0,right-round((st['hud_w']+8)*scale)),top,
                             right,top+round((st['hud_h']+8)*scale))

class Session:
    def __init__(self,side,live,template=None,wait_enabled=True):
        self.side=Path(side);self.live=live;self.nonce=uuid.uuid4().hex
        top=side/'native-v4';top.mkdir(exist_ok=True)
        if not safe(top):raise ValueError('NATIVE_SIDE')
        self.path=top/self.nonce;self.path.mkdir()
        self.relative='IA Traductora/.local/KIRIKIRI/native-v4/'+self.nonce+'/'
        for n in ('scenes','requests','answers'):(self.path/n).mkdir()
        src=Path(template or Path(__file__).with_name('bridge.tjs'))
        if not src.is_file():
            import sys
            src=Path(getattr(sys,'_MEIPASS',''))/'bridge.tjs'
        code=src.read_text('utf8').replace('__IA_SESSION_PATH__',self.relative).replace('__IA_WAIT_ENABLED__','true' if wait_enabled else 'false')
        write(self.path/'bridge.tjs',encode(code))
        guard='try { Scripts.execStorage(System.exePath + "'+self.relative+'bridge.tjs"); } catch(e) { try { ["bridge-error"].save(System.exePath + "'+self.relative+'bridge.err"); } catch(e2) {} }'
        write(self.path/'guard.tjs',encode(guard))
        self.hud_lines=()
        self.hud_serial=0
        write(self.path/'hud.txt',encode('off'))
        self.button_stamp=None;self.graphics=None;self.known={};self.seen=set();self.pending={};self.unpublished=collections.deque();self.unpublished_set=set();self.written=set();self.preloaded=set();self.locations={};self.orders={};self.response_count=0;self.prefetch_count=0;self.scene_count=0;self.choices=0;self.rejected=0;self.errors=0;self.stop=threading.Event();self.stats={}
    def set_hud(self,active,expanded,info):
        lines=['IA Traductora | KIRIKIRI | F10'] if active else []
        if active and expanded:lines.extend(v[:80] for v in info.splitlines()[:13] if v)
        if tuple(lines)==self.hud_lines:return
        self.hud_serial+=1
        try:write(self.path/'hud.txt',encode('\r\n'.join([str(self.hud_serial)]+lines) if lines else 'off'))
        except OSError:
            self.errors+=1
            return
        self.hud_lines=tuple(lines)
    def startup_arg(self):return parser11.argument(self)
    def argument(self,compact=False):
        if not compact:return "-ovr=Scripts.execStorage(System.exePath+'"+self.relative+"guard.tjs')"
        return "-ovr=Scripts.execStorage(System.exePath+'IA'+$(32)+'"+self.relative[3:]+"guard.tjs')"
    def start(self):
        self.thread=threading.Thread(target=self.loop,daemon=True,name='KAG-native-IPC');self.thread.start()
    def read_input(self,p,limit=MAX_SCENE):
        if not inside_regular(p,self.path) or p.stat().st_size>limit:raise ValueError('NATIVE_INPUT')
        data=p.read_bytes();t=decode(data)
        if t is None:raise ValueError('NATIVE_ENCODING')
        return t
    def lookup(self,s):
        return getattr(self.live,'lookup_native',self.live.lookup)(s)
    def enqueue(self,k,src,urgent=False):
        if k in self.written or k in self.preloaded:return
        if k in self.pending and not urgent:return
        self.live.add(src,'kag-visible' if urgent else 'kag-prefetch',high=True,urgent=urgent,force=urgent)
        self.pending[k]=(src,urgent,time.monotonic())
        if not urgent:self.prefetch_count+=1
    def prefetch(self,name,start=0,limit=48):
        ordered=self.orders.get(name,())
        for k in reversed(ordered[max(0,start):max(0,start)+limit]):
            if k in self.known:self.enqueue(k,self.known[k])
    def scene(self,p):
        t=self.read_input(p)
        n,sep,body=t.partition('\n');n=n.rstrip('\r')
        if not sep or not n.lower().endswith('.ks') or len(n)>512 or '\x00' in n:raise ValueError('NATIVE_SCENE_NAME')
        display=display_spans(body)
        if not is_scene(n) and not display:raise ValueError('NATIVE_SCENE_NAME')
        new,mapping,choices=transformed(body,not is_scene(n))
        if self.graphics:self.graphics.add(parse(body)[1],urgent=True)
        if display:
            labels={v for _,_,ls in display for v in ls}
            if hasattr(self.live,'register_options'):self.live.register_options(labels)
            for label in labels:self.enqueue(hashlib.sha256(label.encode('utf8')).hexdigest(),label,True)
        self.known.update(mapping)
        ordered=list(mapping)
        self.orders[n]=ordered
        for i,k in enumerate(ordered):self.locations[k]=(n,i)
        # The map carries existing translations as data, so warm dialogues
        # do not open thousands of individual files on rapid advancement.
        rows=[]
        for k,v in mapping.items():
            target=self.lookup(v)
            if valid_target(v,target):
                self.preloaded.add(k);self.pending.pop(k,None)
            else:
                target='~'
                if k not in self.unpublished_set and len(self.unpublished)<8192:
                    self.unpublished.append(k);self.unpublished_set.add(k)
            rows.extend((k,v,target))
        self.prefetch(n)
        write(p.with_suffix('.map'),encode('\r\n'.join(rows)))
        # Publication occurs last, after complete map and queued lookahead.
        write(p.with_suffix('.ks'),encode(new))
        self.scene_count+=1;self.choices+=choices;self.seen.add(p.name)
        for old in (p,p.with_suffix('.ready')):
            try:old.unlink()
            except OSError:pass
    def requests(self):
        for p in list((self.path/'requests').glob('*.rq'))[:256]:
            m=REQ.fullmatch(p.name)
            if not m or not inside_regular(p,self.path):continue
            k=m.group(1);v=self.known.get(k)
            try:
                request=self.read_input(p,512).splitlines()
                if not request or request[0]!=k:continue
                urgent=len(request)<2 or request[1]=='urgent'
            except (OSError,ValueError):continue
            if v:
                if k in self.locations:
                    name,i=self.locations[k];self.prefetch(name,i+1,48)
                if urgent:self.enqueue(k,v,True)
            try:p.unlink()
            except OSError:pass
    def answers(self):
        for k,(src,urgent,started) in list(self.pending.items()):
            if k in self.written or k in self.preloaded:
                self.pending.pop(k,None);continue
            value=self.lookup(src)
            if valid_target(src,value):
                write(self.path/'answers'/(k+'.txt'),encode(value))
                self.written.add(k);self.response_count+=1;self.pending.pop(k,None)
            elif time.monotonic()-started>30:self.pending.pop(k,None)
        # Late results are published before display, not only after a
        # dialogue explicitly asks for them. Bounded round-robin checks.
        for _ in range(min(32,len(self.unpublished))):
            k=self.unpublished.popleft()
            if k in self.written or k in self.preloaded:
                self.unpublished_set.discard(k);continue
            src=self.known.get(k)
            if src is None:self.unpublished_set.discard(k);continue
            value=self.lookup(src)
            if valid_target(src,value):
                write(self.path/'answers'/(k+'.txt'),encode(value))
                self.written.add(k);self.response_count+=1
                self.pending.pop(k,None);self.unpublished_set.discard(k)
            else:self.unpublished.append(k)
    def step(self):
        if hasattr(self,"direct"):
            parser11.service(self)
            path=self.path/'direct-stats.txt'
            if path.is_file():
                try:
                    v=self.read_input(path,512).splitlines()
                    if len(v) in (8,14,18) and all(x.isdigit() for x in v):
                        self.direct_stats=dict(zip(('tag_calls','ch_tokens','renderer_bound','renderer_calls','renderer_applied','renderer_errors','late_hits','max_wait_ms','render_min_args','render_max_args','render_native_failures','visible_requests','visible_hits','skip_requests','storage_scans','storage_scan_errors','bulk_loaded','bulk_hits'),map(int,v)))
                except (OSError,ValueError):pass
        # Scene requests are small scripts written by engine; inputs have a
        # separate ready marker so no partial read can become a scenario.
        for p in list((self.path/'scenes').glob('sc*.src'))[:512]:
            if p.name in self.seen or not SC.fullmatch(p.name) or not p.with_suffix('.ready').is_file():continue
            try:self.scene(p)
            except (OSError,ValueError,UnicodeError):self.errors+=1;self.seen.add(p.name)
        self.requests();self.answers()
        buttons=self.path/'buttons.txt'
        if self.graphics and buttons.is_file():
            try:
                st=buttons.stat();stamp=(st.st_mtime_ns,st.st_size)
                if self.button_stamp!=stamp:
                    names=self.read_input(buttons,65536).splitlines()[:128]
                    self.graphics.add(names,urgent=True)
                    self.button_stamp=stamp
            except (OSError,ValueError,UnicodeError):pass
        state=self.path/'state.txt'
        if state.is_file():
            try:
                vals=self.read_input(state,512).splitlines()
                if len(vals) in (8,9,14,18,21) and all(x.isdigit() for x in vals):self.stats=dict(zip(('scenes','transformed','applied','choices','fallback','errors','scene_cache_hits','wait_ms','graphics_applied','graphics_matched','graphics_errors','hud_active','hud_errors','hud_ticks','hud_w','hud_h','screen_w','screen_h','lookup_errors','notify_errors','wait_errors'),map(int,vals)))
            except (OSError,ValueError):pass
    def loop(self):
        while not self.stop.is_set():
            try:self.step()
            except (OSError,ValueError):self.errors+=1
            self.stop.wait(.012 if hasattr(self,"direct") else .016 if self.pending else .025)
    def window_hint(self):
        try:
            p=self.path/'window.txt'
            if not p.is_file():return 0
            value=self.read_input(p,128).strip()
            return int(value,0) if re.fullmatch(r'(?:[0-9]+|0[xX][0-9a-fA-F]+)',value) else 0
        except (OSError,ValueError):return 0
    def diagnostics(self):
        return {'adapter':'parser' if hasattr(self,'direct') else 'kag','startup':(self.path/'start.ok').is_file(),'parser_loaded':(self.path/'parser.ok').is_file(),'handshake':(self.path/'bridge.ok').is_file(),'bridge_error':(self.path/'bridge.err').is_file(),'prepared':self.scene_count,'indexed':len(self.known),'responses':self.response_count,'memory_preloaded':len(self.preloaded),'prefetch':self.prefetch_count,'ipc_errors':self.errors,**self.stats,**getattr(self,'direct_stats',{}),**({'direct_pending':len(self.direct),'direct_expired':self.direct_expired,'direct_scenes':self.direct_scenes,'lookahead_sources':len(self.direct_lookahead),'storage_scenes':self.direct_storage_scenes,'bulk_published':len(self.direct_published),'page_replies':self.direct_page_replies} if hasattr(self,'direct') else {})}
    def close(self):
        self.stop.set()
        if hasattr(self,'thread'):self.thread.join(2)
        # Only own ephemeral scene and message files; no saves or old copies.
        import shutil
        if safe(self.path):shutil.rmtree(self.path,ignore_errors=True)

