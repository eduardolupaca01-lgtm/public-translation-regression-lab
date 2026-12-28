"""GameMaker Studio live rendering pilot. All game resources remain untouched."""
import mmap,ctypes,hashlib,json,os,re,secrets,struct,subprocess,sys,time
from pathlib import Path
import catalog as c
import translate as opus
BUNDLE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent));FLAG=0x08000000 if os.name=='nt' else 0
# Preserve numerical placeholders, tag delimiters, control codes and newlines.
opus.CONTROL=re.compile(r'(\[[^\]\r\n]{1,100}\]|#(?![A-Za-z_][A-Za-z_0-9]*\()|(?<!\w)[+-]?\d+(?:[.,]\d+)*(?:%)?(?!\w)|'+opus.CONTROL.pattern[1:-1]+r')')
opus.DICTIONARY.update({'New game':'Nueva partida','Start Game':'Iniciar partida','Main Menu':'Menú principal','Inventory':'Inventario','Health':'Salud','Energy':'Energía','Stamina':'Resistencia','Strength':'Fuerza','Speed':'Velocidad','Controls':'Controles','Notifications':'Notificaciones','Credits':'Créditos','Pause':'Pausa','Resume':'Continuar','Close':'Cerrar','Buy':'Comprar','Sell':'Vender','Equip':'Equipar','Use':'Usar','Talk':'Hablar','Rest':'Descansar','Sleep':'Dormir','Leave':'Salir','Day':'Día','Night':'Noche','Money':'Dinero','Experience':'Experiencia','Quest':'Misión','Quests':'Misiones'})
def read(p,limit):
    if not c.regular(p) or p.stat().st_size>limit:raise ValueError('STUDIO_FILE')
    return p.read_bytes()
def report(side,**data):
    try:opus.atomic(side/'status.json',json.dumps(dict(revision=c.REV,**data),ensure_ascii=True,separators=(',',':')).encode())
    except OSError:pass

def verify():
    import psutil
    launcher=Path(sys.executable).resolve();root=launcher.parent;side=root/'IA Traductora'/'.local'/'GAMEMAKER-STUDIO'
    if not all(c.safe_dir(p) for p in (root,side.parent.parent,side.parent,side)):raise ValueError('STUDIO_PATH')
    r=json.loads(read(root/c.RECEIPT,65536));name=r.get('game')
    if r.get('schema')!='ia-gamemaker-studio-v2' or r.get('revision')!=c.REV or r.get('motor')!=25 or r.get('launcher_sha256')!=c.filehash(launcher):raise ValueError('STUDIO_RECEIPT')
    if not isinstance(name,str) or Path(name).name!=name or any(x in name for x in '/\\:') or not name.lower().endswith('.exe'):raise ValueError('STUDIO_EXE')
    game=root/name
    if not c.regular(game) or not c.regular(root/'data.win') or c.filehash(game)!=r.get('game_sha256') or c.filehash(root/'data.win')!=r.get('data_sha256'):raise ValueError('STUDIO_PROFILE_CHANGED')
    for p in psutil.process_iter(['exe']):
        try:
            if p.info['exe'] and Path(p.info['exe']).resolve()==game:raise ValueError('CIERRA_EL_JUEGO_PRIMERO')
        except (psutil.NoSuchProcess,psutil.AccessDenied,OSError):pass
    pins=r.get('opus');eng=side/'engine'
    if not isinstance(pins,dict) or len(pins)<11 or 'siglus/IATraductoraSiglus.exe' not in pins:raise ValueError('STUDIO_OPUS_PINS')
    for n,h in pins.items():
        if n=='siglus/IATraductoraSiglus.exe':p=eng/'IATraductoraSiglus.exe'
        elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(x in n for x in '\\:') and '..' not in n.split('/'):p=eng/n
        else:raise ValueError('STUDIO_OPUS_PATH')
        if c.filehash(p)!=h:raise ValueError('STUDIO_OPUS_HASH')
    return root,game,side,eng/'IATraductoraSiglus.exe'

def acquisition(side):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True);k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE]
    h=k.CreateMutexW(None,True,'Local\\IAGMStudio-'+hashlib.sha256(str(side).lower().encode()).hexdigest())
    if not h or ctypes.get_last_error()==183:
        if h:k.CloseHandle(h)
        raise ValueError('STUDIO_ALREADY_ACTIVE')
    return k,h
