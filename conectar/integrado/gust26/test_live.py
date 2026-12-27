import os,struct,tempfile,subprocess,time,json
from pathlib import Path
import live,resources,transaction as tx
raw=b'<Root><elem NAME_LABEL="TALK_TEST" MESSAGE="Hello &#x1B;C3friend&#x1B;C1&#xA;Next step" /></Root>'
_,rows=resources.digest_structure(raw)
data,st=live.map_bytes(rows,{'Hello':'Hola','friend':'amigo','Next step':'Siguiente paso'}.get)
assert b'Hello \x1bC3friend\x1bC1\nNext step' in data and b'Hola \x1bC3amigo\x1bC1\nSiguiente paso' in data and st['translated']==1
fake=[0.]
notices=[]
def sleep(s):fake[0]+=s
assert live.startup_preparation(clock=lambda:fake[0],sleep=sleep,notice=notices.append)==15
assert notices[0]==15 and notices[-1]>0 and len(notices)==60
# Real elapsed-time integration check; creation marker cannot precede the
# complete wait. The fake-clock unit test covers timer boundary precisely.
t0=time.monotonic();elapsed=live.startup_preparation()
assert elapsed>=15 and time.monotonic()-t0>=15
print('GUST26_REAL_STARTUP_15_SECONDS_OK',round(elapsed,2),flush=True)
# Synthetic chapter metadata and cue/neighbor prioritization.
chapter=b'<Root><Elem chapter="0" pp_param="UNIT_BOSS_00_EXAMPLE"/></Root>'
enc=resources.opening_encounters(chapter)
assert enc=={'EXAMPLE'}
_, testrows=resources.digest_structure(b'<Root><elem NAME_LABEL="TWEET_MESS_BATTLE_EXAMPLE_001" MESSAGE="Hello"/><elem NAME_LABEL="TWEET_MESS_BATTLE_EXAMPLE_002" MESSAGE="Goodbye"/><elem NAME_LABEL="CS12_003" MESSAGE="Third"/><elem NAME_LABEL="ITEM_TEST" MESSAGE="Fourth"/></Root>')
assert resources.priority(testrows[0],enc)==1 and resources.priority(testrows[2],enc)==1
assert resources.neighbors(testrows,0)==[1]
bin=Path(os.environ['GUST_BIN'])
token='a'*32
def table(dst):
    src=b'Hello friend';return b'IAGU2\0\0\0'+struct.pack('<IIII',1,1,len(src),len(dst))+src+dst
with tempfile.TemporaryDirectory() as d:
    side=Path(d);tx.atomic(side/live.MAP,table(b''))
    env=dict(os.environ,IA_GUST_SIDE=d,IA_GUST_TOKEN=token,IA_GUST_FIXTURE='1')
    p=subprocess.Popen([str(bin/'gust-launch.exe'),str(bin/'gust-fixture.exe'),str(bin/'gust-native.dll')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
    try:
        start=json.loads(p.stdout.readline());assert start['attach']==0,start
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            if (side/'fixture-ready.txt').exists() and live.read_requests(side,0)[1]:break
            if p.poll() is not None:raise RuntimeError(f'fixture stopped {p.returncode}')
            time.sleep(.05)
        else:raise RuntimeError('fixture timeout')
        report=tx.read_json(side/('native-'+token+'.json'))
        assert report['hook']=='connected',report
        tx.atomic(side/live.MAP,table(b'Hola amigo y amiga'))
        out,err=p.communicate(timeout=15)
        assert p.returncode==0,(out,err,p.returncode)
        assert (side/'fixture-result.txt').read_text()=='LIVE_NATIVE_DIALOG_AND_BUBBLE_REFRESH_OK'
        assert live.read_requests(side,0)[1]==[1]
        print('GUST26_LIVE_NATIVE_DIALOG_BUBBLE_CACHED_REFRESH_AND_STALE_REJECTION_OK')
    finally:
        if p.poll() is None:p.kill()
