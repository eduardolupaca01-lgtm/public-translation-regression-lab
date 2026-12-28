"""DxLib native rendering pilot. All game resources remain untouched."""
import ctypes,hashlib,json,os,re,secrets,struct,subprocess,sys,time
from pathlib import Path
import catalog as c
import translate as opus
BUNDLE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent));FLAG=0x08000000 if os.name=='nt' else 0
# Preserve numerical placeholders, tag delimiters, control codes and newlines.
opus.CONTROL=re.compile(r'(\[[^\]\r\n]{1,100}\]|(?<!\w)[+-]?\d+(?:[.,]\d+)*(?:%)?(?!\w)|'+opus.CONTROL.pattern[1:-1]+r')')
opus.DICTIONARY.update({'New game':'Nueva partida','Start Game':'Iniciar partida','Main Menu':'Menú principal','Inventory':'Inventario','Health':'Salud','Energy':'Energía','Stamina':'Resistencia','Strength':'Fuerza','Speed':'Velocidad','Controls':'Controles','Notifications':'Notificaciones','Credits':'Créditos','Pause':'Pausa','Resume':'Continuar','Close':'Cerrar','Buy':'Comprar','Sell':'Vender','Equip':'Equipar','Use':'Usar','Talk':'Hablar','Rest':'Descansar','Sleep':'Dormir','Leave':'Salir','Day':'Día','Night':'Noche','Money':'Dinero','Experience':'Experiencia','Quest':'Misión','Quests':'Misiones'})
def read(p,limit):
    if not c.regular(p) or p.stat().st_size>limit:raise ValueError('DXLIB_FILE')
    return p.read_bytes()
def report(side,**data):
    try:opus.atomic(side/'status.json',json.dumps(dict(revision=c.REV,**data),ensure_ascii=True,separators=(',',':')).encode())
    except OSError:pass

def verify():
    import psutil
    launcher=Path(sys.executable).resolve();root=launcher.parent;side=root/'IA Traductora'/'.local'/'DXLIB'
    if not all(c.safe_dir(p) for p in (root,side.parent.parent,side.parent,side)):raise ValueError('DXLIB_PATH')
    r=json.loads(read(root/c.RECEIPT,65536));name=r.get('game')
    if r.get('schema')!='ia-dxlib-native-v2' or r.get('revision')!=c.REV or r.get('motor')!=29 or r.get('launcher_sha256')!=c.filehash(launcher):raise ValueError('DXLIB_RECEIPT')
    if not isinstance(name,str) or Path(name).name!=name or any(x in name for x in '/\\:') or not name.lower().endswith('.exe'):raise ValueError('DXLIB_EXE')
    game=root/name
    data=c.archive_path(root)
    if r.get('data_rel')!=c.DATA_REL:raise ValueError('DXLIB_DATA_REL')
    if r.get('game_sha256')!=c.EXE_PIN or r.get('data_sha256')!=c.DATA_PIN or c.filehash(game)!=c.EXE_PIN or c.filehash(data)!=c.DATA_PIN:raise ValueError('DXLIB_PROFILE_CHANGED')
    for p in psutil.process_iter(['exe']):
        try:
            if p.info['exe'] and Path(p.info['exe']).resolve()==game:raise ValueError('CIERRA_EL_JUEGO_PRIMERO')
        except (psutil.NoSuchProcess,psutil.AccessDenied,OSError):pass
    pins=r.get('opus');eng=side/'engine'
    if not isinstance(pins,dict) or len(pins)<11 or 'siglus/IATraductoraSiglus.exe' not in pins:raise ValueError('DXLIB_OPUS_PINS')
    for n,h in pins.items():
        if n=='siglus/IATraductoraSiglus.exe':p=eng/'IATraductoraSiglus.exe'
        elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(x in n for x in '\\:') and '..' not in n.split('/'):p=eng/n
        else:raise ValueError('DXLIB_OPUS_PATH')
        if c.filehash(p)!=h:raise ValueError('DXLIB_OPUS_HASH')
    return root,game,data,side,eng/'IATraductoraSiglus.exe'

def acquisition(side):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True);k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE]
    h=k.CreateMutexW(None,True,'Local\\IADxLib-'+hashlib.sha256(str(side).lower().encode()).hexdigest())
    if not h or ctypes.get_last_error()==183:
        if h:k.CloseHandle(h)
        raise ValueError('DXLIB_ALREADY_ACTIVE')
    return k,h
