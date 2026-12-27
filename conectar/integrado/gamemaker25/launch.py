"""Game Maker IA V0.3 — Pixel Game Maker MV, native TextData only."""
import ctypes, hashlib, json, os, secrets, stat, struct, subprocess, sys, time
from pathlib import Path
import translate as opus
import fontfix,layout

REV = 'gamemaker-v0.3'
RECEIPT = '.ia-gamemaker-install-v1'
BUNDLE = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
FLAG = 0x08000000 if os.name == 'nt' else 0
def regular(p):
    try:
        s=p.lstat()
        return stat.S_ISREG(s.st_mode) and not (getattr(s,'st_file_attributes',0)&0x400)
    except OSError:return False
def safe_dir(p):
    s=p.lstat()
    return stat.S_ISDIR(s.st_mode) and not (getattr(s,'st_file_attributes',0)&0x400)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read_json(p,limit=32<<20):
    if not regular(p) or p.stat().st_size>limit:raise ValueError('JSON_PATH')
    return json.loads(p.read_bytes())
def report(p,**data):
    opus.atomic(p,json.dumps(dict(revision=REV,**data),ensure_ascii=False).encode())
def verify():
    self=Path(sys.executable).resolve();root=self.parent
    r=read_json(root/RECEIPT,65536)
    if r.get('schema')!='ia-gamemaker-install-v1' or r.get('motor')!=25 or r.get('revision')!=REV or r.get('launcher_sha256')!=digest(self):raise ValueError('RECIBO_NO_VERIFICADO')
    name=r.get('game')
    if not isinstance(name,str) or Path(name).name!=name or any(c in name for c in '/\\:') or not name.lower().endswith('.exe'):raise ValueError('EXE_PATH')
    exe=root/name;side=root/'IA Traductora'/'.local'/'GAMEMAKER'
    for p in (root,side.parent.parent,side.parent,side,root/'Resources',root/'Resources'/'data'):
        if not safe_dir(p):raise ValueError('DIR_NO_VERIFICADO')
    for path,pin in [(exe,'game_sha256'),(root/'libcocos2d.dll','cocos_sha256'),(root/'Resources'/'data'/'project.json','project_sha256'),(root/'Resources'/'data'/'info.json','info_sha256')]:
        if not regular(path) or digest(path)!=r.get(pin):raise ValueError('RECURSO_CAMBIO_REINSTALAR')
    return root,exe,side,r
def worker(side,pins):
    if not isinstance(pins,dict) or 'siglus/IATraductoraSiglus.exe' not in pins or len(pins)<11:raise ValueError('OPUS_PINS')
    engine=side/'engine'
    for n,h in pins.items():
        if n=='siglus/IATraductoraSiglus.exe':p=engine/'IATraductoraSiglus.exe'
        elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(c in n for c in '\\:') and '..' not in n.split('/'):p=engine/n
        else:raise ValueError('OPUS_PATH')
        if not regular(p) or digest(p)!=h:raise ValueError('OPUS_HASH')
    return engine/'IATraductoraSiglus.exe'
def acquire(root,prep=False):
    from ctypes import wintypes as w
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE
    h=k.CreateMutexW(None,True,'Local\\IAGameMaker'+('Prepare' if prep else '')+'-'+hashlib.sha256(str(root).lower().encode()).hexdigest())
    if not h:raise OSError(ctypes.get_last_error())
    if ctypes.get_last_error()==183:k.CloseHandle(ctypes.c_void_p(h));return None
    return h
def release(h):
    if h:
        ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(h));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(h))
