#!/usr/bin/env python3
"""Actual Ruffle: transformed TextField + cold static symbol of our own fixture."""
import argparse,os,re,subprocess,sys,tempfile,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'worker'),str(ROOT/'tests')]
from flash_ra_runtime import Session,BridgeServer
from test_flash_ra05 import transition_fixture,SOURCE,TARGET
from PIL import ImageGrab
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
def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);a=p.parse_args()
    ruffle=next((a.native/'ruffle-linux').rglob('ruffle'));haxe=next((a.native/'haxe').rglob('haxe'))
    adapter=(a.native/'package/adapter.swf').read_bytes()
    with tempfile.TemporaryDirectory(prefix='ra11-native-') as d:
        base=Path(d);(base/'FitFixture.hx').write_text(FIT_SOURCE)
        subprocess.run([str(haxe),'-cp',str(base),'-main','FitFixture','--swf',str(base/'fit.swf'),'--swf-version','11','-D','swf-header=800:600:30:111111'],check=True,timeout=60)
        class Model:
            def translate(self,lang,text):
                if text=='Open the door, please.':return 'Abre la puerta, por favor.'
                if text in TARGET:return TARGET[text]
                raise AssertionError('unexpected input')
        for static in (False,True):
            root=base/('static' if static else 'dynamic');root.mkdir()
            original=transition_fixture(True,only=3) if static else (base/'fit.swf').read_bytes()
            (root/'main.swf').write_bytes(original)
            s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Model(),lambda *a:None)
            s.status['inventory_complete']=True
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
                    deadline=time.monotonic()+45
                    passed=False;original_pixels=None;translated_pixels=None
                    while time.monotonic()<deadline:
                        trace=log.read_bytes()[-65536:];v=s.report()['presentation']
                        if static:
                            rect=window_rect('adapter.swf')
                            sig=signature(ImageGrab.grab(bbox=rect,xdisplay=os.environ['DISPLAY'])) if rect else None
                            if v.get('static_applied',0)==0 and sig:original_pixels=sig
                            if v.get('static_applied',0)>0 and v.get('static_active',0)>0 and sig:translated_pixels=sig
                            if original_pixels and translated_pixels and original_pixels!=translated_pixels:
                                assert s.status.get('static_replacements',0)==0
                                passed=True;break
                        else:
                            if b'RA11_NATIVE_FIT_FAIL' in trace:break
                            if b'RA11_NATIVE_FIT_PASS' in trace and v.get('applied',0)>=1:
                                passed=True;break
                        if proc.poll() is not None:break
                        time.sleep(.1)
                    if not passed:
                        print('RA11_NATIVE_COUNTERS',s.report())
                        print(log.read_text(errors='replace').replace('b'*64,'[TICKET]').replace(str(root),'[FIXTURE]').replace(str(a.native),'[BUILD]')[-5000:])
                        raise AssertionError('RA11_STATIC_NATIVE_PIXELS' if static else 'RA11_NATIVE_FIT')
                    assert (root/'main.swf').read_bytes()==original
                    print('RA11_NATIVE_STATIC_FIRST_VISIT_PASS' if static else 'RA11_NATIVE_TRANSFORMED_FIELD_PASS')
            finally:
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                server.shutdown();server.server_close();s.close()
if __name__=='__main__':main()
