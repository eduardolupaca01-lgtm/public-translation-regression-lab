#!/usr/bin/env python3
"""Real Windows JScript + COM files, Python production frame pump.
Synthetic renderer API; no claim of real commercial-game execution.
"""
import os,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'worker'))
from srpg_native_live import LiveWork,ReplyPump,parse_request
from srpg_ra_runtime import atomic
from srpg_warm_index import publish_index
def run_once(attempt):
    # Each execution has independent temporary files and a strict first
    # warm-message assertion in the real JScript host. No retries on failure.
    nonce=('%032x'%attempt)
    with tempfile.TemporaryDirectory(prefix='srpg-jscript-') as d:
        game=Path(d);live=game/'IA Traductora'/'SRPG'/'live';live.mkdir(parents=True)
        warm,_=publish_index(live.parent,{'data_sha256':'a'*64,'original_sha256':'b'*64},{'First warm dialogue':'Primer diálogo'})
        fixture=game/'fixture.js'
        # WSH accepts UTF-16 LE with BOM; do not depend on local ANSI codepage.
        script=(ROOT/'tests/srpg_legacy_host.js').read_text('utf8')+'\n'+(ROOT/'srpg_ra/live_adapter.js').read_text('utf8')+'\nhostRun();\n'
        fixture.write_bytes(b'\xff\xfe'+script.encode('utf-16le'))
        w=LiveWork(game,{}, {},None,None)
        for i in range(1000):w.put('Training label '+str(i),'Etiqueta '+str(i))
        # Requested strings are added at request time. Independent prefetched
        # dialogue is first in a page, proving no request index dependency.
        w.put('Next scene','Siguiente escena');w.delivery.insert(0,'Next scene')
        pump=ReplyPump(nonce);seq=0;latest=[];telemetry={};clock=time.monotonic()
        warm_confirmed=False;control_revision=-1;last_control=0.0
        def control():
            nonlocal control_revision,last_control
            raw='\t'.join(['SRPG_LIVE3',nonce,str(pump.revision),'1','1','3','0','0','1','0',str(int(time.time()*1000)),warm])+'\n'
            atomic(live/'control.txt',raw.encode('ascii'))
            control_revision=pump.revision;last_control=time.monotonic()
        # Publish once before cscript starts, then keep the initial control
        # immutable until the host has actually displayed its warm message.
        # Windows FSO OpenTextFile and os.replace on the same pathname can
        # conflict. The fixture previously raced its own first read.
        control()
        exe=Path(os.environ['WINDIR'])/'System32'/'cscript.exe'
        child=subprocess.Popen([str(exe),'//Nologo','//E:JScript',str(fixture)],cwd=game,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        try:
            while child.poll() is None and time.monotonic()-clock<22:
                try:q=parse_request((live/'requests.txt').read_bytes(),nonce,seq)
                except OSError:q=None
                if q:
                    seq,latest,telemetry,ack=q;pump.acknowledge(telemetry['reply_revision'])
                    for s,out in (('Open the door','Abre la puerta'),('Healing potion','Poción curativa')):
                        if s in latest and s not in w.cache:w.put(s,out)
                if not warm_confirmed and telemetry.get('warm_unique',0)>=1:
                    warm_confirmed=True
                    print('SRPG_LEGACY_INITIAL_WARM_ACK',attempt,flush=True)
                if warm_confirmed:
                    # Keep the production immutable-reply pump and its ACK
                    # semantics. Refresh control on a new revision or a
                    # bounded heartbeat, rather than replacing it at 20 Hz.
                    now=time.monotonic()
                    try:
                        pump.publish(w,latest,live/'reply.txt',now)
                        if control_revision!=pump.revision or now-last_control>=1.0:
                            control()
                    except OSError:pass
                time.sleep(.05)
            if child.poll() is None:raise RuntimeError('SRPG_LEGACY_HOST_TIMEOUT')
            output=child.communicate(timeout=5)[0].decode(errors='replace')
            print(output.strip())
            # The host's final write may arrive after process exit.
            try:q=parse_request((live/'requests.txt').read_bytes(),nonce,seq)
            except OSError:q=None
            if q:
                _,_,telemetry,_=q;pump.acknowledge(telemetry['reply_revision'])
            if not warm_confirmed or child.returncode or 'SRPG_REAL_JSCRIPT_COM_FILE_ROUNDTRIP_PASS' not in output or telemetry.get('reply_unique',0)<3 or telemetry.get('message_applied',0)<1 or telemetry.get('warm_unique',0)<1 or pump.acked<1:
                print('SRPG_LEGACY_HOST_COUNTERS',telemetry,'published',pump.published,'acked',pump.acked,'attempt',attempt,'initial_warm_ack',warm_confirmed,'request_seq',seq,'control_revision',control_revision)
                raise RuntimeError('SRPG_LEGACY_HOST_PRESENTATION_FAILED')
            print('SRPG_REAL_JSCRIPT_RECEIPT_AND_NATIVE_API_CONTRACT_PASS')
        finally:
            if child.poll() is None:child.kill();child.wait(timeout=5)
def main():
    if os.name!='nt':raise RuntimeError('WINDOWS_REQUIRED')
    # Exercise three independent cold host starts. Every start must pass;
    # this is repeated verification, not a retry that masks a failure.
    for attempt in range(1,4):
        run_once(attempt)
    print('SRPG_REAL_JSCRIPT_THREE_INDEPENDENT_STARTS_PASS',flush=True)
if __name__=='__main__':main()
