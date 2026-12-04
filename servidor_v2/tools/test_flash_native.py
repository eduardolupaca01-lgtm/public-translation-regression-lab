#!/usr/bin/env python3
"""Execute our synthetic AS3 game in a genuine Ruffle renderer.
The translator in this test is controlled; not an OPUS or user-game claim.
"""
import argparse,json,os,signal,subprocess,sys,tempfile,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'worker'))
from flash_ra_runtime import Session,BridgeServer

def main():
 p=argparse.ArgumentParser();p.add_argument('--native',type=Path,required=True);a=p.parse_args()
 ruffle=next((a.native/'ruffle-linux').rglob('ruffle'))
 class Controlled:
  def translate(self,lang,source):
   if source=='Open the door, please.':return 'Abre la puerta, por favor.'
   if source=='Thank you very much.':return 'Muchas gracias.'
   raise AssertionError('unexpected text including input')
 with tempfile.TemporaryDirectory(prefix='flash-native-') as td:
  root=Path(td);(root/'fixture.swf').write_bytes((a.native/'fixture.swf').read_bytes())
  session=Session(root,{'original_sha256':'a'*64},lambda _:Controlled(),lambda *_:'')
  session.status['inventory_complete']=True
  ticket='a'*64;server=BridgeServer(session,root,'fixture.swf',(a.native/'package/adapter.swf').read_bytes(),ticket)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{server.server_port}'
  args=['xvfb-run','-a',str(ruffle),'--graphics','gl','--storage','memory','--no-gui','--width','800','--height','600','--tcp-connections','deny','--open-url-mode','deny','-Pbase='+base,'-Pticket='+ticket,'-Pentry=fixture.swf','-Pw=800','-Ph=600','-Pfps=30',base+'/'+ticket+'/adapter.swf']
  with (root/'renderer.log').open('w') as log:
   child=subprocess.Popen(args,stdout=log,stderr=log,start_new_session=True,env={**os.environ,'LIBGL_ALWAYS_SOFTWARE':'1','RUST_LOG':'info'})
   try:
    child.wait(timeout=45)
   finally:
    if child.poll() is None:os.killpg(child.pid,signal.SIGTERM);child.wait(timeout=5)
    server.shutdown();server.server_close();session.close()
  text=(root/'renderer.log').read_text(errors='replace')
  assert 'FLASH_NATIVE_FIXTURE_PASS' in text and 'FLASH_NATIVE_FIXTURE_FAIL' not in text,'FLASH_NATIVE_ASSERTION_FAILED'
  assert session.telemetry.get('applied',0)==2 and session.telemetry.get('excluded',0)>=1,session.telemetry
  assert all('PRIVATE_USER_INPUT' not in s for _,s in session.complete),'FLASH_INPUT_CAPTURED'
  print('FLASH_NATIVE_CONTROLLED_TRANSLATOR_PASS',json.dumps(session.telemetry,sort_keys=True))
if __name__=='__main__':main()
