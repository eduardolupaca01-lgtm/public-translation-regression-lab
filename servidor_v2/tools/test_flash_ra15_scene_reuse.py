#!/usr/bin/env python3
"""Real native AVM2 regression: different glyphs in the same timeline object.
Compare independently rendered translated reference masks, not counters alone.
"""
import argparse,os,struct,subprocess,sys,tempfile,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'worker'),str(ROOT/'tests')]
from flash_ra_runtime import Session,BridgeServer
from flash_ra_static import rectangle,records,tag
from test_flash_ra05 import transition_fixture,SOURCE,TARGET
from test_flash_ra13_native import label_signature,observer_negative_controls
from test_flash_ra05_timeline import window_rect
from test_flash_ra03 import bitpack
from PIL import ImageGrab

def movie(sequence,hold=125):
    raw=transition_fixture(True)
    _,pos=rectangle(raw,8);pos+=4
    out=bytearray(raw[:pos])
    struct.pack_into('<H',out,pos-4,25*256)
    frames=1 if len(sequence)==1 else len(sequence)*hold
    struct.pack_into('<H',out,pos-2,frames)
    for code,start,end,_ in records(raw,pos):
        if code not in (0,1,26):out.extend(raw[start:end])
    matrix=bitpack([(0,1),(0,1),(14,5),(2000,14),(2400,14)])
    for i,ident in enumerate(sequence):
        # Keep depth 1 and matrix identical. Replace the character, not the
        # display-list object. Ruffle Text::replace_with changes shared glyphs.
        flags=b'\x06' if i==0 else b'\x07'
        out.extend(tag(26,flags+struct.pack('<HH',1,ident)+matrix))
        out.extend(tag(1,b'')*(1 if len(sequence)==1 else hold))
    out.extend(tag(0,b''));struct.pack_into('<I',out,4,len(out))
    return bytes(out)

def main():
    p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);a=p.parse_args()
    ruffle=next((a.native/'ruffle-linux').rglob('ruffle'))
    adapter=(a.native/'package/adapter.swf').read_bytes()
    observer_negative_controls()
    with tempfile.TemporaryDirectory(prefix='ra15-reused-static-') as d:
        base=Path(d)
        def run(name,sequence,expected=None):
            root=base/name;root.mkdir()
            original=movie(sequence);(root/'main.swf').write_bytes(original)
            requested=threading.Event();gate=threading.Event()
            if expected is not None:gate.set()
            class Model:
                def translate(self,lang,text):
                    if text not in TARGET:raise AssertionError('unexpected synthetic source')
                    requested.set()
                    if not gate.wait(30):raise AssertionError('baseline not captured')
                    return TARGET[text]
            s=Session(root,{'backend':'AVM2','original_sha256':'a'*64},lambda _:Model(),lambda *a:None)
            s.status['inventory_complete']=True
            server=BridgeServer(s,root,'main.swf',adapter,'b'*64)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            url=f'http://127.0.0.1:{server.server_port}';private=url+'/'+('b'*64)
            xdg=root/'xdg';xdg.mkdir(mode=0o700)
            env={**os.environ,'LIBGL_ALWAYS_SOFTWARE':'1','WINIT_UNIX_BACKEND':'x11','XDG_RUNTIME_DIR':str(xdg),'RUST_LOG':'info'}
            env.pop('WAYLAND_DISPLAY',None)
            cmd=[str(ruffle),'--graphics','gl','--storage','memory','--no-gui','--width','800','--height','600','--tcp-connections','deny','--open-url-mode','deny','--base',private+'/game/','-Pbase='+url,'-Pticket='+('b'*64),'-Pentry=main.swf','-Pw=800','-Ph=600','-Pfps=25',private+'/adapter.swf']
            log=root/'renderer.log';proc=None
            baseline=None;last=None;stable=0;observed=[];seen=set()
            try:
                with log.open('wb') as sink:
                    proc=subprocess.Popen(cmd,stdout=sink,stderr=subprocess.STDOUT,env=env)
                    deadline=time.monotonic()+(35 if expected is None else 55)
                    while time.monotonic()<deadline:
                        report=s.report();v=report['presentation']
                        rect=window_rect('adapter.swf')
                        sig=label_signature(ImageGrab.grab(bbox=rect,xdisplay=os.environ['DISPLAY'])) if rect else None
                        if sig==last and sig is not None:stable+=1
                        else:last=sig;stable=1 if sig is not None else 0
                        if sig is not None:seen.add(sig)
                        if expected is None:
                            if not gate.is_set() and requested.is_set() and v.get('game_loaded') and stable>=3 and v.get('static_applied',0)==0:
                                baseline=sig;gate.set()
                            elif gate.is_set() and baseline is not None and sig!=baseline and stable>=3 and v.get('static_active',0)>0:
                                assert s.memory.get('en',SOURCE[sequence[0]])==TARGET[SOURCE[sequence[0]]]
                                assert report['status'].get('static_replacements',0)==0
                                assert (root/'main.swf').read_bytes()==original
                                print('RA15_REFERENCE',sequence[0],baseline,sig,flush=True)
                                return sig
                        elif stable>=3 and sig in expected and v.get('static_active',0)>0:
                            ident=expected.index(sig)
                            if not observed or observed[-1]!=ident:
                                observed.append(ident)
                                print('RA15_LIVE_TRANSITION',observed,'reused',v.get('static_scene_changes',0),flush=True)
                            # Require alternating Spanish glyphs through multiple
                            # scene replacements, without restarting or rewriting SWF.
                            if len(observed)>=4 and observed[-4:] in ([0,1,0,1],[1,0,1,0]) and v.get('static_scene_changes',0)>=3:
                                assert report['status'].get('movie_requests',0)==1
                                assert report['status'].get('static_replacements',0)==0
                                assert all(s.memory.get('en',SOURCE[i])==TARGET[SOURCE[i]] for i in set(sequence))
                                assert (root/'main.swf').read_bytes()==original
                                print('RA15_NATIVE_SAME_INSTANCE_SCENES_PASS',observed,flush=True)
                                return
                        if proc.poll() is not None:break
                        time.sleep(.15)
                    print('RA15_SCENE_COUNTERS',s.report(),'baseline',baseline,'observed',observed,'seen',sorted(seen)[:12],flush=True)
                    print(log.read_text(errors='replace').replace('b'*64,'[TICKET]').replace(str(root),'[FIXTURE]').replace(str(a.native),'[BUILD]')[-6000:])
                    raise AssertionError('RA15_SAME_INSTANCE_PIXELS_NOT_PROVEN')
            finally:
                gate.set()
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
                server.shutdown();server.server_close();s.close()
        refs=[run('reference-a',[3]),run('reference-b',[4])]
        assert refs[0]!=refs[1],'RA15_REFERENCE_MASKS_IDENTICAL'
        run('four-scenes',[3,4,3,4],refs)
if __name__=='__main__':main()
