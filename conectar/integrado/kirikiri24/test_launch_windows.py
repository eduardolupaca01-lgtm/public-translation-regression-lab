"""Exercise frozen launcher with a neutral executable in a Unicode directory."""
import json,os,shutil,subprocess,sys,tempfile,time,hashlib
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    with tempfile.TemporaryDirectory(prefix='ia-kiri-start-') as d:
        root=Path(d)/'Prueba inicio 日本語';root.mkdir()
        side=root/'IA Traductora'/'.local'/'KIRIKIRI';side.mkdir(parents=True)
        launcher=root/'KiriKiri IA.exe';game=root/'Juego 日本語.exe'
        shutil.copy2(sys.argv[1],launcher);shutil.copy2(sys.argv[2],game)
        pins={'siglus/IATraductoraSiglus.exe':'0'*64}
        pins.update({'models/opus_en_es/neutral'+str(i):'0'*64 for i in range(10)})
        receipt={'schema':'ia-kirikiri-install-v1','motor':24,'revision':'kirikiri-v0.11','game':game.name,'game_sha256':sha(game),'launcher_sha256':sha(launcher),'opus':pins}
        (root/'.ia-kirikiri-install-v1').write_text(json.dumps(receipt,ensure_ascii=False),encoding='utf8')
        started=time.monotonic();p=subprocess.Popen([str(launcher)],cwd=root)
        try:
            marker=root/'neutral-started.txt'
            while not marker.exists() and time.monotonic()-started<15:time.sleep(.1)
            assert marker.exists(),'ORIGINAL_NOT_STARTED_WITHIN_15S'
            ms=round((time.monotonic()-started)*1000)
            assert Path(marker.read_text('utf8'))==root
            for _ in range(60):
                log=side/'diagnostico.json'
                if log.exists():
                    state=json.loads(log.read_text('utf8'))
                    if state.get('original'):break
                time.sleep(.1)
            else:raise AssertionError('NO_LAUNCH_DIAGNOSTIC')
            assert state['copia'] is False and state['startup_ms']<=15000
            assert not list(side.glob('juego-*')) and sha(game)==receipt['game_sha256']
            assert p.wait(timeout=40)==0
            print('KIRIKIRI_REAL_FROZEN_ORIGINAL_START_MS',ms,'NO_COPY_UNICODE_OK',flush=True)
        finally:
            if p.poll() is None:p.terminate();p.wait(timeout=10)
if __name__=='__main__':main()
