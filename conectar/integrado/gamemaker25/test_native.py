"""Test compiled x86 hook, cache misses, and live updates in a synthetic game."""
import json,os,struct,subprocess,tempfile,time
from pathlib import Path
def pack(rows):
    return b'IAPG1\0\0\0'+struct.pack('<I',len(rows))+b''.join(struct.pack('<III',i,len(s),len(t))+s+t for i,s,t in rows)
def publish(root,rows):
    f=root/'test-map.tmp';f.write_bytes(pack(rows));os.replace(f,root/'map-v2.bin')
def main():
    b=Path(os.environ['PGMM_BIN']);token='ab'*16
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);rows=[(1,b'Hello traveller',b'Hola viajero'),(2,b'Second notice',b'')]
        publish(p,rows)
        x=b"neutralfont";y=b"IA_GM_V02_"+b"ab"*12
        aliases=b/"Resources"/"fonts";aliases.mkdir(parents=True,exist_ok=True);(aliases/(y.decode()+".ttf")).write_bytes(b"neutral fixture")
        (p/"fontmap-v2.bin").write_bytes(b"IAPGF2\0\0"+struct.pack("<III",1,len(x),len(y))+x+y)
        q=subprocess.Popen([str(b/'pgmm-launch.exe'),str(b/'pgmm-fixture.exe'),str(b/'pgmm-native.dll')],env=dict(os.environ,IA_PGMM_SIDE=str(p),IA_PGMM_TOKEN=token),stdout=subprocess.PIPE)
        try:
            start=json.loads(q.stdout.readline());assert start['attach']==0,start
            for i in range(100):
                f=p/('requests-'+token+'.bin')
                if f.exists() and b'\x02\0\0\0' in f.read_bytes():break
                time.sleep(.04)
            else:raise AssertionError('no known cache-miss request')
            publish(p,[(1,b'Hello traveller',b'Hola viajero'),(2,b'Second notice',b'Segundo aviso')])
            assert q.wait(10)==0
            s=(p/'fixture-results.txt').read_text()
            assert 'Hola viajero|Second notice|Unknown original' in s
            assert 'Hola viajero|Segundo aviso|Unknown original' in s
            n=json.loads((p/('native-'+token+'.json')).read_bytes())
            assert n['hook']=='connected' and n['applied']>0 and n['missing']>0 and n['font_hook']=='connected' and n['font_calls']>0,n
            assert '|'+y.decode()+'|otherfont' in s
        finally:
            if q.poll() is None:q.terminate()
    print('GAME_MAKER_NATIVE_X86_CACHE_LIVE_UPDATE_OK')
if __name__=='__main__':main()
