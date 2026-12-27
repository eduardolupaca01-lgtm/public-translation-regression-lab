"""Actual public KAGParser storage + timer + complete native pages (neutral data)."""
from pathlib import Path
import sys, time, tempfile, subprocess, hashlib, shutil
from native import Session
from kag import decode,encode
from xp3 import write_patch
from winlaunch import clean_environment

SOURCE=r'''
global.win=new Window();
global.layer=new Layer(global.win,null);
global.layer.setImageSize(480,240);
global.layer.setSize(480,240);
global.win.visible=true;
Plugins.link("KAGParser.dll");
global.parser=new KAGParser();
global.parser.loadScenario("scene.ks");
global.IA11Attach();
global.play=function() {
    global.playTimer.enabled=false;
    try {
        var before=global.System.getTickCount(),out="",tags="",lines=0;
        for(var i=0;i<250;i++) {
            var tag=global.parser.getNextTag();
            if(tag===void) break;
            if(tag.tagname=="ch") out+=tag.text;
            else {
                tags+="/"+tag.tagname;
                if(tag.tagname=="r") out+="|";
                if(tag.tagname=="p") { lines++; if(lines==2) break; out+="||"; }
            }
        }
        var elapsed=global.System.getTickCount()-before;
        global.layer.drawText(8,8,out,0xffffff);
        global.IA13StatsTick=0;global.IA11Stats();
        ["OK",out,tags,elapsed,global.IA15Scans,global.IA15Loaded,global.IA15MapHits].save(System.exePath+"result.txt");
    } catch(e) { ["FAIL",e.message].save(System.exePath+"result.txt"); }
    System.exit();
};
global.playTimer=new Timer(global.play,"");
global.playTimer.interval=1700;
global.playTimer.enabled=true;
'''
SCENE='First neutral line.[r]Second neutral line.[r]Third neutral line.[p]\r\nA new chapter begins.[p]\r\n'
TRANSLATIONS={'First neutral line.':'Primera linea neutral.','Second neutral line.':'Segunda linea neutral.','Third neutral line.':'Tercera linea neutral.','A new chapter begins.':'Comienza otro capitulo.'}
class Delayed:
    def __init__(self):self.requests={}
    def add(self,s,origin,**kw):self.requests.setdefault(s,time.monotonic()+.15+.10*len(self.requests))
    def lookup(self,s):return TRANSLATIONS.get(s) if time.monotonic()>self.requests.get(s,float('inf')) else None

def run(engine,locale=None):
    with tempfile.TemporaryDirectory(prefix='kiri-pages-') as d:
        root=Path(d)/'Game with spaces';root.mkdir()
        shutil.copy2(next(engine.parent.rglob('KAGParser.dll')),root/'KAGParser.dll')
        exe=root/'demo.exe';shutil.copy2(engine,exe)
        archive=root/'data.xp3';write_patch(archive,[('startup.tjs',encode(SOURCE)),('scene.ks',encode(SCENE))])
        before=hashlib.sha256(archive.read_bytes()).hexdigest()
        side=root/'IA Traductora'/'.local'/'KIRIKIRI';side.mkdir(parents=True)
        session=Session(side,Delayed());arg=session.startup_arg();session.start()
        proc=locale.spawn(exe,[arg,'-debugwin=no']) if locale else subprocess.Popen([str(exe),arg,'-debugwin=no'],cwd=root,env=clean_environment())
        try:
            result=root/'result.txt'
            for _ in range(220):
                if result.exists():break
                time.sleep(.05)
            time.sleep(.15)
            diag=session.diagnostics()
            assert result.exists(),diag
            lines=decode(result.read_bytes()).splitlines()
            print('KIRI_PREFETCH_REAL_PARSER',lines,diag,flush=True)
            assert lines[0]=='OK',lines
            assert all(dst in lines[1] for dst in TRANSLATIONS.values()),lines
            assert all(src not in lines[1] for src in TRANSLATIONS),lines
            assert int(lines[3])<150 and int(lines[4])>=1 and int(lines[5])>=4 and int(lines[6])>=4,lines
            assert diag['storage_scenes']>=1 and diag['bulk_published']>=4 and diag['errors']==0 and diag['ipc_errors']==0,diag
            assert hashlib.sha256(archive.read_bytes()).hexdigest()==before
            print('KIRI_COMPLETE_THREE_LINE_PAGE_WARM_NATIVE_UNCHANGED_OK',flush=True)
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=10);session.close()
if __name__=='__main__':run(Path(sys.argv[1]))
