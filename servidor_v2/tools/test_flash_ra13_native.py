#!/usr/bin/env python3
"""Actual Ruffle: transformed TextField + cold static symbol of our own fixture."""
import argparse,os,re,subprocess,sys,tempfile,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'worker'),str(ROOT/'tests')]
from flash_ra_runtime import Session,BridgeServer
from test_flash_ra05 import transition_fixture,SOURCE,TARGET
from PIL import Image,ImageChops,ImageDraw,ImageGrab
from test_flash_ra05_timeline import signature,window_rect

FIT_SOURCE="""import flash.display.Sprite;
import flash.text.TextField;
import flash.text.TextFormat;
import flash.text.TextFieldType;
import flash.events.Event;
class FitFixture extends Sprite {
 public static function main(){flash.Lib.current.addChild(new FitFixture());}
 public function new(){super();
  var t=new TextField();t.defaultTextFormat=new TextFormat("_sans",22,0xffffff);
  t.width=440;t.height=32;t.scaleX=.75;t.scaleY=.45;t.x=100;t.y=180;
  t.text="Open the door, please.";addChild(t);
  var input=new TextField();input.type=TextFieldType.INPUT;input.text="PRIVATE_INPUT";input.x=100;input.y=280;addChild(input);
  var started=flash.Lib.getTimer();var done=false;
  addEventListener(Event.ENTER_FRAME,function(_){
   if(!done&&flash.Lib.getTimer()-started>9000){
    done=true;var box=t.getBounds(t);
    var ok=t.text=="Abre la puerta, por favor."&&t.textHeight<=box.height+1&&Math.abs(t.scaleY-.45)<.01&&input.text=="PRIVATE_INPUT";
    flash.Lib.trace(ok?"RA11_NATIVE_FIT_PASS":"RA11_NATIVE_FIT_FAIL");
   }
   if(flash.Lib.getTimer()-started>11000)flash.Lib.fscommand("quit");
  });
 }
}
"""
def label_signature(im):
    """Observe the fixture's actual label region, not the adapter HUD.
    The fixture places its only colored symbol at (100,120), inside a
    240x60 rectangle in an 800x600 stage. The upper-right HUD is outside.
    Normalize only the visible client area of this Ruffle window.
    """
    im=im.convert('RGB')
    scale=min(im.width/800,im.height/600)
    left=(im.width-800*scale)/2;top=(im.height-600*scale)/2
    box=(round(left+75*scale),round(top+95*scale),round(left+350*scale),round(top+210*scale))
    return signature(im.crop(box))

def observer_negative_controls():
    blank=Image.new('RGB',(800,600))
    assert label_signature(blank) is None
    # A correctly colored but unrelated HUD must never qualify.
    wrong=blank.copy();ImageDraw.Draw(wrong).rectangle((400,45,650,100),fill=(31,237,137))
    assert label_signature(wrong) is None
    solid=blank.copy();ImageDraw.Draw(solid).rectangle((100,120,200,140),fill=(31,237,137))
    assert label_signature(solid) is None

