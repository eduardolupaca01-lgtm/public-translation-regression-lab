#!/usr/bin/env python3
"""Native Ruffle: partial mixed static symbol upgraded in the same region."""
import argparse,hashlib,os,subprocess,sys,tempfile,threading,time
from pathlib import Path
from PIL import Image,ImageChops,ImageGrab
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'worker'),str(ROOT/'tests')]
from test_flash_ra16 import live_fixture,TARGET
from test_flash_ra05_timeline import window_rect
from test_flash_ra06 import all_styles
from flash_ra_runtime import Session,BridgeServer

def signature(im):
    im=im.convert('RGB');scale=min(im.width/800,im.height/600)
    x=(im.width-800*scale)/2;y=(im.height-600*scale)/2
    roi=im.crop((round(x+90*scale),round(y+310*scale),round(x+440*scale),round(y+410*scale)))
    r,g,b=roi.split()
    green=ImageChops.multiply(ImageChops.multiply(r.point(lambda n:255 if n<90 else 0),g.point(lambda n:255 if n>170 else 0)),b.point(lambda n:255 if n<90 else 0))
    white=ImageChops.multiply(ImageChops.multiply(r.point(lambda n:255 if n>180 else 0),g.point(lambda n:255 if n>180 else 0)),b.point(lambda n:255 if n>180 else 0))
    if green.histogram()[255]<30 or white.histogram()[255]<30:return None
    return (hashlib.sha256(green.tobytes()).hexdigest(),hashlib.sha256(white.tobytes()).hexdigest())
def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);a=p.parse_args()
    ruffle=next((a.native/'ruffle-linux').rglob('ruffle'))
    adapter=(a.native/'package/adapter.swf').read_bytes()
    with tempfile.TemporaryDirectory(prefix='ra16-mixed-') as d:
        base=Path(d);original=live_fixture()
        def run(name,reference=None):
            root=base/name;root.mkdir();(root/'main.swf').write_bytes(original)
            gate=threading.Event();requested=threading.Event()
            class Model:
                def translate(self,lang,source):
                    if source not in TARGET:raise AssertionError('unexpected synthetic source')
                    requested.set()
                    if not gate.wait(30):raise AssertionError('baseline')
                    return TARGET[source]
            s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Model(),lambda *a:None)
            s.status['inventory_complete']=True;s.memory.put('en','Start','Inicio')
            if reference is None:s.memory.put('en','Open the door','Abre la puerta')
            server=BridgeServer(s,root,'main.swf',adapter,'b'*64)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            url=f'http://127.0.0.1:{server.server_port}';private=url+'/'+('b'*64)
            xdg=root/'xdg';xdg.mkdir(mode=0o700)
            env={**os.environ,'LIBGL_ALWAYS_SOFTWARE':'1','WINIT_UNIX_BACKEND':'x11','RUST_LOG':'info','XDG_RUNTIME_DIR':str(xdg)}
            env.pop('WAYLAND_DISPLAY',None)
            cmd=[str(ruffle),'--graphics','gl','--storage','memory','--no-gui','--width','800','--height','600','--tcp-connections','deny','--open-url-mode','deny','--base',private+'/game/','-Pbase='+url,'-Pticket='+('b'*64),'-Pentry=main.swf','-Pw=800','-Ph=600','-Pfps=25',private+'/adapter.swf']
            log=root/'renderer.log';proc=None
            baseline=None;last=None;stable=0;seen=set()
            try:
                with log.open('wb') as sink:
                    proc=subprocess.Popen(cmd,stdout=sink,stderr=subprocess.STDOUT,env=env)
                    deadline=time.monotonic()+50
                    while time.monotonic()<deadline:
                        report=s.report();v=report['presentation'];rect=window_rect('adapter.swf')
                        sig=signature(ImageGrab.grab(bbox=rect,xdisplay=os.environ['DISPLAY'])) if rect else None
                        if sig==last and sig is not None:stable+=1
                        else:last=sig;stable=1 if sig else 0
                        if sig:seen.add(sig)
                        if reference is None:
                            if stable>=3 and v.get('game_loaded') and report['status'].get('static_native_already_translated',0)>0:
                                assert report['status'].get('static_replacements')==1
                                assert v.get('mixed_applied',0)==0
                                print('RA16_FULL_REFERENCE',sig,flush=True);return sig
                        elif not gate.is_set() and requested.is_set() and stable>=3 and v.get('game_loaded'):
                            assert sig!=reference
                            baseline=sig;gate.set();print('RA16_PARTIAL_BASELINE',sig,flush=True)
                        elif gate.is_set() and stable>=3 and sig==reference and v.get('mixed_applied',0)>0 and v.get('static_active',0)>0:
                            assert baseline and baseline!=sig
                            assert baseline[0]==sig[0],'unchanged color group changed pixels'
                            assert report['status']['mixed_groups_applied']==1
                            assert report['status']['movie_requests']==1 and report['status']['static_replacements']==1
                            assert (root/'main.swf').read_bytes()==original
                            print('RA16_NATIVE_PARTIAL_MIXED_PIXELS_PASS',sig,flush=True);return sig
                        if proc.poll() is not None:break
                        time.sleep(.15)
                    print('RA16_MIXED_COUNTERS',s.report(),'baseline',baseline,'seen',list(seen)[:12],flush=True)
                    print(log.read_text(errors='replace').replace('b'*64,'[TICKET]').replace(str(root),'[FIXTURE]').replace(str(a.native),'[BUILD]')[-6000:])
                    raise AssertionError('RA16_NATIVE_MIXED_PIXELS_NOT_PROVEN')
            finally:
                gate.set()
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                server.shutdown();server.server_close();s.close()
        reference=run('reference');run('partial',reference)
if __name__=='__main__':main()
