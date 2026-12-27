"""Integration test for -startup and the KAG ch token contract, without any screen."""
from pathlib import Path
import os, time, sys, subprocess, shutil, tempfile, hashlib
from native import Session
from kag import encode,decode
from winlaunch import clean_environment

SOURCE=r'''
class NeutralParser {
    var curLineStr="",curPos=0,curLine=0;
    var tag=%[];
    function getNextTag() {
        if(curPos>=curLineStr.length) return void;
        tag.tagname="ch";
        tag.text=curLineStr.substr(curPos++,1);
        return tag;
    }
    function play(line) {
        curLineStr=line+"[p]"; curPos=0; curLine++;
        var out="";
        while(curPos<line.length) { var t=getNextTag(); out+=t.text; }
        return out;
    }
}
global.testWindow=new Window();
global.testLayer=new Layer(global.testWindow,null);
global.testLayer.setImageSize(480,240);
global.testLayer.setSize(480,240);
global.testWindow.visible=true;
global.kag=%[conductor:new NeutralParser(),skipMode:1];
// This neutral class models the documented TextRenderBase interface. The
// actual plugin-link path runs in the official interpreter, not a TJS mock.
class TextRenderBase {
    var last="",timing="";
    function TextRenderBase() {}
    function render(str,autoIndent,diff,all,noResetDelay) {
        last=str; timing=autoIndent+":"+diff+":"+all+":"+noResetDelay;
        global.testLayer.drawText(8,8,str,0xffffff);
        return true;
    }
}
Plugins.link("KAGParser.dll");
global.IA13InstallParser();
global.renderer=new global.TextRenderBase();
// Anticipate native parser/renderer choices; in the actual game the parser
// or renderer may traverse future visible lines while a scene is displayed.
global.IA11Get("Explore",1);
global.IA11Get("%b1Welcome, friend.%r",2);
global.IA11Get("A new passage.",0);
global.kag.skipMode=0;
global.checkOnce=function() {
    ["in-timer"].save(System.exePath+"tick.txt");
    global.checkTimer.enabled=false;
    try {
        var p=global.kag.conductor;
        var first=p.play("Welcome, friend.");
        var repeat=p.play("Welcome, friend.");
        var actual="",opt="",tags="";
        var rend=global.renderer.render("%b1Welcome, friend.%r",1,27,99,true);
        var rendered=global.renderer.last;
        var timing=global.renderer.timing;
        var multi=global.renderer.render("Welcome, friend.\r\nWelcome, friend.",0,15,0,false);
        var multiOk=global.renderer.last==first+"\r\n"+first && multi;
        // A previously missed translation must be reusable without resending.
        var late=p.play("A new passage.");
        var serial=global.IA11Serial;
        try {
            global.parser=new KAGParser();
            global.IA11Attach();
            global.parser.loadScenario("sample.ks");
            var inside=false;
            for(var j=0;j<120;j++) {
                var obj=global.parser.getNextTag();
                if(obj===void) break;
                if(obj.tagname=="ch") {
                    if(inside) opt+=obj.text; else actual+=obj.text;
                } else {
                    if(obj.tagname=="link") { inside=true; tags+=obj.target; }
                    if(obj.tagname=="endlink") inside=false;
                    tags+="/"+obj.tagname;
                }
            }
        } catch(err) { actual="ERR "+err.message; }
        global.kag.skipMode=1;
        var untouched=p.play("An unseen sentence.");
        var missed=p.play("An unseen sentence.");
        var duplicate=global.IA11Serial;
        for(var q=0;q<120;q++) p.play("An unseen sentence.");
        var same=global.IA11Serial==duplicate;
        global.IA13StatsTick=0;global.IA11Stats();
        ["OK",first,repeat,untouched,global.bootCount,actual,opt,tags,global.System.getArgument("-startup"),rendered,timing,rend,late,same,multiOk].save(System.exePath+"result.txt");
    } catch(e) { ["FAIL",e.message].save(System.exePath+"result.txt"); }
    System.exit();
};
try { global.bootCount++; } catch(e) { global.bootCount=1; }
global.checkTimer=new Timer(global.checkOnce,"");
global.checkTimer.interval=1500;
global.checkTimer.enabled=true;
'''
def run(original,worker,locale=None,archive=False):
    with tempfile.TemporaryDirectory(prefix='kiri-parser-') as d:
        root=Path(d)/'Parent with spaces'/'Nested folder'/'Game 日本語';root.mkdir(parents=True)
        library=next(original.parent.rglob("KAGParser.dll"))
        shutil.copy2(library,root/'KAGParser.dll')
        exe=root/'demo.exe';shutil.copy2(original,exe)
        files=[('startup.tjs',encode(SOURCE)),('sample.ks',encode('Welcome, friend.[p]\r\n[link target=*next]Explore[endlink]\r\n*next\r\n'))]
        if archive:
            from xp3 import write_patch
            source=root/'data.xp3'
            write_patch(source,files)
        else:
            data=root/'data';data.mkdir()
            for name,raw in files:(data/name).write_bytes(raw)
            source=data/'startup.tjs'
        before=hashlib.sha256(source.read_bytes()).hexdigest()
        side=root/'IA Traductora'/'.local'/'KIRIKIRI';side.mkdir(parents=True)
        session=Session(side,worker)
        arg=session.startup_arg();session.start()
        assert 'Parent with spaces/Nested folder/Game 日本語/IA Traductora/' in arg,arg
        proc=locale.spawn(exe,[arg,'-debugwin=no']) if locale else subprocess.Popen([str(exe),arg,'-debugwin=no'],cwd=root,env=clean_environment())
        try:
            result=root/'result.txt'
            for _ in range(230):
                if result.exists():break
                time.sleep(.05)
            time.sleep(.15)
            diag=session.diagnostics()
            print('KIRI_PARSER_STAGES',diag,proc.poll(),[p.name for p in root.iterdir()],flush=True)
            assert result.exists(),'KIRI_STARTUP'
            lines=decode(result.read_bytes()).splitlines()
            print('KIRI_NEUTRAL_DIAG',ascii(lines),flush=True)
            assert lines[0]=='OK' and lines[1]==lines[2] and lines[3]=='An unseen sentence.' and lines[4]=='1',lines
            assert lines[1]!='Welcome, friend.' and lines[1] and lines[1]==session.lookup('Welcome, friend.'),lines
            assert lines[5]==lines[1] and lines[6]==session.lookup('Explore') and lines[6]!='Explore',lines
            assert lines[7]=='/p*next/link/endlink/r',lines
            assert lines[8]==arg.split('=',1)[1],(lines[8],arg)
            print('KIRIKIRI_STARTUP_FULL_LONG_PATH_OK',flush=True)
            assert lines[9]=='%b1'+lines[1]+'%r' and lines[10]=='1:27:99:1' and lines[11]=='1',lines
            assert lines[12]==session.lookup('A new passage.') and lines[13]=='1' and lines[14]=='1',lines
            assert diag['handshake'] and diag['applied']>=7 and diag['scene_cache_hits']>=2 and diag['errors']==0,diag
            assert diag['choices']==1 and diag['fallback']>=1 and diag['renderer_bound']>=1 and diag['renderer_applied']==2,diag
            assert diag['renderer_errors']==0 and diag['ch_tokens']>0 and diag['late_hits']>=1 and diag['max_wait_ms']<=180,diag
            print('KIRI_RENDER_NATIVE_FORMAT_TIMING_LATE_DEDUPE_OK',flush=True)
            assert hashlib.sha256(source.read_bytes()).hexdigest()==before
            if archive:print('KIRIKIRI_ORIGINAL_XP3_STARTUP_UNCHANGED',flush=True)
            print('KIRI_STARTUP_DIRECT_CH_OK',ascii(lines),flush=True)
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=10);session.close()
if __name__=='__main__':
    from test_native_engine import Neutral
    if len(sys.argv)>2:
        from locale_compat import Locale
        helper=Locale(Path(sys.argv[2]))
        try:run(Path(sys.argv[1]),Neutral(),helper,archive=True)
        finally:helper.close()
    else:run(Path(sys.argv[1]),Neutral())