def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);a=p.parse_args()
    ruffle=next((a.native/'ruffle-linux').rglob('ruffle'));haxe=next((a.native/'haxe').rglob('haxe'))
    adapter=(a.native/'package/adapter.swf').read_bytes()
    observer_negative_controls()
    with tempfile.TemporaryDirectory(prefix='ra11-native-') as d:
        base=Path(d);(base/'FitFixture.hx').write_text(FIT_SOURCE)
        subprocess.run([str(haxe),'-cp',str(base),'-main','FitFixture','--swf',str(base/'fit.swf'),'--swf-version','11','-D','swf-header=800:600:30:111111'],check=True,timeout=60)
        for scenario in ('dynamic','static','multiline'):
            static=scenario!='dynamic';multiline=scenario=='multiline'
            SOURCE[3]='Open the\ndoor' if multiline else 'Open the door'
            if multiline:TARGET[SOURCE[3]]='Abre la\npuerta'
            # Keep the real inference request pending until the independent
            # observer has obtained two stable, nonempty original frames.
            # This models a cold asynchronous translation deterministically.
            gate=threading.Event()
            requested=threading.Event()
            class Model:
                def translate(self,lang,text):
                    if text=='Open the door, please.':return 'Abre la puerta, por favor.'
                    if text in TARGET or (multiline and text in ('Open the','door')):
                        requested.set()
                        if not gate.wait(45):raise AssertionError('RA11_BASELINE_NOT_CAPTURED')
                        return {'Open the':'Abre la','door':'puerta'}[text] if multiline and text in ('Open the','door') else TARGET[text]
                    raise AssertionError('unexpected input')
            root=base/scenario;root.mkdir()
            original=transition_fixture(True,only=3) if static else (base/'fit.swf').read_bytes()
            (root/'main.swf').write_bytes(original)
            s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Model(),lambda *a:None)
            s.status['inventory_complete']=not multiline
            server=BridgeServer(s,root,'main.swf',adapter,'b'*64)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            url=f'http://127.0.0.1:{server.server_port}';private=url+'/'+('b'*64)
            xdg=root/'xdg';xdg.mkdir(mode=0o700)
            env={**os.environ,'LIBGL_ALWAYS_SOFTWARE':'1','WINIT_UNIX_BACKEND':'x11','XDG_RUNTIME_DIR':str(xdg),'RUST_LOG':'info'}
            env.pop('WAYLAND_DISPLAY',None)
            cmd=[str(ruffle),'--graphics','gl','--storage','memory','--no-gui','--width','800','--height','600','--tcp-connections','deny','--open-url-mode','deny','--base',private+'/game/','-Pbase='+url,'-Pticket='+('b'*64),'-Pentry=main.swf','-Pw=800','-Ph=600','-Pfps=30',private+'/adapter.swf']
            log=root/'renderer.log';proc=None
            try:
                with log.open('wb') as sink:
                    proc=subprocess.Popen(cmd,stdout=sink,stderr=subprocess.STDOUT,env=env)
                    launched=time.monotonic();deadline=launched+85 if multiline else launched+55
                    timer_samples=set();first_movie=None
                    passed=False;original_pixels=None;translated_pixels=None
                    original_last=None;original_stable=0;translated_last=None;translated_stable=0
                    window_seen=False;sample_count=0;baseline_released=False;last_sig=None
                    while time.monotonic()<deadline:
                        trace=log.read_bytes()[-65536:];report=s.report();v=report['presentation']
                        if multiline and v.get('startup_waiting')==1:timer_samples.add(v.get('startup_remaining'))
                        if report['status'].get('movie_requests',0) and first_movie is None:first_movie=time.monotonic()-launched
                        if static:
                            rect=window_rect('adapter.swf')
                            window_seen=window_seen or rect is not None
                            sig=label_signature(ImageGrab.grab(bbox=rect,xdisplay=os.environ['DISPLAY'])) if rect else None
                            last_sig=sig
                            if sig is not None:sample_count+=1
                            if not baseline_released:
                                # Hold translation until the original label
                                # is visibly present and the live request
                                # has actually reached the model.
                                if sig is not None and requested.is_set() and v.get('game_loaded') and v.get('static_applied',0)==0:
                                    if sig==original_last:original_stable+=1
                                    else:original_last=sig;original_stable=1
                                    if original_stable>=2:
                                        original_pixels=sig;baseline_released=True
                                        print('RA11_BASELINE_PIXELS',original_pixels,flush=True)
                                        gate.set()
                                else:original_last=None;original_stable=0
                            elif sig is not None and sig!=original_pixels and v.get('static_applied',0)>0 and v.get('static_active',0)>0:
                                if sig==translated_last:translated_stable+=1
                                else:translated_last=sig;translated_stable=1
                                if translated_stable>=2:
                                    translated_pixels=sig
                                    # The first visit must use live translation,
                                    # not a pretranslated SWF or a second load.
                                    assert s.status.get('static_replacements',0)==0
                                    assert s.status.get('movie_requests',0)==1
                                    assert s.memory.get('en',SOURCE[3])==TARGET[SOURCE[3]]
                                    assert translated_pixels!=original_pixels
                                    if multiline:
                                        assert s.status.get('static_alias_hits',0)==1,s.report()
                                        assert len(timer_samples-{None})>=3 and max(timer_samples-{None})>=20,timer_samples
                                        assert first_movie is not None and 23<=first_movie<=45,first_movie
                                        print('RA13_NATIVE_EXACT_ALIAS_AND_25S_PASS',round(first_movie,2),flush=True)
                                    print('RA11_TRANSLATED_PIXELS',translated_pixels,flush=True)
                                    passed=True;break
                            else:translated_last=None;translated_stable=0
                        else:
                            if b'RA11_NATIVE_FIT_FAIL' in trace:break
                            if b'RA11_NATIVE_FIT_PASS' in trace and v.get('applied',0)>=1:
                                passed=True;break
                        if proc.poll() is not None:break
                        time.sleep(.1)
                    if not passed:
                        print('RA11_PIXEL_OBSERVER',{'window_seen':window_seen,'samples':sample_count,'model_requested':requested.is_set(),'baseline_released':baseline_released,'original':original_pixels,'last':last_sig,'translated_stable':translated_stable},flush=True)
                        print('RA11_NATIVE_COUNTERS',s.report())
                        print(log.read_text(errors='replace').replace('b'*64,'[TICKET]').replace(str(root),'[FIXTURE]').replace(str(a.native),'[BUILD]')[-5000:])
                        raise AssertionError('RA11_STATIC_NATIVE_PIXELS' if static else 'RA11_NATIVE_FIT')
                    assert (root/'main.swf').read_bytes()==original
                    print('RA11_NATIVE_STATIC_FIRST_VISIT_PASS' if static else 'RA11_NATIVE_TRANSFORMED_FIELD_PASS')
            finally:
                gate.set()
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                server.shutdown();server.server_close();s.close()
if __name__=='__main__':main()
