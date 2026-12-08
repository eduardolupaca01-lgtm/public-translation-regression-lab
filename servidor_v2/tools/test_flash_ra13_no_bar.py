#!/usr/bin/env python3
"""Native RA13: tight field, unchanged source and timeline, no floating bar."""
import argparse,os,subprocess,sys,tempfile,threading,time
from pathlib import Path
from PIL import ImageGrab
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'worker'),str(ROOT/'tests')]
from flash_ra_runtime import Session,BridgeServer
from test_flash_ra05_timeline import window_rect
SOURCE='Go now'
TARGET='Por favor, abre inmediatamente la puerta principal.'
FIXTURE="""import flash.display.Sprite;
import flash.text.TextField;
import flash.text.TextFormat;
import flash.events.Event;
class CaptionFixture extends Sprite {
 public static function main(){flash.Lib.current.addChild(new CaptionFixture());}
 public function new(){super();
  graphics.beginFill(0x000000);graphics.drawRect(0,0,800,600);graphics.endFill();
  var t=new TextField();t.defaultTextFormat=new TextFormat("_sans",12,0xffffff);t.width=45;t.height=18;t.x=90;t.y=180;t.text="Go now";addChild(t);
  var start=flash.Lib.getTimer();var ticks=0;var reported=false;var original=t.htmlText;
  addEventListener(Event.ENTER_FRAME,function(_){
   if(t.text=="Go now"&&t.htmlText==original)ticks++;
   if(!reported&&flash.Lib.getTimer()-start>8500){reported=true;flash.Lib.trace(ticks>20&&t.text=="Go now"&&t.htmlText==original?"RA12_SOURCE_AND_TIMELINE_PASS":"RA12_SOURCE_AND_TIMELINE_FAIL");}
   if(flash.Lib.getTimer()-start>11000)flash.Lib.fscommand("quit");
  });
 }
}
"""
def pixels(im):
    im=im.convert('RGB');scale=min(im.width/800,im.height/600)
    x=(im.width-800*scale)/2;y=(im.height-600*scale)/2
    roi=im.crop((round(x+80*scale),round(y+470*scale),round(x+720*scale),round(y+580*scale)))
    return sum(1 for r,g,b in roi.getdata() if r>=205 and g>=205 and b>=205)
def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);a=p.parse_args()
    ruffle=next((a.native/'ruffle-linux').rglob('ruffle'));haxe=next((a.native/'haxe').rglob('haxe'))
    with tempfile.TemporaryDirectory(prefix='flash-ra12-caption-') as d:
        root=Path(d);(root/'CaptionFixture.hx').write_text(FIXTURE)
        subprocess.run([str(haxe),'-cp',str(root),'-main','CaptionFixture','--swf',str(root/'main.swf'),'--swf-version','11','-D','swf-header=800:600:30:000000'],check=True,timeout=60)
        original=(root/'main.swf').read_bytes();gate=threading.Event();requested=threading.Event()
        class Model:
            def translate(self,lang,source):
                if source!=SOURCE:raise AssertionError('unknown')
                requested.set()
                if not gate.wait(25):raise AssertionError('baseline')
                return TARGET
        s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Model(),lambda *a:None)
        s.status['inventory_complete']=True
        server=BridgeServer(s,root,'main.swf',(a.native/'package/adapter.swf').read_bytes(),'b'*64)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}';private=url+'/'+('b'*64)
        xdg=root/'xdg';xdg.mkdir(mode=0o700)
        env={**os.environ,'LIBGL_ALWAYS_SOFTWARE':'1','WINIT_UNIX_BACKEND':'x11','XDG_RUNTIME_DIR':str(xdg),'RUST_LOG':'info'};env.pop('WAYLAND_DISPLAY',None)
        cmd=[str(ruffle),'--graphics','gl','--storage','memory','--no-gui','--width','800','--height','600','--tcp-connections','deny','--open-url-mode','deny','--base',private+'/game/','-Pbase='+url,'-Pticket='+('b'*64),'-Pentry=main.swf','-Pw=800','-Ph=600','-Pfps=30',private+'/adapter.swf']
        log=root/'renderer.log';proc=None
        try:
            with log.open('wb') as sink:
                proc=subprocess.Popen(cmd,stdout=sink,stderr=subprocess.STDOUT,env=env)
                deadline=time.monotonic()+45;baseline=None;painted=0;stable=0
                while time.monotonic()<deadline:
                    trace=log.read_bytes()[-65536:];v=s.report()['presentation']
                    rect=window_rect('adapter.swf')
                    n=pixels(ImageGrab.grab(bbox=rect,xdisplay=os.environ['DISPLAY'])) if rect else None
                    if baseline is None and n is not None and requested.is_set() and v.get('game_loaded') and v.get('caption_applied',0)==0:
                        baseline=n;assert baseline<20;gate.set()
                    if baseline is not None and n is not None and n<=baseline+20 and v.get('clipped',0)>0:
                        stable+=1;painted=max(painted,n)
                    else:stable=0
                    if baseline is not None and n is not None and n>baseline+100:raise AssertionError('RA13_FLOATING_BAR_PRESENT')
                    if b'RA12_SOURCE_AND_TIMELINE_FAIL' in trace:break
                    if b'RA12_SOURCE_AND_TIMELINE_PASS' in trace and stable>=2:
                        assert s.memory.get('en',SOURCE)==TARGET
                        assert v.get('applied',0)==0 and v.get('caption_applied',0)==0 and v.get('clipped',0)>=1
                        assert (root/'main.swf').read_bytes()==original
                        print('RA13_NATIVE_NO_FLOATING_BAR_SOURCE_TIMELINE_PASS',baseline,painted,flush=True);return
                    if proc.poll() is not None:break
                    time.sleep(.15)
                print('RA12_CAPTION_COUNTERS',s.report(),baseline,painted)
                print(log.read_text(errors='replace').replace('b'*64,'[TICKET]').replace(str(root),'[FIXTURE]')[-5000:])
                raise AssertionError('RA13_NATIVE_NO_BAR_NOT_PROVEN')
        finally:
            gate.set()
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
            server.shutdown();server.server_close();s.close()
if __name__=='__main__':main()
