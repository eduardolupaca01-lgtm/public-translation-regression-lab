"""Direct, presentation-only KAG parser adapter for engines with -startup.
No screen capture, overlays, asset changes or command generation. Index only scenes
already opened by the original parser via its ordinary storage API.
Uses only presentation tokens and the documented TextRenderBase.render API.
"""
import collections, os, re, time, tempfile
from pathlib import Path
from kag import encode, candidate, valid_target
from resources import write, inside_regular

def supports_startup(profile,raw):
    return bool(profile.get('signed') and profile.get('has_xp3') and not profile.get('native_verified')
                and '-startup'.encode('utf-16le') in raw and b'"name":"startup"' in raw
                and b'"value":"startup.tjs"' in raw)

def argument(s):
    folder=s.path/'text'
    folder.mkdir(exist_ok=True)
    s.direct=collections.OrderedDict()
    s.direct_scan=collections.deque()
    s.direct_expired=0
    s.direct_scenes=0
    s.direct_lookahead={}
    s.direct_prefetched=set()
    s.direct_storage_scenes=0
    s.direct_pages={}
    s.direct_page_queue=collections.deque()
    s.direct_page_seen=set()
    s.direct_published=set()
    s.direct_map_serial=0
    s.direct_map_tick=0.0
    s.direct_page_replies=0
    s.direct_index_queue=collections.deque()
    (s.path/'lookahead').mkdir(exist_ok=True)
    (s.path/'ready').mkdir(exist_ok=True)
    write(s.path/'renderer14.tjs',encode(RENDERER))
    write(s.path/'extended14.tjs',encode(EXTENDED))
    write(s.path/'parser11.tjs',encode(PARSER.replace('__BASE__',s.relative)))
    # The game's default startup runs exactly once and its errors propagate.
    boot=BOOT.replace('__BASE__',s.relative)
    path=(s.path/'boot.tjs').absolute()
    write(path,encode(boot))
    # Retain the real storage path, even on drives with 8.3 disabled.
    # spawn_game or Locale's profile serializes this as one argument.
    return '-startup='+path.as_posix()

# TextRender-compatible syntax. Only recognized, complete controls survive.
# An ambiguous sequence, ruby, or unknown syntax stays original.
RENDER_CONTROL=re.compile(r'\\[ntirwkx]|%[fpl][{][^{}\r\n]{1,128}[}];|%[datwD][{][+-]?\d{1,8}[}];|%[{]\d{1,5}[}];|%[se]#[0-9a-fA-F]{6};|#[0-9a-fA-F]{6};|%[bise][01]|%[BSCrRL]|%l;|%D\$[\w.]{1,80};|[$&][\w./-]{1,128};')
MARKERS=set('\\%#[$&{}]')
def render_parts(src):
    rows=[];at=0;link=False
    for m in RENDER_CONTROL.finditer(src):
        fragment=src[at:m.start()]
        if any(c in MARKERS for c in fragment):return None
        rows.append((fragment,candidate(fragment,link)))
        control=m[0];rows.append((control,False))
        if control.startswith('%l{'):link=True
        elif control=='%l;':link=False
        at=m.end()
    fragment=src[at:]
    if any(c in MARKERS for c in fragment):return None
    rows.append((fragment,candidate(fragment,link)))
    return rows if any(use for _,use in rows) else None

def translated(s,parts,rich):
    out=[]
    for src,use in parts:
        if not use:out.append(src);continue
        value=s.lookup(src)
        if not valid_target(src,value) or rich and any(c in MARKERS for c in value):return None
        out.append(value)
    return ''.join(out)

def answer(p,value):
    target=p.with_suffix('.txt')
    fd,tmp=tempfile.mkstemp(dir=target.parent,prefix='.reply-')
    try:
        with os.fdopen(fd,'wb') as f:f.write(encode(value))
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def prefetch(s,values,priority=False):
    values=list(dict.fromkeys(values))
    if priority:values.reverse()
    for src in values:
        if src in s.direct_prefetched or len(s.direct_prefetched)>=16000:continue
        s.direct_prefetched.add(src)
        s.known.setdefault(src,src)
        if not valid_target(src,s.lookup(src)):
            s.live.add(src,'kag-direct-lookahead',high=True,urgent=priority or getattr(s.live,'work',True) is None)
            s.prefetch_count+=1

