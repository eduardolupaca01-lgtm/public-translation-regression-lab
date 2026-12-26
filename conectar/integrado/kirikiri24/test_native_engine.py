"""Run the KAG bridge in the official, unmodified open-source KiriKiriZ engine.
Only neutral user-created test dialogue is used; no game assets are uploaded.
"""
import os,sys,time,tempfile,subprocess,shutil,hashlib
from pathlib import Path
from native import Session
from kag import encode,decode
from winlaunch import clean_environment
class Neutral:
    def __init__(self):self.requests=[]
    def add(self,s,origin,**kw):self.requests.append((s,origin))
    def lookup(self,s):return {'Welcome, friend.':'Bienvenido, amigo.','Explore':'Explorar'}.get(s)
def main():
    original=Path(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix='ia-kag-engine-') as d:
        root=Path(d)/'Native test';root.mkdir()
        engine=root/'krkrz.exe';shutil.copy2(original,engine)
        # Stage official KAGParser plugin if included in distribution (optional).
        plug=next(original.parent.rglob('KAGParser.dll'),None)
        if plug:shutil.copy2(plug,root/plug.name)
        data=root/'data';data.mkdir()
        side=root/'IA Traductora'/'.local'/'KIRIKIRI';side.mkdir(parents=True)
        worker=Neutral();session=Session(side,worker,wait_enabled=True);session.start()
        text='*start\r\nWelcome, friend.[p]\r\n[link target=*next]Explore[endlink]\r\n[iscript]\r\nvar marker = "not dialogue";\r\n[endscript]\r\n*next\r\n'
        (data/'neutral.ks').write_bytes(encode(text))
        k=hashlib.sha256(b'Welcome, friend.').hexdigest()
        c=hashlib.sha256(b'Explore').hexdigest()
        # The standard -ovr evaluation and event dispatch are executed in a real
        # TJS interpreter. An initialized KAG-like fixture has the same callback
        # contract; where KAGParser is available, exercise the actual lexer too.
        ts='''class NeutralKag {
 var tagHandlers;
 function NeutralKag() { tagHandlers=%[]; tagHandlers.ch=function(elm) { return 0; }; }
 function onConductorScenarioLoad(name) { return true; }
}
global.kag=new NeutralKag();
Storages.addAutoPath(System.exePath+"data/");
try {
 var ovr=System.getArgument('-ovr');
 if(ovr!==void && ovr!='yes') Scripts.eval(ovr);
 var result=global.kag.onConductorScenarioLoad("neutral.ks");
 var check = (typeof result=="String" || typeof result=="string");
 if(!check || result.indexOf("ia24wait")==-1 || result.indexOf("var marker")==-1 || result.indexOf("target=*next")==-1) throw new Exception("scene; type="+typeof result+"; stage="+global.IA24Stage+"; detail="+global.IA24LastError+"; result="+result);
 var elm=%[]; elm.key="KEY_ONE";
 var begin=System.getTickCount();
 while(global.kag.tagHandlers.ia24wait(elm)==-5 && System.getTickCount()-begin<4000) {}
 var a=global.IA24Text("KEY_ONE",0);
 var b=global.IA24Text("KEY_TWO",1);
 if(a!="Bienvenido, amigo." || b!="Explorar") throw new Exception("translation; a="+a+"; b="+b+"; stage="+global.IA24Stage+"; detail="+global.IA24LastError);
 ["NATIVE_OK",a,b].save(System.exePath+"neutral-result.txt");
} catch(e) {
 ["NATIVE_FAIL",e.message].save(System.exePath+"neutral-result.txt");
}
System.exit();
'''.replace('KEY_ONE',k).replace('KEY_TWO',c)
        (data/'startup.tjs').write_bytes(encode(ts))
        start=time.monotonic();proc=subprocess.Popen([str(engine),session.argument(),'-debugwin=no'],cwd=root,env=clean_environment())
        try:
            while time.monotonic()-start<20 and not (root/'neutral-result.txt').exists() and proc.poll() is None:time.sleep(.05)
            result=root/'neutral-result.txt'
            if not result.exists():
                diag=session.diagnostics()
                # Include only neutral fixture debugging state.
                print('KAG_TEST_DIAG',diag,flush=True)
                raise AssertionError('KAG_ENGINE_DID_NOT_RUN')
            val=decode(result.read_bytes())
            session.step()
            if not val.startswith('NATIVE_OK'):
                for p in sorted(session.path.rglob('*')):
                    if p.is_file() and p.suffix in ('.ks','.map','.txt') and p.stat().st_size<4000:
                        print('NEUTRAL_DEBUG',p.name,repr(decode(p.read_bytes())),flush=True)
            assert val and val.startswith('NATIVE_OK'),(val,session.diagnostics())
            assert session.diagnostics()['handshake'] and session.diagnostics()['prepared']==1
            assert session.diagnostics()['indexed']==2
            assert (data/'neutral.ks').read_bytes()==encode(text)
            print('KIRIKIRI_REAL_TJS_NATIVE_SCENE_DIALOGUE_CHOICES_OK',session.diagnostics(),flush=True)
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=10);session.close()
if __name__=='__main__':main()
