"""Run the KAG bridge in the official, unmodified open-source KiriKiriZ engine.
Only neutral user-created test dialogue is used; no game assets are uploaded.
"""
import os,sys,time,tempfile,subprocess,shutil,hashlib
from pathlib import Path
from native import Session
from kag import encode,decode
from winlaunch import clean_environment
class Neutral:
    def __init__(self):self.requests=[];self.delayed=None
    def add(self,s,origin,**kw):
        self.requests.append((s,origin))
        if s=='A new passage.' and self.delayed is None:self.delayed=time.monotonic()+.8
    def lookup(self,s):
        if s=='A new passage.':return 'Un nuevo pasaje.' if self.delayed and time.monotonic()>=self.delayed else None
        return {'Welcome, friend.':'Bienvenido, amigo.','Explore':'Explorar','Explore the forest':'Explorar el bosque','Return home':'Volver a casa'}.get(s)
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
        text='*start\r\nWelcome, friend.[p]\r\n[link target=*next]Explore[endlink]\r\nA new passage.[p]\r\n[iscript]\r\nvar marker = "not dialogue";\r\n[endscript]\r\n*next\r\n'
        (data/'neutral.ks').write_bytes(encode(text))
        display='[iscript]\nvar labels = ["", "1", "Explore the forest", "2", "Return home", "99", ""];\ndrawText(10, 5, labels[index+1], 0xffffff);\n[endscript]'
        (data/'custom.ks').write_bytes(encode(display))
        from PIL import Image
        (session.path/'graphics').mkdir()
        pic='a'*64+'.png'
        Image.new('RGBA',(900,60),(30,40,60,255)).save(session.path/'graphics'/pic)
        tools='b'*64+'.png'
        Image.new('RGBA',(106,37),(40,60,80,255)).save(session.path/'graphics'/tools)
        names=['neutral.png','yesnodialog_yesbutton.png','yesnodialog_nobutton.png']+[f'botan02_0{i}.png' for i in range(1,8)]
        (session.path/'graphics.map').write_bytes(encode('\r\n'.join(v for name in names for v in (name,tools if name.startswith('botan') else pic))))
        k=hashlib.sha256(b'Welcome, friend.').hexdigest()
        c=hashlib.sha256(b'Explore').hexdigest()
        cold=hashlib.sha256(b'A new passage.').hexdigest()
        # The standard -ovr evaluation and event dispatch are executed in a real
        # TJS interpreter. An initialized KAG-like fixture has the same callback
        # contract; where KAGParser is available, exercise the actual lexer too.
        ts='''class NeutralKag {
 var tagHandlers; var skipMode=0; var seenGraphic=""; var seenTarget=""; var current; var currentWithBack=false;
 function NeutralKag() { tagHandlers=%[]; tagHandlers.ch=function(elm) { return 0; }; current=%[numLinks:0, links:[]]; tagHandlers.button=function(elm) {
     global.kag.seenTarget=elm.target;
     var object=%[loadImages:function(path,key) { global.kag.seenGraphic=path; }];
     global.kag.current.links.add(%[graphic:elm.graphic,graphickey:void,object:object,target:elm.target]);
     global.kag.current.numLinks++;return 7;
 }; }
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
 if(global.kag.tagHandlers.ia24wait(elm)!=0) throw new Exception("requeue");
 var a=global.IA24Text("KEY_ONE",0);
 var b=global.IA24Text("KEY_TWO",1);
 if(a!="Bienvenido, amigo." || b!="Explorar") throw new Exception("translation; a="+a+"; b="+b+"; stage="+global.IA24Stage+"; detail="+global.IA24LastError);
 // Reload the same scenario 40 times: no new IPC, same result.
 for(var j=0;j<40;j++) if(global.kag.onConductorScenarioLoad("neutral.ks")!=result) throw new Exception("cache");
 global.kag.skipMode=4;
 var t0=System.getTickCount();
 var cold=global.IA24Text("KEY_COLD",0);
 var elapsed=System.getTickCount()-t0;
 if(cold!="A new passage." || elapsed>180) throw new Exception("cold fallback "+cold+" "+elapsed);
 if(global.IA24Text("missing",0,"00480069")!="Hi") throw new Exception("literal fallback");
 var until=System.getTickCount()+1350;
 while(System.getTickCount()<until) {}
 var later=global.IA24Text("KEY_COLD",0);
 if(later!="Un nuevo pasaje.") throw new Exception("late translation "+later);
 var menu=global.kag.onConductorScenarioLoad("custom.ks");
 if(menu.indexOf("global.IA24Display(labels[index+1])")==-1) throw new Exception("custom draw not intercepted");
 if(global.IA24Display("Explore the forest")!="Explorar el bosque") throw new Exception("custom display text");
 var win=new Window();
 var mainLayer=new Layer(win,null);
 mainLayer.setImageSize(1024,576);
 mainLayer.setSize(1024,576);
 global.IA24PaintHud(win,["1","IA Traductora | KIRIKIRI | F10"]);
 if(!global.IA24HudLayer.visible || global.IA24HudLayer.hitThreshold!=256 || global.IA24HudLayer.focusable) throw new Exception("hud badge");
 var small=global.IA24HudLayer.height;
 global.IA24PaintHud(win,["2","IA Traductora | KIRIKIRI | F10","Scene 1","Native 2"]);
 if(global.IA24HudLayer.height<=small || global.IA24HudLayer.left+global.IA24HudLayer.width>mainLayer.width) throw new Exception("hud expand");
 global.IA24PaintHud(win,["off"]);
 if(global.IA24HudLayer.visible) throw new Exception("hud hide");
 global.IA24ApplyImage(%[],"DYNAMIC_Menu.PNG",void);
 global.IA24ApplyImage(%[],"dynamic_menu.png",void);
 var button=%[];button.graphic="neutral.png";button.target="*route";
 if(global.kag.tagHandlers.button(button)!=7 || global.kag.seenGraphic.indexOf("graphics/")==-1 || global.kag.seenTarget!="*route" || button.graphic!="neutral.png" || global.kag.current.links[0].graphic!="neutral.png") throw new Exception("graphic handler "+global.kag.seenGraphic+" "+global.kag.seenTarget+" "+button.graphic);
 var realButton=new Layer(win,mainLayer);
 realButton.hitThreshold=64;
 global.kag.current.links[0].object=realButton;
 global.IA24RefreshLayer(global.kag.current);
 global.IA24RefreshLayer(global.kag.current);
 if(realButton.imageWidth!=900 || realButton.imageHeight!=60 || realButton.hitThreshold!=64 || global.kag.current.links[0].target!="*route" || global.IA24GraphicApplied!=2) throw new Exception("native pixels "+realButton.imageWidth+" "+global.IA24GraphicErrors);
 global.f=%[sysbtnimgs:[]];
 var row=[];
 for(var i=0;i<7;i++) {
     global.f.sysbtnimgs.add("botan02_0"+(i+1)+".png");
     var item=new Layer(win,mainLayer);
     item.setImageSize(106,37);
     row.add(item);
 }
 global.systembutton_object=%[foreButtons:row,backButtons:[]];
 var confirm=%[yesbutton:new Layer(win,mainLayer),nobutton:new Layer(win,mainLayer)];
 global.ImageDialogLayerPlugin_obj=%[forelayer:confirm,backlayer:void];
 global.IA24Menus();
 global.IA24Menus();
 if(global.IA24GraphicApplied!=11 || confirm.yesbutton.imageWidth!=900 || confirm.nobutton.imageWidth!=900) throw new Exception("tool or confirm "+global.IA24GraphicApplied);
 global.IA24Stats(true);
 ["NATIVE_OK",a,b,cold,later,elapsed].save(System.exePath+"neutral-result.txt");
} catch(e) {
 ["NATIVE_FAIL",e.message].save(System.exePath+"neutral-result.txt");
}
System.exit();
'''.replace('KEY_ONE',k).replace('KEY_TWO',c).replace('KEY_COLD',cold)
        (data/'startup.tjs').write_bytes(encode(ts))
        start=time.monotonic();proc=subprocess.Popen([str(engine),session.argument(compact=True),'-debugwin=no'],cwd=root,env=clean_environment())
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
            assert session.diagnostics()['handshake'] and session.diagnostics()['prepared']==2
            assert session.diagnostics()['indexed']==5
            assert session.diagnostics()['scene_cache_hits']==40
            assert session.diagnostics()['fallback']==1
            assert session.diagnostics()['applied']==4
            assert session.diagnostics()['graphics_applied']==11
            assert session.diagnostics()['graphics_errors']==0
            assert decode((session.path/'buttons.txt').read_bytes()).splitlines().count('dynamic_menu.png')==1
            assert session.diagnostics()['hud_ticks']>=2
            assert session.diagnostics()['hud_errors']==0
            print('KIRIKIRI_REAL_LAYER_F10_EXPAND_HIDE_AND_PNG_OK KIRIKIRI_TOOLBAR_AND_CONFIRM_9_OK',flush=True)
            assert (data/'neutral.ks').read_bytes()==encode(text)
            print('KIRIKIRI_REAL_TJS_CACHE_FAST_SKIP_FALLBACK_OK',session.diagnostics(),flush=True)
        finally:
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=10);session.close()
if __name__=='__main__':main()