def page_groups(body):
    from native import conservative_spans
    # Group adjacent presentation spans only across plain line breaks and
    # explicit new-line controls. Page waits, branches, code, voice, menus,
    # speaker switches, links and other commands always break the group.
    groups=[];page=[];previous=None
    for span in conservative_spans(body):
        gap=body[previous.end:span.start] if previous else ''
        join=bool(previous and not previous.choice and not span.choice and not span.linked_ch
                  and re.fullmatch(r'(?:\s|\[\s*r\s*\]|(?:^|\n)[ \t]*@r[ \t]*(?=\r?$|\r?\n))*',gap,re.I)
                  and len(page)<8)
        if not join and page:groups.append(page);page=[]
        page.append(span);previous=span
    if page:groups.append(page)
    return groups

def read_lookahead(s):
    for p in sorted((s.path/'lookahead').glob('l*.src'),key=lambda p:(len(p.name),p.name))[:4]:
        if not re.fullmatch(r'l[1-9]\d{0,8}\.src',p.name) or not inside_regular(p,s.path):continue
        try:
            raw=s.read_input(p,1100000)
            if not raw.rstrip('\r\n').endswith('\nEND'):continue
            p.unlink()
            body=raw.rstrip('\r\n').rsplit('\n',1)[0].rstrip('\r')
            current=0
            m=re.match(r'IA15:(\d{1,6})\r?\n',body)
            if m:current=int(m[1]);body=body[m.end():];s.direct_storage_scenes+=1
            if s.direct_scenes>=128:continue
            groups=page_groups(body)
            # Start at the current parser location, not the beginning of an
            # old chapter loaded from a save. Include the complete page.
            offsets=[0]+[m.end() for m in re.finditer('\n',body)]
            start=offsets[min(current,len(offsets)-1)]
            at=next((i for i,g in enumerate(groups) if g[-1].end>=start),0)
            groups=(groups[at:]+groups[:at])[:2000]
            values=list(dict.fromkeys(sp.text for g in groups for sp in g))[:4000]
            for i,src in enumerate(values):
                if len(s.direct_lookahead)<16000:s.direct_lookahead[src]=values[i+1:i+65]
            for g in groups:
                keys=tuple(dict.fromkeys(sp.text for sp in g if not sp.choice))
                if not keys or len(s.direct_page_seen)>=16000 or keys in s.direct_page_seen:continue
                s.direct_page_seen.add(keys);s.direct_page_queue.append(keys)
                for src in keys:
                    if len(s.direct_pages)<16000:s.direct_pages.setdefault(src,keys)
            s.direct_scenes+=1
            prefetch(s,values[:48],priority=True)
            prefetch(s,values[48:160])
            # Continue scanning/translating while the game is moving. Bound
            # outstanding work so a chapter does not starve the active page.
            s.direct_index_queue.extend(values[160:4000])
        except (OSError,ValueError,UnicodeError):s.errors+=1

def page_values(s,keys):
    rows={}
    for src in keys:
        dst=s.lookup(src)
        if not valid_target(src,dst):return None
        rows[src]=dst
    return rows

def group_for(s,src):
    return s.direct_pages.get(src.strip(),())

def queue_page(s,parts,rich,urgent):
    if rich:return
    keys=group_for(s,parts[0][0])
    if not keys:return
    for src in reversed(keys):
        if not valid_target(src,s.lookup(src)):
            s.live.add(src,'kag-direct-page',high=True,urgent=urgent or getattr(s.live,'work',True) is None)

def response(s,parts,rich):
    if rich:return translated(s,parts,rich)
    raw=parts[0][0];stem=raw.strip()
    keys=group_for(s,raw)
    if not keys:return translated(s,parts,rich)
    values=page_values(s,keys)
    if values is None:return None
    dst=raw[:len(raw)-len(raw.lstrip())]+values[stem]+raw[len(raw.rstrip()):]
    if not valid_target(raw,dst):return None
    if len(keys)<2:return dst
    # Send the other lines with the first answer so a complete page is
    # available even before the next timer tick. This is data only.
    s.direct_page_replies+=1
    return '\r\n'.join([dst,'PAGE15']+[v for src in keys for v in (src,values[src])])

