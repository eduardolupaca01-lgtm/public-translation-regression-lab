"""Exercise the 16 shared route contracts on authored Windows fixtures. No shipped games."""
import tempfile,os,secrets,shutil,time,io
from pathlib import Path
from core import digest,sha,pack,un64
from entries import create,NAMES
from profiles import ENTRY
from registered import Registered,RECEIPTS
from PIL import Image
import win32gui
def write(path,b=b'fixture'):
    path.parent.mkdir(exist_ok=True,parents=True);path.write_bytes(b)
def fixture(i,root,local):
    child=root/('Sample.exe' if i!=2 else ENTRY[i])
    write(child,Path('Neutral.exe').read_bytes()+(b'GDPC' if i==3 else b''))
    if i not in NAMES:
        start=root/ENTRY[i]
        if start!=child:shutil.copyfile(child,start)
        if i in RECEIPTS:
            schema='ia-'+RECEIPTS[i]+'-install-v1'
            write(root/('.'+schema),pack(dict(schema=schema,profile='nexas-1.05-pac3-bin-v1' if i==16 else 'mock',game_exe=child.name,game_sha256=digest(child),launcher_sha256=digest(start))))
        if i==7:write(root/'IA Traductora/SIGLUS/install-v1.json',pack(dict(schema='ia-siglus-live-install-v1',state='active',engine_name=child.name,engine_sha256=digest(child),files={start.name:digest(start)})))
        if i==8:write(root/'.ia-visual-novel-install-v1',pack(dict(GameEXE=child.name,LauncherSHA256=digest(start))))
        if i==2:
            write(root/'index.html')
            write(root/'web-copy-v1.json',pack(dict(schema='ia-web-desktop-v1',port=2000,host_sha256={start.name:digest(start)},index_sha256=digest(root/'index.html'))))
            d=root/'IA Traductora/.local/Rpg/webview-profile/EBWebView/Default/Local Storage/leveldb'
            write(d/'CURRENT',b'MANIFEST-000001\n');write(d/'MANIFEST-000001')
        return start,child
    h=sha(b'fixture');he=digest(child)
    if i==4:
        write(root/'UnityRA/payload/0000.bin')
        os.link(root/'UnityRA/payload/0000.bin',root/'neutral.txt')
        write(root/'UnityRA/deployment.json',pack(dict(schema='unity-ra-deployment-v1',EXE=child.name,GameSHA256=he,Profile='ra08-mono-x64',Files=[dict(Name='neutral.txt',SHA256=h)])))
    else:
        side=root/{0:'IA Traductora RenPy',1:'IA Traductora',3:'IA Traductora Godot'}[i]
        m={}
        for n in ('IATraductora.exe','models/opus_en_es/model.bin','models/opus_ja_es/model.bin'):
            write((side/'.local/Rpg' if i==1 else side)/'engine'/n);m[n]=h
        if i==0:
            (root/'renpy').mkdir();write(root/'game/ia_servidor_renpy/boot.rpy');write(side/'client.py')
            write(side/'owner-v1.json',pack(dict(schema='ia-servidor-renpy-v1',profile='modern',game_rel='game',engine_sha256=m,boot_sha256=h,client_sha256=h)))
            write(root/'game/saves/1-1-LT1.save')
        elif i==3:
            write(root/'override.cfg');write(root/'ia_godot_bridge/bridge.gd')
            write(side/'owner-v1.json',pack(dict(schema='ia-servidor-godot-r1',target=dict(launcher=child.name,launcher_sha256=he,pack=child.name,pack_sha256=he),override_sha256=h,bridge_sha256=h,engine_sha256=m)))
        else:
            write(root/'js/plugins.js');write(root/'js/plugins/IATraductora.js');write(root/'js/rmmz_core.js')
            write(side/'install/receipt.json',pack(dict(schema='ia-traductora-install-v1',status='INSTALLED',after_sha256=h,plugin_sha256=h)))
            write(root/'save/file1.rmmzsave')
    return create(i,child,local),child

def run():
    local=Path(os.environ['LOCALAPPDATA'])/'ConectarPiloto';local.mkdir(exist_ok=True)
    for i in (16,*range(15)):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td).resolve()
            exe,child=fixture(i,d,local)
            g=Registered(exe,child,local,secrets.token_bytes(32),lambda *_:True)
            g.start()
            for _ in range(70):
                time.sleep(.15)
                pid=g.current()
                if pid:
                    try:hwnd=g.window(pid);break
                    except ValueError:pass
            else:raise RuntimeError('no window '+exe.name)
            time.sleep(.2)
            r=g.handle('frame',{})
            assert sum(b-a for a,b in Image.open(io.BytesIO(un64(r['jpeg']))).getextrema())>20
            g.release();g.start();assert pid==g.current()
            key='NO_FOCUS'
            if win32gui.GetForegroundWindow()==hwnd:
                g.handle('input',{'key':'f10'});time.sleep(.16)
                assert win32gui.GetWindowText(hwnd)=='Diagnostic';key='F10_OK'
            g.handle('close',{});assert g.proc.wait(timeout=15)==0
            if i in (0,1,2):
                assert g.vault
                b=g.export();g.restore(b)
            else:assert not g.vault
            print('SYNTHETIC_ROUTE_OK',i+1,exe.name,key,'backup',bool(g.vault),flush=True)
if __name__=='__main__':run()
