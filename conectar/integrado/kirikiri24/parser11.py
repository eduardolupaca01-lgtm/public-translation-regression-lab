"""Direct, presentation-only KAG parser adapter for engines with -startup.
No screen capture, overlays, asset changes, scenario reads or command generation.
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
    write(s.path/'renderer13.tjs',encode(RENDERER))
    write(s.path/'extended13.tjs',encode(EXTENDED))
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

def service(s):
    now=time.monotonic()
    for p in list((s.path/'text').glob('r*.rq'))[:64]:
        if not re.fullmatch(r'r[1-9]\d{0,8}\.rq',p.name) or not inside_regular(p,s.path):continue
        try:
            lines=s.read_input(p,8192).splitlines()
            if not lines or lines[-1]!='END':continue
            p.unlink()
            if len(lines)!=3 or lines[0] not in ('0','1','2'):continue
            src=lines[1];kind=lines[0];rich=kind=='2'
            parts=render_parts(src) if rich else ([(src,True)] if candidate(src,kind=='1') and not any(c in src for c in '[]\t') else None)
            if not parts or len(s.direct)>=8192:
                answer(p,'~')
                continue
            value=translated(s,parts,rich)
            if value is not None:
                answer(p,value);s.response_count+=1
                for fragment,use in parts:
                    if use:s.known.setdefault(fragment,fragment)
                continue
            for fragment,use in parts:
                if use:
                    s.known.setdefault(fragment,fragment)
                    if not valid_target(fragment,s.lookup(fragment)):
                        s.live.add(fragment,'kag-direct-render' if rich else 'kag-direct',high=True,urgent=True)
            s.direct[p]=(parts,now,rich);s.direct_scan.append(p)
        except (OSError,ValueError,UnicodeError):s.errors+=1
    # Walk fairly through late responses, including old lookahead. Keep them
    # for repeated display instead of deleting them after a synchronous miss.
    for _ in range(min(512,len(s.direct_scan))):
        p=s.direct_scan.popleft()
        parts,start,rich=s.direct[p]
        value=translated(s,parts,rich)
        if value is not None:
            answer(p,value)
            s.response_count+=1;del s.direct[p]
        elif now-start>180:
            answer(p,'~');del s.direct[p];s.direct_expired+=1
        else:s.direct_scan.append(p)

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
global.IA13LastWait=-1000;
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
    try { [global.IA13TagCalls,global.IA13Chars,global.IA13RenderBound,global.IA13RenderCalls,global.IA13RenderApplied,global.IA13RenderError,global.IA13Late,global.IA13MaxWait].save(global.IA11Path+"direct-stats.txt"); } catch(e) {}
};
global.IA13Poll=function(key,kind,st) {
    // A failed storage lookup may be cached by some TVP releases. Vary only
    // this own session path; never alter any game's storage caches.
    var path=global.IA11Path+"text/";
    for(var i=0;i<st.probe%12;i++) path+="./";
    st.probe++;
    var fn=path+st.name+".txt";
    var a=[];
    if(!global.Storages.isExistentStorage(fn)) {
        var now=global.System.getTickCount();
        if(st.probe<12 || now-st.lastRead<500) return "";
        st.lastRead=now;
        try { a.load(fn); } catch(e) { return ""; }
    } else a.load(fn);
    if(a.count!=1 || a[0]=="~" || a[0].length==0) {
        if(a.count==1 && a[0]=="~") { st.rejected=true; global.IA11Cache[key]=""; }
        return "";
    }
    if(kind!=2 && (a[0].indexOf("[")!=-1 || a[0].indexOf("]")!=-1)) return "";
    global.IA11Cache[key]=a[0];
    global.IA13Targets[a[0]]=true;
    if(st.missed) global.IA13Late++;
    return a[0];
};
global.IA11Get=function(src,kind) {
    var key=kind+":"+src;
    if(global.IA13Targets[src]===true) return src;
    if(kind==2 && src.indexOf("%")==-1 && src.indexOf("\\")==-1 && src.indexOf("$")==-1 && src.indexOf("&")==-1 && src.indexOf("#")==-1) {
        var plain=global.IA11Cache["0:"+src];
        if(plain!==void && plain!="" && plain.indexOf("%")==-1 && plain.indexOf("$")==-1 && plain.indexOf("&")==-1 && plain.indexOf("#")==-1) {
            global.IA11Hits++;
            return plain;
        }
    }
    if(global.IA11Cache[key]!==void) {
        global.IA11Hits++;
        return global.IA11Cache[key];
    }
    var st=global.IA13Pending[key];
    if(st===void) {
        if(global.IA11Serial>=30000) return "";
        var name="r"+(++global.IA11Serial);
        st=%[name:name,probe:0,missed:false,rejected:false,lastPoll:-1000,lastRead:-1000];
        global.IA13Pending[key]=st;
        [""+kind,src,"END"].save(global.IA11Path+"text/"+name+".rq");
    }
    var begin=global.System.getTickCount();
    var result="";
    if(begin-st.lastPoll>=12) {
        st.lastPoll=begin;
        result=global.IA13Poll(key,kind,st);
        if(result!="" || st.rejected) return result;
    }
    // A single wall-clock budget shared by all display calls. No per-line
    // waits during skip or burst parsing. Warm hits return without waiting.
    var limit=0;
    if(begin-global.IA13LastWait>=400) limit=kind==2?140:85;
    try { if(global.kag.skipMode!==void && global.kag.skipMode!=0) limit=0; } catch(e) {}
    if(limit>0) global.IA13LastWait=begin;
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
    return result;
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
global.IA11Bind=function(obj) {
    try {
        if(obj===void || obj===null || obj.getNextTag===void) return;
        var states=global.IA11States;
        for(var i=0;i<states.count;i++) if(states[i].obj===obj) return;
        if(states.count>=16) return;
        var st=%[obj:obj,old:obj.getNextTag,run:void,choice:false];
        obj.getNextTag=(global.IA11Next incontextof st);
        states.add(st);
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
    global.IA11Stats();
    try { global.IA11Timer.interval=global.IA11States.count>0 ? 600 : 150; } catch(e) {}
};
global.IA13RendererClass=void;
global.IA13ParserClass=void;
global.IA13TryRenderer=function() {
    var cls;
    try { cls=global.TextRenderBase; } catch(e) { return; }
    if(cls===void || cls===global.IA13RendererClass || cls===global.IA13RealRenderer) return;
    try {
        global.IA13RealRenderer=cls;
        global.Scripts.execStorage(global.IA11Path+"renderer13.tjs");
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
        global.Scripts.execStorage(global.IA11Path+"extended13.tjs");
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
    function IA13TextRenderBase() {
        super.TextRenderBase();
        global.IA13RenderBound++;
        try { ["renderer"].save(global.IA11Path+"bridge.ok"); } catch(e) {}
    }
    function render(str,autoIndent=0,diff=0,all=0,noResetDelay=false) {
        global.IA13RenderCalls++;
        var value=str;
        try {
            if(str!==void && typeof str=="String" && str.length>=2 && str.length<=1600) {
                var dst=global.IA13RenderValue(str);
                if(dst!="" && dst!=str) value=dst;
            }
        } catch(e) { global.IA13RenderError++; value=str; }
        var result=super.render(value,autoIndent,diff,all,noResetDelay);
        if(value!=str) { global.IA11Applied++; global.IA13RenderApplied++; }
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