class LiveMap:
    def __init__(self,work,chars,rows,path,edge=False,eligible=None,first_scenes=()):
        self.work=work;self.chars=chars;self.rows=dict.fromkeys(rows);self.resolved={};self.path=path;self.last=None;self.folded=0
        self.early=[s for s in (self.rows if eligible is None else eligible) if edge and s in self.rows and c.edge_dialogue(s)]
        self.early_blob=bytearray(struct.pack('<I',len(self.early)))
        for s in self.early:
            raw=s.encode('utf8');self.early_blob.extend(struct.pack('<I',len(raw))+raw)
        # First-scene candidates in original catalog order come before
        # thousands of short menu variants. The visible parser can promote
        # later paragraphs without waiting for the rest of the catalog.
        first=list(dict.fromkeys(list(first_scenes)+self.early[:200]))[:500]
        order={s:i for i,s in enumerate(first)}
        for s in sorted(self.rows,key=lambda s:(s not in opus.DICTIONARY, s not in order, order.get(s,100000) if edge else len(s)>100)):
            self.work.add(s,'inventory',high=s in opus.DICTIONARY or s in order or (len(s)<30 and not edge))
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
            d=c.glyph_text(t,self.chars)
            # ASCII font compatibility, exact line separators (draw_text_ext handles wrap).
            if len(d.encode('utf8'))>16384 or not d.strip():continue
            self.folded+=d!=t;self.resolved[s]=d
        pairs=[(s.encode('utf8'),t.encode('utf8')) for s,t in self.resolved.items() if s!=t]
        b=bytearray(b'IAGMS3\0\0'+struct.pack('<I',len(pairs)))
        for s,t in pairs:b.extend(struct.pack('<II',len(s),len(t))+s+t)
        b.extend(self.early_blob)
        if len(b)>32<<20:raise ValueError('STUDIO_MAP_LIMIT')
        h=hashlib.sha256(b).digest()
        if self.last!=h:opus.atomic(self.path,b);self.last=h
        return len(pairs)
def run():
    from hud import HUD
    from winlaunch import clean_environment,reset_dll_directory
    root,game,side,worker=verify();k,h=acquisition(side);q=None;hud=None;proc=None
    try:
        if ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000:
            reset_dll_directory();subprocess.Popen([str(game)],cwd=root,env=clean_environment());return 0
        token=secrets.token_hex(16);mp=side/f'map-{token}.bin';req=side/f'requests-{token}.bin';status=side/f'native-{token}.json'
        begin=time.monotonic()
        with (root/'data.win').open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
            rows,chars,font_count,code_count=c.inventory(mm)
            eligible,initial=c.edge_plan(mm,rows) if c.edge_family(rows) else ([],[])
        if not set(map(ord,'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'))<=chars:raise ValueError('STUDIO_FONT_LATIN_NO_VERIFICADO')
        selected=list(dict.fromkeys(s for s in rows if c.candidate(s)))
        warm=side/'prepared-v2'
        edge=c.edge_family(rows);q=opus.Work(side,worker);lm=LiveMap(q,chars,selected,mp,edge=edge,eligible=eligible,first_scenes=initial);q.start();ready=lm.refresh()
        first=not c.regular(warm)
        if first:
            while time.monotonic()-begin<15 and q.count()['pending'] and not q.count()['opus'].startswith('worker-error'):
                ready=lm.refresh();report(side,state='preparando',total=len(rows),candidates=len(selected),ready=ready,opus=q.count());time.sleep(.15)
        ready=lm.refresh()
        if q.count()["opus"]=="ready" or not q.count()["pending"]:opus.atomic(warm,b'v2\n')
        elapsed=round(time.monotonic()-begin,2)
        env=dict(clean_environment(),IA_GMS_SIDE=str(side),IA_GMS_TOKEN=token,IA_GMS_EDGEVN="1" if edge else "0")
        reset_dll_directory();proc=subprocess.Popen([str(BUNDLE/'studio-launch.exe'),str(game),str(BUNDLE/'studio-native.dll')],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAG)
        start=json.loads(proc.stdout.readline(4096));pid=start.get('pid',0)
        if not pid:raise ValueError('STUDIO_LAUNCH')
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
                        try:lm.add(chunk[i+4:i+4+n].decode('utf8'))
                        except UnicodeDecodeError:pass
                        i+=4+n
                    offset+=i
            except OSError:pass
            ready=lm.refresh()
            try:native=json.loads(read(status,65536))
            except (OSError,ValueError):pass
            p=q.count();report(side,state='jugando',native=native,hud=hud.diagnostics() if hud else {},edgevn=edge,early_catalog=len(lm.early),start=start,initial_seconds=elapsed,first_launch=first,total=len(rows),candidates=len(lm.rows),ready=ready,ascii_folded=lm.folded,fonts=font_count,code=code_count,opus=p)
            if hud:hud.tick(pid,f'GAME MAKER V3.2 · STUDIO VM x64\nOPUS {p["opus"]} · inicio {elapsed}s\nNativo: {native.get("hooks",0)}/12 · attach {start.get("attach")}\nEdgeVN: {native.get("paragraph_hooks",0)}/2 · parrafos {native.get("paragraph_applied",0)}\nListos {ready}/{len(lm.rows)} · pendientes {p["pending"]}\nLeidos {native.get("seen",0)} · aplicados {native.get("applied",0)}\nSin cache {native.get("missing",0)} · glifos ASCII {lm.folded}\nEXE original · F10 · sin cajas externas')
            time.sleep(.25)
        report(side,state='cerrado',native=native,hud=hud.diagnostics() if hud else {},edgevn=edge,early_catalog=len(lm.early),exit_code=proc.returncode,ready=ready,opus=q.count())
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
    if '--self-test' in sys.argv:return 0 if all((BUNDLE/n).is_file() for n in ('studio-launch.exe','studio-native.dll')) else 2
    try:return run()
    except Exception as e:ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | GAME MAKER',0x10);return 1
if __name__=='__main__':sys.exit(main())