def catalogue(root,side,r):
    f=side/'catalog-v3.json'
    try:
        c=read_json(f)
        if c.get('project_sha256')==r['project_sha256'] and c.get('schema')=='ia-pgmm-text-v3':return c
    except (OSError,ValueError):pass
    job=subprocess.run([str(BUNDLE/'pgmm-scan.exe'),str(root)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=FLAG,timeout=120)
    if job.returncode:raise ValueError('SCAN_'+job.stderr.decode('ascii','replace').strip()[:70])
    c=json.loads(job.stdout)
    if c.get('schema')!='ia-pgmm-text-v3' or not c.get('rows'):raise ValueError('CATALOG_SCHEMA')
    c['project_sha256']=r['project_sha256'];opus.atomic(f,json.dumps(c,ensure_ascii=False).encode());return c
def catalog_rows(c):
    # Each unique original text gets one stable ID. Include both supported
    # locales, so switching languages never requires a second installation.
    data={};rows=[]
    for r in c['rows']:
        t=r['text']
        if t not in data:
            data[t]=len(rows);rows.append((len(rows)+1,t,r['group'],[r]))
        else:rows[data[t]][3].append(r)
    return rows
def priority(row):
    g=row[2].lower()
    return 0 if any(s in g for s in ('menu','tutorial','popup','option','stage','save','設定','メニュー','選択','ステージセレクト','操作説明','セーブ','タイトル','op_','prologue','intro')) else 1 if 'adv' in g else 2
def map_data(rows,work,c,fonts):
    buf=bytearray(b'IAPG1\0\0\0'+struct.pack('<I',len(rows)));ready=0;resolved=0;wrapped=0;overflow=0;normalized=0
    for i,src,_,contexts in rows:
        targets=list(opus.fragments(src))
        complete=all(work.lookup(t) is not None for t in targets)
        dst=work.complete(src) if complete else ''
        if complete:resolved+=1
        if dst==src or not dst.strip() or opus.CONTROL.findall(src)!=opus.CONTROL.findall(dst):dst=''
        if dst:
            dst,modified,over,folded=layout.format_text(src,dst,contexts,c,fonts)
            wrapped+=modified;overflow+=over;normalized+=folded;ready+=1
        a=src.encode('utf8');b=dst.encode('utf8')
        if len(b)>65536:b=b''
        buf.extend(struct.pack('<III',i,len(a),len(b))+a+b)
    if len(buf)>32<<20:raise ValueError('MAP_LIMIT')
    return bytes(buf),ready,resolved,wrapped,overflow,normalized
def safe_fonts(root,side):
    try:return fontfix.original_metrics(root,side)
    except Exception:return {},0,1
def prep(root,side,r):
    h=acquire(root,True)
    # An installer may already be preparing this exact version. Avoid a
    # second worker; if upgrading while the old prep is still active, let
    # it finish before the new display map is written.
    deadline=time.monotonic()+120
    while not h and not (side/"map-v3.bin").is_file() and time.monotonic()<deadline:
        time.sleep(.5);h=acquire(root,True)
    if not h:return
    w=None
    p=side/'diagnostico-prep.json'
    try:
        report(p,state='indexando')
        fonts,missing_glyphs,fontfails=safe_fonts(root,side)
        c=catalogue(root,side,r);rows=catalog_rows(c)
        w=opus.Work(side,worker(side,r['opus']))
        for row in sorted(rows,key=priority):w.add(row[1],'textList',high=priority(row)==0)
        by={row[0]:row[1] for row in rows};offsets={};last=None;w.start()
        while True:
            # Only known catalogue IDs are accepted from the native bridge.
            for f in side.glob('requests-*.bin'):
                if not regular(f) or f.stat().st_size>200000:continue
                at=offsets.get(f,0)
                with f.open('rb') as s:s.seek(at);b=s.read()
                b=b[:len(b)//4*4];offsets[f]=at+len(b)
                for (i,) in struct.iter_unpack('<I',b):
                    if i in by:w.add(by[i],'visible',high=True,urgent=True)
            raw,ready,resolved,wrapped,overflow,normalized=map_data(rows,w,c,fonts)
            hsh=hashlib.sha256(raw).digest()
            if hsh!=last:opus.atomic(side/'map-v3.bin',raw);last=hsh
            n=w.count()
            report(p,state='preparando' if n['pending'] else 'listo',entries=len(c['rows']),unique=len(rows),translated_rows=ready,resolved_rows=resolved,format=c['format'],engine_version=c['version'],fonts=c['fonts'],bitmap_fonts=c['bitmap_fonts'],letter_layouts=c['letter_layouts'],wrapped=wrapped,layout_overflow=overflow,font_glyphs_missing=missing_glyphs,font_failures=fontfails,normalized_rows=normalized,plugin_geometry_rows=sum(bool(x.get("plugin_width")) for x in c["rows"]),opus=n)
            if not n['pending'] or n['opus'].startswith('worker-error'):return
            time.sleep(.24)
    except Exception as e:
        report(p,state='error',error=str(e)[:120])
    finally:
        if w:w.close()
        release(h)
def run_game(root,exe,side,r):
    from hud import HUD
    from winlaunch import game_running, clean_environment, reset_dll_directory
    h=acquire(root)
    if not h:return
    hud=None;proc=None
    try:
        if game_running(exe):raise ValueError('El juego ya está abierto. Ciérralo primero.')
        if ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000:
            subprocess.Popen([str(exe)],cwd=root);return
        # Use only the V0.3 display map. No stale V0.2 glyph fallback.
        env=clean_environment()
        subprocess.Popen([sys.executable,'--prepare'],cwd=root,env=env,creationflags=FLAG)
        until=time.monotonic()+4.0
        while not (side/'map-v3.bin').is_file() and time.monotonic()<until:time.sleep(.10)
        token=secrets.token_hex(16);env=dict(clean_environment(),IA_PGMM_SIDE=str(side),IA_PGMM_TOKEN=token)
        reset_dll_directory()
        t=time.monotonic()
        proc=subprocess.Popen([str(BUNDLE/'pgmm-launch.exe'),str(exe),str(BUNDLE/'pgmm-native.dll')],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAG)
        start=json.loads(proc.stdout.readline(4096));pid=start['pid'];elapsed=round(time.monotonic()-t,2)
        if not pid:raise ValueError('No se pudo abrir el juego original.')
        hud=HUD();np=side/('native-'+token+'.json')
        while proc.poll() is None:
            try:n=read_json(np,65536)
            except (OSError,ValueError):n={}
            try:p=read_json(side/'diagnostico-prep.json',65536)
            except (OSError,ValueError):p={}
            o=p.get('opus',{})
            info=(f'GAME MAKER V0.3 · OPUS {o.get("opus","preparando")}\n'
                  f'Inicio original: {elapsed}s · x86\n'
                  f'Nativo: {n.get("hook","esperando" if start["attach"]==0 else "sin conexión")} · PID {pid}\n'
                  f'Textos: {p.get("translated_rows",0)}/{p.get("unique",0)} · preparados {p.get("resolved_rows",0)}\n'
                  f'Reemplazos nativos {n.get("applied",0)} · pendientes {o.get("pending",0)}\n'
                  f'Leídos {n.get("seen",0)} · sin caché {n.get("missing",0)}\n'
                  f'Caracteres compatibles: {p.get("normalized_rows",0)} textos · glifos faltantes {p.get("font_glyphs_missing",0)}\n'
                  f'Reflujo {p.get("wrapped",0)} · geometria {p.get("plugin_geometry_rows",0)} · revisar {p.get("layout_overflow",0)}\n'
                  f'Recursos {p.get("format","escaneando")} · imágenes no modificadas')
            hud.tick(pid,info)
            report(side/'diagnostico.json',state='jugando',start=start,launch_seconds=elapsed,native=n,preparation=p,hud=hud.diagnostics())
            time.sleep(.3)
        report(side/'diagnostico.json',state='cerrado',start=start,exit_code=proc.returncode,native=n if 'n' in locals() else {},preparation=p if 'p' in locals() else {})
    finally:
        if hud:hud.close()
        # Never terminate the original game to force a translator restart.
        release(h)
def main():
    if '--self-test' in sys.argv:
        return 0 if all((BUNDLE/n).is_file() for n in ('pgmm-scan.exe','pgmm-launch.exe','pgmm-native.dll')) else 2
    try:
        root,exe,side,r=verify()
        if '--prepare' in sys.argv:prep(root,side,r)
        else:run_game(root,exe,side,r)
        return 0
    except Exception as e:
        if '--prepare' not in sys.argv:
            ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | GAME MAKER',0x10)
        return 1
if __name__=='__main__':sys.exit(main())
