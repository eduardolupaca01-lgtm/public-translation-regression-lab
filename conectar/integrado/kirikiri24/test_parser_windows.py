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
    function onScenarioLoad(name) { return "Explore the forest.[p]\r\n[iscript]\r\nvar marker = 1;\r\n[endscript]"; }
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
    var last="",timing="",ctor="",argc=0,argsOk=false;
    function TextRenderBase(args*) {
        if(args.count!=2) throw "Invalid argument count";
        ctor=args[0]+":"+args[1];
    }
    function render(args*) {
        // Emulate native strict arity, unlike a permissive TJS 5-arg mock.
        if(args.count!=1 && args.count!=2 && args.count!=5 && args.count!=7) throw "Invalid argument count";
        argc=args.count;
        last=args[0];
        if(argc==5) timing=args[1]+":"+args[2]+":"+args[3]+":"+args[4];
        if(argc==7) argsOk=args[1]===global.marker && args[2]===void && args[3]==77 && args[4]=="x" && args[5]==101 && args[6]==false;
        if(argc==2) argsOk=args[1]===global.marker;
        global.testLayer.drawText(8,8,last,0xffffff);
        return true;
    }
}
Plugins.link("KAGParser.dll");
global.IA13InstallParser();
global.marker=%[value:77];
global.renderer=new global.TextRenderBase(17,"native");
global.IA11Attach();
global.originalScene=global.kag.conductor.onScenarioLoad("neutral.ks");
// Anticipate native parser/renderer choices; in the actual game the parser
// or renderer may traverse future visible lines while a scene is displayed.
global.IA11Get("Explore",1);
global.IA11Get("A new passage.",0);
global.kag.skipMode=0;
global.checkOnce=function() {
    ["in-timer"].save(System.exePath+"tick.txt");
    global.checkTimer.enabled=false;
    try {
        var p=global.kag.conductor;
        var cold=p.play("A quiet river.");
        var first=p.play("Welcome, friend.");
        var repeat=p.play("Welcome, friend.");
        var actual="",opt="",tags="";
        var rend=global.renderer.render("%b1Welcome, friend.%r",1,27,99,true);
        var rendered=global.renderer.last;
        var timing=global.renderer.timing;
        var multi=global.renderer.render("Welcome, friend.\r\nWelcome, friend.",0,15,0,false);
        var multiOk=global.renderer.last==first+"\r\n"+first && multi;
        var arity1=global.renderer.render("Welcome, friend.") && global.renderer.argc==1 && global.renderer.last==first;
        var arity2=global.renderer.render("Welcome, friend.",global.marker) && global.renderer.argc==2 && global.renderer.argsOk && global.renderer.last==first;
        var arity7=global.renderer.render("Welcome, friend.",global.marker,void,77,"x",101,false) && global.renderer.argc==7 && global.renderer.argsOk && global.renderer.last==first;
        var ctorOk=global.renderer.ctor=="17:native";
        var sceneOk=global.originalScene=="Explore the forest.[p]\r\n[iscript]\r\nvar marker = 1;\r\n[endscript]";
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
        ["OK",first,repeat,untouched,global.bootCount,actual,opt,tags,global.System.getArgument("-startup"),rendered,timing,rend,late,same,multiOk,cold,arity1,arity2,arity7,ctorOk,sceneOk].save(System.exePath+"result.txt");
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
            assert lines[15]==session.lookup('A quiet river.') and lines[15]!='A quiet river.' and lines[16:21]==['1']*5,lines
            assert diag['handshake'] and diag['applied']>=11 and diag['scene_cache_hits']>=2 and diag['errors']==0,diag
            assert diag['choices']==1 and diag['fallback']>=1 and diag['renderer_bound']>=1 and diag['renderer_applied']==5,diag
            assert diag['renderer_errors']==0 and diag['ch_tokens']>0 and diag['late_hits']>=1 and diag['max_wait_ms']<=2600,diag
            assert diag['render_min_args']==1 and diag['render_max_args']==7 and diag['render_native_failures']==0 and diag['direct_scenes']>=1,diag
            print('KIRI_STRICT_NATIVE_ARITY_1_2_5_7_COLD_FIRST_DIALOGUE_OK',flush=True)
            assert hashlib.sha256(source.read_bytes()).hexdigest()==before
            if archive:print('KIRIKIRI_ORIGINAL_XP3_STARTUP_UNCHANGED',flush=True)
            print('KIRI_STARTUP_DIRECT_CH_OK',ascii(lines),flush=True)
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=10);session.close()
if __name__=='__main__':
    from test_native_engine import Neutral
    class ColdNeutral(Neutral):
        def __init__(self):super().__init__();self.cold=None
        def add(self,s,origin,**kw):
            super().add(s,origin,**kw)
            if s=='A quiet river.' and self.cold is None:self.cold=time.monotonic()+.42
        def lookup(self,s):
            if s=='A quiet river.':return 'Un rio tranquilo.' if self.cold and time.monotonic()>=self.cold else None
            return super().lookup(s)
    if len(sys.argv)>2:
        from locale_compat import Locale
        helper=Locale(Path(sys.argv[2]))
        try:run(Path(sys.argv[1]),ColdNeutral(),helper,archive=True)
        finally:helper.close()
    else:run(Path(sys.argv[1]),ColdNeutral())