def publish_ready(s):
    now=time.monotonic()
    if now-s.direct_map_tick<.075:return
    s.direct_map_tick=now
    # Fair bounded scan, independent of a game's frame/update thread.
    rows={}
    for _ in range(min(len(s.direct_page_queue),256)):
        keys=s.direct_page_queue.popleft()
        if all(src in s.direct_published for src in keys):continue
        values=page_values(s,keys)
        if values is None:s.direct_page_queue.append(keys);continue
        rows.update(values)
        if len(rows)>=96:break
    # Only publish immutable bounded batches; the engine reads at its idle
    # timer, never writes them or performs synchronous translation for hits.
    if rows:
        serial=s.direct_map_serial+1
        target=s.path/'ready'/f'c{serial}.txt'
        answer(target,'\r\n'.join(['PAGE15']+[v for src,dst in rows.items() for v in (src,dst)]+['END']))
        s.direct_map_serial=serial
        s.direct_published.update(rows)
    # Refill a small queue, without waiting in the game.
    work=getattr(s.live,'work',None)
    if work:
        with work.lock:room=len(work.high)<120
    else:room=False
    if room:
        values=[]
        for _ in range(min(64,len(s.direct_index_queue))):values.append(s.direct_index_queue.popleft())
        prefetch(s,values)

def service(s):
    now=time.monotonic()
    read_lookahead(s)
    for p in list((s.path/'text').glob('r*.rq'))[:64]:
        if not re.fullmatch(r'r[1-9]\d{0,8}\.rq',p.name) or not inside_regular(p,s.path):continue
        try:
            lines=s.read_input(p,8192).splitlines()
            if not lines or lines[-1]!='END':continue
            p.unlink()
            if len(lines) not in (3,4) or lines[0] not in ('0','1','2') or len(lines)==4 and lines[2] not in ('0','1'):continue
            urgent=len(lines)==3 or lines[2]=='1'
            src=lines[1];kind=lines[0];rich=kind=='2'
            parts=render_parts(src) if rich else ([(src,True)] if candidate(src,kind=='1') and not any(c in src for c in '[]\t') else None)
            if not parts or len(s.direct)>=8192:
                answer(p,'~')
                continue
            if urgent:
                for fragment,use in parts:
                    if use:prefetch(s,s.direct_lookahead.get(fragment.strip(),()))
            queue_page(s,parts,rich,urgent)
            value=response(s,parts,rich)
            if value is not None:
                answer(p,value);s.response_count+=1
                for fragment,use in parts:
                    if use:s.known.setdefault(fragment,fragment)
                continue
            for fragment,use in parts:
                if use:
                    s.known.setdefault(fragment,fragment)
                    if not valid_target(fragment,s.lookup(fragment)):
                        s.live.add(fragment,'kag-direct-render' if rich else 'kag-direct',high=True,urgent=urgent or getattr(s.live,'work',True) is None)
            s.direct[p]=(parts,now,rich);s.direct_scan.append(p)
        except (OSError,ValueError,UnicodeError):s.errors+=1
    for p in list((s.path/'text').glob('r*.hi'))[:64]:
        if not re.fullmatch(r'r[1-9]\d{0,8}\.hi',p.name) or not inside_regular(p,s.path):continue
        try:
            p.unlink()
            record=s.direct.get(p.with_suffix('.rq'))
            if record:
                parts,_,rich=record
                queue_page(s,parts,rich,True)
                for src,use in parts:
                    if use and not valid_target(src,s.lookup(src)):
                        s.live.add(src,'kag-direct-active',high=True,urgent=True)
        except (OSError,ValueError):s.errors+=1
    # Walk fairly through late responses, including old lookahead. Keep them
    # for repeated display instead of deleting them after a synchronous miss.
    for _ in range(min(512,len(s.direct_scan))):
        p=s.direct_scan.popleft()
        parts,start,rich=s.direct[p]
        value=response(s,parts,rich)
        if value is not None:
            answer(p,value)
            s.response_count+=1;del s.direct[p]
        elif now-start>180:
            answer(p,'~');del s.direct[p];s.direct_expired+=1
        else:s.direct_scan.append(p)
    publish_ready(s)

BOOT=r'''
try {
    ["start"].save(System.exePath+"__BASE__start.ok");
    Scripts.execStorage(System.exePath+"__BASE__parser11.tjs");
} catch(e) {
    try { ["parser"].save(System.exePath+"__BASE__bridge.err"); } catch(other) {}
}
Scripts.execStorage("startup.tjs");
try { global.IA11Attach(); } catch(e) {}
'''