class LiveMap:
    def __init__(self,work,rows,path):
        self.work=work;self.rows=dict.fromkeys(rows);self.resolved={};self.path=path;self.last=None;self.folded=0
        for s in sorted(self.rows,key=lambda s:(s not in opus.DICTIONARY, len(s)>100)):
            self.work.add(s,'inventory',high=s in opus.DICTIONARY or len(s)<30)
    def add(self,s):
        if s in self.rows:
            if s not in self.resolved:self.work.add(s,'visible',high=True,urgent=True)
        elif len(self.rows)<50000 and c.candidate(s,True):self.rows[s]=None;self.work.add(s,'visible',high=True,urgent=True)
    def refresh(self):
        for s in self.rows:
            if s in self.resolved:continue
            fs=list(opus.fragments(s))
            if not fs:continue
            if any(self.work.lookup(x) is None for x in fs):continue
            t=self.work.complete(s)
            if not t.strip() or opus.CONTROL.findall(s)!=opus.CONTROL.findall(t):continue
            d=c.glyph_text(t)
            # CP932 compatibility; do not insert layout changes in the draw hook.
            if len(d.encode('cp932'))>2047 or not d.strip():continue
            self.folded+=d!=t;self.resolved[s]=d
        pairs=[]
        for s,t in self.resolved.items():
            if s==t:continue
            try:pairs.append((s.encode('cp932'),t.encode('cp932')))
            except UnicodeEncodeError:continue
        b=bytearray(b'IADXL1\0\0'+struct.pack('<I',len(pairs)))
        for s,t in pairs:b.extend(struct.pack('<II',len(s),len(t))+s+t)
        if len(b)>32<<20:raise ValueError('DXLIB_MAP_LIMIT')
        h=hashlib.sha256(b).digest()
        if self.last!=h:opus.atomic(self.path,b);self.last=h
        return len(pairs)
def run():
    from hud import HUD
    from winlaunch import clean_environment,reset_dll_directory
    root,game,data,side,worker=verify();k,h=acquisition(side);q=None;hud=None;proc=None
    try:
        if ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000:
            reset_dll_directory();subprocess.Popen([str(game)],cwd=root,env=clean_environment());return 0
        token=secrets.token_hex(16);mp=side/f'map-{token}.bin';req=side/f'requests-{token}.bin';status=side/f'native-{token}.json'
        begin=time.monotonic();rows,archive_count,file_count,bad_count=c.inventory(read(data,128<<20));selected=list(dict.fromkeys(s for s in rows if c.candidate(s)))
        warm=side/'prepared-v1'
        q=opus.Work(side,worker);lm=LiveMap(q,selected,mp);q.start();ready=lm.refresh()
        first=not c.regular(warm)
        if first:
            while time.monotonic()-begin<15 and q.count()['pending'] and not q.count()['opus'].startswith('worker-error'):
                ready=lm.refresh();report(side,state='preparando',total=len(rows),candidates=len(selected),ready=ready,opus=q.count());time.sleep(.15)
        ready=lm.refresh()
        if q.count()["opus"]=="ready" or not q.count()["pending"]:opus.atomic(warm,b'v1\n')
        elapsed=round(time.monotonic()-begin,2)
        env=dict(clean_environment(),IA_DXL_SIDE=str(side),IA_DXL_TOKEN=token)
        reset_dll_directory();proc=subprocess.Popen([str(BUNDLE/'dxlib-launch.exe'),str(game),str(BUNDLE/'dxlib-native.dll')],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAG)
        start=json.loads(proc.stdout.readline(4096));pid=start.get('pid',0)
        if not pid:raise ValueError('DXLIB_LAUNCH')
        try:hud=HUD()
        except Exception:pass
        offset=0;native={};last=0
        while proc.poll() is None:
            try:
                if c.regular(req) and req.stat().st_size<=32<<20:
                    with req.open('rb') as f:f.seek(offset);chunk=f.read(1<<20)
                    i=0
                    while i+4<=len(chunk):
                        n=struct.unpack_from('<I',chunk,i)[0]
                        if n<1 or n>16384 or i+4+n>len(chunk):break
                        try:lm.add(chunk[i+4:i+4+n].decode('cp932'))
                        except UnicodeDecodeError:pass
                        i+=4+n
                    offset+=i
            except OSError:pass
            ready=lm.refresh()
            try:native=json.loads(read(status,65536))
            except (OSError,ValueError):pass
            p=q.count();report(side,state='jugando',native=native,start=start,initial_seconds=elapsed,first_launch=first,total=len(rows),candidates=len(lm.rows),ready=ready,ascii_folded=lm.folded,archive_entries=archive_count,text_files=file_count,skipped_files=bad_count,opus=p)
            if hud:hud.tick(pid,f'DXLIB V0.2 · DXA v4 x86\nOPUS {p["opus"]} · inicio {elapsed}s\nNativo: {native.get("hooks",0)}/1 · attach {start.get("attach")}\nListos {ready}/{len(lm.rows)} · pendientes {p["pending"]}\nLeidos {native.get("seen",0)} · aplicados {native.get("applied",0)}\nSin cache {native.get("missing",0)} · glifos ASCII {lm.folded}\nEXE original · F10 · sin cajas externas')
            time.sleep(.25)
        report(side,state='cerrado',native=native,exit_code=proc.returncode,ready=ready,opus=q.count())
        return 0
    finally:
        if hud:hud.close()
        if q:q.close()
        if proc is not None and proc.poll() is not None:
            for f in (mp,req,status,status.with_suffix(status.suffix+".tmp")):
                try:f.unlink(missing_ok=True)
                except OSError:pass
        k.ReleaseMutex(ctypes.c_void_p(h));k.CloseHandle(h)
def main():
    if '--self-test' in sys.argv:return 0 if all((BUNDLE/n).is_file() for n in ('dxlib-launch.exe','dxlib-native.dll')) else 2
    try:return run()
    except Exception as e:ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | DXLIB',0x10);return 1
if __name__=='__main__':sys.exit(main())
