"""Direct, presentation-only KAG parser adapter for engines with -startup.
No screen capture, rendering, asset changes, scenario reads or command generation.
"""
import os, re, time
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
    s.direct={}
    write(s.path/'parser11.tjs',encode(PARSER.replace('__BASE__',s.relative)))
    # The game's default startup runs exactly once and its errors propagate.
    boot=BOOT.replace('__BASE__',s.relative)
    path=(s.path/'boot.tjs').absolute()
    write(path,encode(boot))
    if os.name=='nt':
        import ctypes
        buf=ctypes.create_unicode_buffer(32768)
        n=ctypes.windll.kernel32.GetShortPathNameW(str(path),buf,len(buf))
        if 0<n<len(buf):path=Path(buf.value)
    return '-startup='+path.as_posix()

def service(s):
    now=time.monotonic()
    for p in list((s.path/'text').glob('r*.rq'))[:32]:
        if not re.fullmatch(r'r[1-9]\d{0,8}\.rq',p.name) or not inside_regular(p,s.path):continue
        try:
            lines=s.read_input(p,8192).splitlines()
            if not lines or lines[-1]!='END':continue
            p.unlink()
            if len(lines)!=3 or lines[0] not in ('0','1'):continue
            src=lines[1];choice=lines[0]=='1'
            if not candidate(src,choice) or any(c in src for c in '[]\t') or len(s.direct)>=128:
                write(p.with_suffix('.txt'),encode('~'))
                continue
            s.known.setdefault(src,src)
            if not valid_target(src,s.lookup(src)):
                s.live.add(src,'kag-direct',high=True,urgent=True,force=True)
            s.direct[p]=(src,now)
        except (OSError,ValueError,UnicodeError):s.errors+=1
    for p,(src,start) in list(s.direct.items()):
        dst=s.lookup(src)
        if valid_target(src,dst):
            write(p.with_suffix('.txt'),encode(dst))
            s.response_count+=1;del s.direct[p]
        elif now-start>4:
            del s.direct[p]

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
global.IA11Serial=0;
global.IA11Applied=0;
global.IA11Choices=0;
global.IA11Miss=0;
global.IA11Errors=0;
global.IA11LastError="";
global.IA11Trace="";
global.IA11Hits=0;
global.IA11Wait=0;
global.IA11Stats=function() {
    try { [0,global.IA11Serial,global.IA11Applied,global.IA11Choices,global.IA11Miss,global.IA11Errors,global.IA11Hits,global.IA11Wait].save(global.IA11Path+"state.txt"); } catch(e) {}
};
global.IA11Get=function(src,choice) {
    var key=(choice?"c:":"t:")+src;
    if(global.IA11Cache[key]!==void) {
        global.IA11Hits++;
        return global.IA11Cache[key];
    }
    var path=global.IA11Path+"text/";
    var name="r"+(++global.IA11Serial);
    global.IA11Trace="0"; [choice?"1":"0",src,"END"].save(path+name+".rq");
    global.IA11Trace="1"; var begin=global.System.getTickCount();
    var nextPoll=begin;
    global.IA11Trace="2"; var limit=900;
    if(global.IA11Serial==1) limit=3000;
    try { if(global.kag.skipMode!==void && global.kag.skipMode!=0) limit=0; } catch(e) {}
    global.IA11Trace="3"; var result="";
    global.IA11Trace="4"; while(global.System.getTickCount()-begin<limit) {
        var now=global.System.getTickCount();
        if(now<nextPoll) continue;
        nextPoll=now+18;
        global.IA11Trace="5"; var fn=path+name+".txt";
        if(global.Storages.isExistentStorage(fn)) {
            global.IA11Trace="6"; var a=[];
            a.load(fn);
            global.IA11Trace="7"; if(a.count==1 && a[0]!="~" && a[0].length>0 && a[0].indexOf("[")==-1 && a[0].indexOf("]")==-1) result=a[0];
            global.IA11Trace="8"; if(global.IA11Serial<12000) global.IA11Cache[key]=result;
            break;
        }
        path+="./";
    }
    global.IA11Trace="9"; global.IA11Wait+=global.System.getTickCount()-begin;
    global.IA11Trace="10"; if(result=="") { global.IA11Miss++; global.IA11Stats(); }
    global.IA11Trace="11"; return result;
};
// Only the parser's current display token is changed. Keep its original cursor,
// dispatch order, voice, labels, links and branch destinations unchanged.
global.IA11Apply=function(st,t) {
    if(t===void || t===null) { st.run=void; st.choice=false; return; }
    if(t.tagname!="ch") {
        st.run=void;
        if(t.tagname=="link") st.choice=true;
        if(t.tagname=="endlink" || t.tagname=="endselect" || t.tagname=="p") st.choice=false;
        return;
    }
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
        global.IA11Trace="12"; var value=global.IA11Get(src,st.choice);
        global.IA11Trace="13"; if(value=="") return;
        global.IA11Trace="14"; st.run=%[src:src,dst:value,at:p,line:line,next:p];
    }
    global.IA11Trace="15"; var run=st.run;
    if(c.length==1) {
        global.IA11Trace="16"; var a=global.Math.floor(i*run.dst.length/src.length);
        var b=global.Math.floor((i+1)*run.dst.length/src.length);
        global.IA11Trace="17"; t.text=run.dst.substr(a,b-a);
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
    catch(e) { global.IA11LastError+=global.IA11Trace+" "+e.message+"; "; st.run=void; global.IA11Errors++; global.IA11Stats(); }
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
    try { global.IA11Timer.interval=global.IA11States.count>0 ? 600 : 150; } catch(e) {}
};
global.IA11Timer=new Timer(global.IA11Attach,"");
global.IA11Timer.interval=50;
global.IA11Timer.enabled=true;
["loaded"].save(global.IA11Path+"parser.ok");
'''