PARSER=r'''
global.IA11Path=System.exePath+"__BASE__";
global.IA11States=[];
global.IA11Cache=%[];
global.IA13Pending=%[];
global.IA13Targets=%[];
global.IA14LookaheadSerial=0;
global.IA15Seen=%[];
global.IA15Read=0;
global.IA15Probe=0;
global.IA15Loaded=0;
global.IA15MapHits=0;
global.IA15Bulk=%[];
global.IA15Scans=0;
global.IA15ScanErrors=0;
global.IA15Storage=function() {
    if(global.IA13RenderBound>0 || global.IA14LookaheadSerial>=128) return;
    var states=global.IA11States;
    for(var i=0;i<states.count;i++) {
        try {
            var obj=states[i].obj;
            var name=obj.curStorage;
            if(typeof name!="String" || name.length<4 || name.length>240 || global.IA15Seen[name]===true) continue;
            var lower=name.toLowerCase();
            if(lower.substr(lower.length-3)!=".ks" && lower.substr(lower.length-4)!=".txt") continue;
            // Only relative local scenario names already selected by the
            // game. Never access a different path or protected raw archive.
            if(name.indexOf(":")!=-1 || name.indexOf("..")!=-1 || name.indexOf(">")!=-1 || name.indexOf("\\")!=-1 || name.substr(0,1)=="/") continue;
            global.IA15Seen[name]=true;
            if(!global.Storages.isExistentStorage(name)) continue;
            var a=[];a.load(name);
            var cur=+obj.curLine;
            if(cur<0 || cur>=a.count) cur=0;
            var start=cur>1000?cur-32:0;
            var rows=["IA15:"+(cur-start)],size=0;
            for(var j=start;j<a.count && j<start+20000;j++) {
                size+=a[j].length+2;
                if(size>200000) break;
                rows.add(a[j]);
            }
            if(rows.count<2) continue;
            rows.add("END");
            rows.save(global.IA11Path+"lookahead/l"+(++global.IA14LookaheadSerial)+".src");
            global.IA15Scans++;
            return;
        } catch(e) { global.IA15ScanErrors++; }
    }
};
global.IA15LoadMap=function() {
    // Negative storage-path cache: use a unique but equivalent probe.
    for(var i=0;i<4;i++) {
        var path=global.IA11Path+"ready/";
        var n=++global.IA15Probe;
        while(n>0) { path+=(n%2==0?"./":"/"); n=global.Math.floor(n/2); }
        path+="c"+(global.IA15Read+1)+".txt";
        if(!global.Storages.isExistentStorage(path)) return;
        var a=[];a.load(path);
        if(a.count<4 || a.count%2!=0 || a[0]!="PAGE15" || a[a.count-1]!="END") return;
        for(var j=1;j<a.count-1;j+=2) {
            var src=a[j],dst=a[j+1];
            if(src!="" && dst!="" && dst.indexOf("[")==-1 && dst.indexOf("]")==-1) {
                global.IA15Bulk[src]=dst;
                global.IA13Targets[dst]=true;
                global.IA15Loaded++;
            }
        }
        global.IA15Read++;
    }
};
global.IA14LastEnd=-1000;
global.IA14BurstWait=0;
global.IA14ColdWait=true;
global.IA14RenderMinArgs=999;
global.IA14RenderMaxArgs=0;
global.IA14RenderFailures=0;
global.IA14VisibleHits=0;
global.IA14VisibleRequests=0;
global.IA14SkipRequests=0;
global.IA13MaxWait=0;
global.IA13TagCalls=0;
global.IA13Chars=0;
global.IA13RenderBound=0;
global.IA13RenderCalls=0;
global.IA13RenderApplied=0;
global.IA13RenderError=0;
global.IA13Late=0;
global.IA13StatsTick=0;
global.IA11Serial=0;
global.IA11Applied=0;
global.IA11Choices=0;
global.IA11Miss=0;
global.IA11Errors=0;
global.IA11Hits=0;
global.IA11Wait=0;
global.IA11Stats=function() {
    var now=global.System.getTickCount();
    if(now-global.IA13StatsTick<200 && global.IA13StatsTick!=0) return;
    global.IA13StatsTick=now;
    try { [0,global.IA11Serial,global.IA11Applied,global.IA11Choices,global.IA11Miss,global.IA11Errors,global.IA11Hits,global.IA11Wait].save(global.IA11Path+"state.txt"); } catch(e) {}
    try { [global.IA13TagCalls,global.IA13Chars,global.IA13RenderBound,global.IA13RenderCalls,global.IA13RenderApplied,global.IA13RenderError,global.IA13Late,global.IA13MaxWait,global.IA14RenderMinArgs==999?0:global.IA14RenderMinArgs,global.IA14RenderMaxArgs,global.IA14RenderFailures,global.IA14VisibleRequests,global.IA14VisibleHits,global.IA14SkipRequests,global.IA15Scans,global.IA15ScanErrors,global.IA15Loaded,global.IA15MapHits].save(global.IA11Path+"direct-stats.txt"); } catch(e) {}
};
global.IA13Poll=function(key,kind,st) {
    // TVPGetPlacedPath caches a negative result by the RAW name before
    // normalizing. Never visit the same raw name twice while a response is
    // pending. Encode the probe number in harmless "./" and repeated "/"
    // components; they normalize to this exact own session file. The path
    // grows logarithmically rather than exhausting 12 aliases or exceeding
    // Windows path length. Do not flush any game-wide storage cache.
    var path=global.IA11Path+"text/";
    var n=++st.probe;
    while(n>0) {
        path+=(n%2==0?"./":"/");
        n=global.Math.floor(n/2);
    }
    var fn=path+st.name+".txt";
    if(!global.Storages.isExistentStorage(fn)) return "";
    var a=[];
    a.load(fn);
    var group=kind!=2 && a.count>=4 && a.count%2==0 && a[1]=="PAGE15";
    if((a.count!=1 && !group) || a[0]=="~" || a[0].length==0) {
        if(a.count==1 && a[0]=="~") { st.rejected=true; global.IA11Cache[key]=""; }
        return "";
    }
    if(kind!=2 && (a[0].indexOf("[")!=-1 || a[0].indexOf("]")!=-1)) return "";
    if(group) {
        for(var j=2;j<a.count;j+=2) {
            if(a[j]!="" && a[j+1]!="" && a[j+1].indexOf("[")==-1 && a[j+1].indexOf("]")==-1) {
                global.IA15Bulk[a[j]]=a[j+1];
                global.IA13Targets[a[j+1]]=true;
            }
        }
    }
    global.IA11Cache[key]=a[0];
    global.IA13Targets[a[0]]=true;
    if(st.missed) global.IA13Late++;
    return a[0];
};
global.IA14Finish=function(value,skip,waited) {
    global.IA14LastEnd=global.System.getTickCount();
    if(!skip) {
        global.IA14BurstWait+=waited;
        if(value!="") global.IA14VisibleHits++;
    }
    return value;
};
global.IA11Get=function(src,kind) {
    var entry=global.System.getTickCount();
    var skip=false;
    try { if(global.kag.skipMode!==void && global.kag.skipMode!=0) skip=true; } catch(e) {}
    if(entry-global.IA14LastEnd>=100) global.IA14BurstWait=0;
    if(skip) global.IA14SkipRequests++; else global.IA14VisibleRequests++;
    var key=kind+":"+src;
    if(global.IA13Targets[src]===true) return global.IA14Finish(src,skip,0);
    if(kind==0 || kind==1) {
        // Preserve original start/end spaces but share the same source key
        // with the ahead-of-play index. No IPC on a prepared line.
        var a=0,b=src.length;
        while(a<b && src.substr(a,1)==" ") a++;
        while(b>a && src.substr(b-1,1)==" ") b--;
        var ready=global.IA15Bulk[src.substr(a,b-a)];
        if(ready!==void && ready!="") {
            global.IA11Hits++;global.IA15MapHits++;
            return global.IA14Finish(src.substr(0,a)+ready+src.substr(b),skip,0);
        }
    }
    if(kind==2 && src.indexOf("%")==-1 && src.indexOf("\\")==-1 && src.indexOf("$")==-1 && src.indexOf("&")==-1 && src.indexOf("#")==-1) {
        var plain=global.IA11Cache["0:"+src];
        if(plain!==void && plain!="" && plain.indexOf("%")==-1 && plain.indexOf("$")==-1 && plain.indexOf("&")==-1 && plain.indexOf("#")==-1) {
            global.IA11Hits++;
            return global.IA14Finish(plain,skip,0);
        }
    }
    if(global.IA11Cache[key]!==void) {
        global.IA11Hits++;
        return global.IA14Finish(global.IA11Cache[key],skip,0);
    }
    var st=global.IA13Pending[key];
    if(st===void) {
        if(global.IA11Serial>=30000) return global.IA14Finish("",skip,0);
        var name="r"+(++global.IA11Serial);
        st=%[name:name,probe:0,missed:false,rejected:false,lastPoll:-1000,lastBoost:-1000];
        global.IA13Pending[key]=st;
        // Flag interactive priority separately from lookahead/skip requests.
        [""+kind,src,skip?"0":"1","END"].save(global.IA11Path+"text/"+name+".rq");
    }
    var begin=global.System.getTickCount();
    var result="";
    if(begin-st.lastPoll>=12) {
        st.lastPoll=begin;
        result=global.IA13Poll(key,kind,st);
        if(result!="" || st.rejected) return global.IA14Finish(result,skip,0);
    }
    // A real first occurrence must have enough time for OPUS, not 85 ms.
    // After a human-paced pause we renew the allowance. Bulk parser/renderer
    // traversal shares the allowance and skip never blocks.
    var limit=0;
    var initial=global.IA14ColdWait;
    if(!skip) {
        // After a scene is indexed the background buffer is the primary
        // path; cap an exceptional unprepared parser page tightly. Leave
        // the proven renderer adapter's timing and arity unchanged.
        var allowance=initial?2500:((kind!=2 && global.IA15Scans>0)?180:900);
        limit=allowance-global.IA14BurstWait;
        if(limit<0) limit=0;
        if(limit>0) global.IA14ColdWait=false;
    }
    // Promote an existing pending lookahead on first visible encounter.
    if(!skip && st.missed && !st.rejected && begin-st.lastBoost>=500) {
        st.lastBoost=begin;
        try { ["1"].save(global.IA11Path+"text/"+st.name+".hi"); } catch(e) {}
    }
    var nextPoll=begin+12;
    while(global.System.getTickCount()-begin<limit) {
        var now=global.System.getTickCount();
        if(now<nextPoll) continue;
        nextPoll=now+12;
        st.lastPoll=now;
        result=global.IA13Poll(key,kind,st);
        if(result!="" || st.rejected) break;
    }
    var waited=global.System.getTickCount()-begin;
    if(limit>0) global.IA11Wait+=waited;
    if(waited>global.IA13MaxWait) global.IA13MaxWait=waited;
    if(result=="") { st.missed=true;global.IA11Miss++; }
    // Model initialization is an exceptional first wait, not the ordinary
    // page/animation budget. A completed cold translation proves the worker
    // is responsive, so the next genuine line receives the normal budget.
    if(initial && limit>0 && result!="") {
        global.IA14BurstWait=0;
        return global.IA14Finish(result,skip,0);
    }
    return global.IA14Finish(result,skip,limit>0?waited:0);
};
// Only the parser's current display token is changed. Keep its original cursor,
// dispatch order, voice, labels, links and branch destinations unchanged.
global.IA11Apply=function(st,t) {
    if(t===void || t===null) { st.run=void; st.choice=false; return; }
    global.IA13TagCalls++;
    if(t.tagname!="ch") {
        st.run=void;
        if(t.tagname=="link") st.choice=true;
        if(t.tagname=="endlink" || t.tagname=="endselect" || t.tagname=="p") st.choice=false;
        return;
    }
    global.IA13Chars++;
    var c=t.text;
    if(c===void || c.length<1 || c.length>1600) return;
    var src=c, i=0, line="", p=0;
    if(c.length==1) {
        line=st.obj.curLineStr;
        if(line===void || line.length<2 || line.length>8192) return;
        p=st.obj.curPos-1;
        if(p<0 || line.substr(p,1)!=c) p++;
        if(p<0 || line.substr(p,1)!=c) { st.run=void; return; }
        if(st.run!==void && st.run.line==line && st.run.next==p) {
            i=p-st.run.at;
            src=st.run.src;
            if(i>=src.length || src.substr(i,1)!=c) { st.run=void; return; }
        } else {
            st.run=void;
            if(p>0 && line.substr(p-1,1)!="]" && line.substr(p-1,1)!="\t") return;
            var end=p;
            while(end<line.length && line.substr(end,1)!="[" && line.substr(end,1)!="\t") end++;
            src=line.substr(p,end-p);
        }
    } else st.run=void;
    if(i==0) {
        if(src.length<2 || src.length>1600 || src.indexOf("]")!=-1 || src.indexOf("[")!=-1 || src.indexOf("\r")!=-1 || src.indexOf("\n")!=-1) return;
        var value=global.IA11Get(src,st.choice?1:0);
        if(value=="" || value==src) return;
        st.run=%[src:src,dst:value,at:p,line:line,next:p];
    }
    var run=st.run;
    if(c.length==1) {
        var a=global.Math.floor(i*run.dst.length/src.length);
        var b=global.Math.floor((i+1)*run.dst.length/src.length);
        t.text=run.dst.substr(a,b-a);
        run.next=p+1;
        if(i+1<src.length) return;
    } else t.text=run.dst;
    st.run=void;
    global.IA11Applied++;
    if(st.choice) global.IA11Choices++;
    global.IA11Stats();
};
global.IA11Next=function() {
    var st=this;
    var t=(st.old incontextof st.obj)();
    try { global.IA11Apply(st,t); }
    catch(e) { st.run=void; global.IA11Errors++; global.IA11Stats(); }
    return t;
};
global.IA14Scenario=function(args*) {
    var st=this;
    var result=(st.load incontextof st.obj)(args*);
    // Only observe the return value of the engine's original callback.
    // No storage reads, parser clones, evaluations or scene changes.
    try {
        if(args.count>0 && typeof args[0]=="String" && typeof result=="String" && result.length>1 && global.IA14LookaheadSerial<128) {
            var name=args[0].toLowerCase();
            if(name.substr(name.length-3)==".ks" || name.substr(name.length-4)==".txt") {
                [result.substr(0,200000),"END"].save(global.IA11Path+"lookahead/l"+(++global.IA14LookaheadSerial)+".src");
            }
        }
    } catch(e) {}
    return result;
};
global.IA11Bind=function(obj) {
    try {
        if(obj===void || obj===null || obj.getNextTag===void) return;
        var states=global.IA11States;
        for(var i=0;i<states.count;i++) if(states[i].obj===obj) return;
        if(states.count>=16) return;
        var st=%[obj:obj,old:obj.getNextTag,run:void,choice:false];
        obj.getNextTag=(global.IA11Next incontextof st);
        states.add(st);
        try {
            var load=obj.onScenarioLoad;
            if(load!==void && typeof load=="Object") {
                st.load=load;
                obj.onScenarioLoad=(global.IA14Scenario incontextof st);
            }
        } catch(e) {}
        ["parser"].save(global.IA11Path+"bridge.ok");
    } catch(e) {}
};
global.IA11Window=function(win) {
    if(win===void || win===null) return;
    global.IA11Bind(win);
    try { global.IA11Bind(win.conductor); } catch(e) {}
    try { global.IA11Bind(win.mainConductor); } catch(e) {}
    try { global.IA11Bind(win.parser); } catch(e) {}
    try { global.IA11Bind(win.kagParser); } catch(e) {}
    try { global.IA11Bind(win.conductor.parser); } catch(e) {}
};
global.IA11Attach=function() {
    try { global.IA11Window(global.kag); } catch(e) {}
    try { global.IA11Window(global.mainWindow); } catch(e) {}
    try { global.IA11Window(global.main); } catch(e) {}
    try { global.IA11Window(global.kagWindow); } catch(e) {}
    try { global.IA11Bind(global.mainConductor); } catch(e) {}
    try { global.IA11Window(global.Window.mainWindow); } catch(e) {}
    try { global.IA11Window(global.conductor); } catch(e) {}
    try { global.IA11Bind(global.parser); } catch(e) {}
    try { global.IA11Bind(global.kagParser); } catch(e) {}
    try { global.IA13TryRenderer(); } catch(e) { global.IA13RenderError++; }
    try { global.IA15Storage(); } catch(e) {}
    try { if(global.IA13RenderBound==0) global.IA15LoadMap(); } catch(e) {}
    global.IA11Stats();
    try { global.IA11Timer.interval=global.IA13RenderBound>0 ? 600 : 120; } catch(e) {}
};
global.IA13RendererClass=void;
global.IA13ParserClass=void;
global.IA13TryRenderer=function() {
    var cls;
    try { cls=global.TextRenderBase; } catch(e) { return; }
    if(cls===void || cls===global.IA13RendererClass || cls===global.IA13RealRenderer) return;
    try {
        global.IA13RealRenderer=cls;
        global.Scripts.execStorage(global.IA11Path+"renderer14.tjs");
        global.TextRenderBase=global.IA13RendererClass;
    } catch(e) { global.IA13RenderError++; }
};
global.IA13RealRenderer=void;
global.IA13RealParser=void;
global.IA13InstallParser=function() {
    try {
        var cls=global.KAGParser;
        if(cls===void || cls===global.IA13ParserClass || cls===global.IA13RealParser) return;
        global.IA13RealParser=cls;
        global.Scripts.execStorage(global.IA11Path+"extended14.tjs");
        global.KAGParser=global.IA13ParserClass;
    } catch(e) { global.IA13RenderError++; }
};
global.IA13Link=function(name) {
    var result=(global.IA13OriginalLink incontextof global.Plugins)(name);
    try {
        var lower=name.toLowerCase();
        if(lower=="kagparserex.dll" || lower.indexOf("/kagparserex.dll")!=-1 || lower.indexOf("\\kagparserex.dll")!=-1) global.IA13InstallParser();
        global.IA13TryRenderer();
    } catch(e) { global.IA13RenderError++; }
    return result;
};
try {
    global.IA13OriginalLink=global.Plugins.link;
    global.Plugins.link=global.IA13Link;
    global.IA13TryRenderer();
} catch(e) { global.IA13RenderError++; }
global.IA11Timer=new Timer(global.IA11Attach,"");
global.IA11Timer.interval=50;
global.IA11Timer.enabled=true;
["loaded"].save(global.IA11Path+"parser.ok");
'''


