"""Integration test for -startup and the KAG ch token contract, without any screen."""
from pathlib import Path
import os, time, sys, subprocess, shutil, tempfile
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
global.kag=%[conductor:new NeutralParser(),skipMode:0];
global.checkOnce=function() {
    ["in-timer"].save(System.exePath+"tick.txt");
    global.checkTimer.enabled=false;
    try {
        var p=global.kag.conductor;
        var first=p.play("Welcome, friend.");
        var repeat=p.play("Welcome, friend.");
        var actual="",opt="",tags="";
        try {
            Plugins.link("KAGParser.dll");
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
        ["OK",first,repeat,untouched,global.bootCount,actual,opt,tags].save(System.exePath+"result.txt");
    } catch(e) { ["FAIL",e.message].save(System.exePath+"result.txt"); }
    System.exit();
};
if(global.bootCount===void) global.bootCount=0;
global.bootCount++;
global.checkTimer=new Timer(global.checkOnce,"");
global.checkTimer.interval=500;
global.checkTimer.enabled=true;
'''
def run(original,worker,locale=None):
    with tempfile.TemporaryDirectory(prefix='kiri-parser-') as d:
        root=Path(d)/'Parser test';root.mkdir()
        library=next(original.parent.rglob("KAGParser.dll"))
        shutil.copy2(library,root/'KAGParser.dll')
        exe=root/'demo.exe';shutil.copy2(original,exe)
        data=root/'data';data.mkdir()
        (data/'sample.ks').write_bytes(encode('Welcome, friend.[p]\r\n[link target=*next]Explore[endlink]\r\n*next\r\n'))
        source=data/'startup.tjs';source.write_bytes(encode(SOURCE))
        side=root/'IA Traductora'/'.local'/'KIRIKIRI';side.mkdir(parents=True)
        session=Session(side,worker)
        arg=session.startup_arg();session.start()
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
            print('KIRI_NEUTRAL_DIAG',lines,flush=True)
            assert lines[0]=='OK' and lines[1]==lines[2] and lines[3]=='An unseen sentence.' and lines[4]=='1',lines
            assert lines[1]!='Welcome, friend.' and lines[1] and lines[1]==session.lookup('Welcome, friend.'),lines
            assert lines[5]==lines[1] and lines[6]==session.lookup('Explore') and lines[6]!='Explore',lines
            assert lines[7]=='/p*next/link/endlink/r',lines
            assert diag['handshake'] and diag['applied']==4 and diag['scene_cache_hits']==2 and diag['errors']==0
            assert diag['choices']==1 and diag['fallback']==1
            assert source.read_bytes()==encode(SOURCE)
            print('KIRI_STARTUP_DIRECT_CH_OK',lines,flush=True)
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=10);session.close()
if __name__=='__main__':
    from test_native_engine import Neutral
    run(Path(sys.argv[1]),Neutral())