RENDERER=r'''
// TextRenderBase's constructor and render signature are public. Preserve all
// other inherited methods, timing, indentation and rendering on the real layer.
global.IA13RenderValue=function(str) {
    var out="",start=0;
    for(var i=0;i<=str.length;i++) {
        var c=i==str.length?"":str.substr(i,1);
        if(i!=str.length && c!="\r" && c!="\n" && c!="\t") continue;
        var part=str.substr(start,i-start);
        var dst=part.length>=2?global.IA11Get(part,2):"";
        out+=(dst==""?part:dst)+c;
        start=i+1;
    }
    return out;
};
class IA13TextRenderBase extends global.IA13RealRenderer {
    function IA13TextRenderBase(args*) {
        super.TextRenderBase(args*);
        global.IA13RenderBound++;
        try { ["renderer"].save(global.IA11Path+"bridge.ok"); } catch(e) {}
    }
    function render(args*) {
        global.IA13RenderCalls++;
        if(args.count<global.IA14RenderMinArgs) global.IA14RenderMinArgs=args.count;
        if(args.count>global.IA14RenderMaxArgs) global.IA14RenderMaxArgs=args.count;
        var changed=false;
        // TextRender builds differ in arity. Never pad, drop or invent an
        // argument. Preserve the native caller's count and every non-text
        // object (including explicit voids) verbatim.
        try {
            if(args.count>0 && typeof args[0]=="String" && args[0].length>=2 && args[0].length<=1600) {
                var original=args[0];
                var dst=global.IA13RenderValue(original);
                if(dst!="" && dst!=original) { args[0]=dst; changed=true; }
            }
        } catch(e) { global.IA13RenderError++; }
        var result;
        try {
            result=super.render(args*);
        } catch(e) {
            global.IA14RenderFailures++;
            global.IA13StatsTick=0;global.IA11Stats();
            // Never call the renderer a second time after a native failure:
            // it may have changed layout state before throwing.
            throw e;
        }
        if(changed) { global.IA11Applied++; global.IA13RenderApplied++; }
        global.IA11Stats();
        return result;
    }
}
global.IA13RendererClass=IA13TextRenderBase;
'''

EXTENDED=r'''
class IA13ExtendedParser extends global.IA13RealParser {
    function IA13ExtendedParser() {
        super.KAGParser();
        global.IA11Bind(this);
    }
}
global.IA13ParserClass=IA13ExtendedParser;
'''
