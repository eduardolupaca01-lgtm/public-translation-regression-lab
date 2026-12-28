"""Independent, verified Construct Classic x86 launch and live native cache."""
from pathlib import Path
import ctypes,hashlib,json,os,re,secrets,subprocess,sys,time,collections,itertools
import translate as opus
import classic_catalog as c
HERE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent));FLAG=0x08000000 if os.name=='nt' else 0
# Preserve gameplay numbers, tags, line separators and placeholders.
opus.CONTROL=re.compile(r"(\[/?(?:b|i|u|s|color|size|font|tag|icon|br)(?:=[^\]\r\n]{0,128})?\]|(?<!\w)[+-]?\d+(?:[.,]\d+)*(?:%)?(?!\w)|"+opus.CONTROL.pattern[1:-1]+r")",re.I)
opus.DICTIONARY.update({'New Game':'Nueva partida','Start Game':'Iniciar partida','Main Menu':'Menú principal','Settings':'Configuración','Notifications':'Notificaciones','News':'Noticias','District':'Distrito','Districts':'Distritos','Buildings':'Edificios','Construction':'Construcción','Skills':'Habilidades','Inventory':'Inventario','Character':'Personaje','Characters':'Personajes','Relationships':'Relaciones','Information':'Información','Tooltip':'Ayuda','Tutorial':'Tutorial','Attack':'Atacar','Defend':'Defender','Confirm':'Confirmar','Cancel':'Cancelar','Continue':'Continuar','Back':'Atrás','Close':'Cerrar','Exit':'Salir'})
def read(p,limit=65536):
 if not c.regular(p) or p.stat().st_size>limit:raise ValueError('IA_CONSTRUCT_CLASSIC_ARCHIVO')
 return p.read_bytes()
def report(side,**d):
 try:opus.atomic(side/'status.json',json.dumps(dict(revision=c.REV,**d),ensure_ascii=True,separators=(',',':')).encode())
 except OSError:pass
def acquire(side):
 from ctypes import wintypes as w
 k=ctypes.WinDLL('kernel32',use_last_error=True);k.CreateMutexW.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR];k.CreateMutexW.restype=w.HANDLE;k.CloseHandle.argtypes=[w.HANDLE]
 h=k.CreateMutexW(None,True,'Local\\IAConstructClassic-'+hashlib.sha256(str(side).lower().encode()).hexdigest())
 if not h or ctypes.get_last_error()==183:
  if h:k.CloseHandle(h)
  raise ValueError('IA_CONSTRUCT_YA_ABIERTO')
 return h
def verify():
 import psutil
 exe0=Path(sys.executable).resolve();root=exe0.parent;side=root/'IA Traductora'/'.local'/'CONSTRUCT-CLASSIC'
 for p in (root,side.parent.parent,side.parent,side):
  if not c.safe_dir(p):raise ValueError('IA_CONSTRUCT_CLASSIC_RUTA')
 r=json.loads(read(root/c.RECEIPT));name=r.get('game')
 if r.get('schema')!='ia-construct-classic-v2' or r.get('revision')!=c.REV or r.get('motor')!=28 or r.get('launcher_sha256')!=c.filehash(exe0):raise ValueError('IA_CONSTRUCT_CLASSIC_RECIBO')
 if not isinstance(name,str) or Path(name).name!=name or any(x in name for x in '/\\:') or not name.lower().endswith('.exe'):raise ValueError('IA_CONSTRUCT_CLASSIC_EXE')
 game=root/name
 if r.get('game_sha256')!=c.PIN or c.filehash(game)!=c.PIN:raise ValueError('IA_CONSTRUCT_CLASSIC_PERFIL_CAMBIADO')
 if not c.regular(root/'python26.dll'):raise ValueError('IA_CONSTRUCT_CLASSIC_PYTHON26_FALTA')
 for p in psutil.process_iter(['exe']):
  try:
   if p.info['exe'] and Path(p.info['exe']).resolve()==game:raise ValueError('CIERRA_EL_JUEGO_PRIMERO')
  except (psutil.NoSuchProcess,psutil.AccessDenied,OSError):pass
 pins=r.get('opus');eng=side/'engine'
 if not isinstance(pins,dict) or len(pins)<11 or 'siglus/IATraductoraSiglus.exe' not in pins:raise ValueError('IA_CONSTRUCT_CLASSIC_OPUS_PINS')
 for n,h in pins.items():
  if n=='siglus/IATraductoraSiglus.exe':p=eng/'IATraductoraSiglus.exe'
  elif n.startswith(('models/opus_en_es/','models/opus_ja_es/')) and not any(x in n for x in '\\:') and '..' not in n.split('/'):p=eng/n
  else:raise ValueError('IA_CONSTRUCT_CLASSIC_OPUS_RUTA')
  if c.filehash(p)!=h:raise ValueError('IA_CONSTRUCT_CLASSIC_OPUS_HASH')
 return root,game,side,eng/'IATraductoraSiglus.exe'
class Cache:
 def __init__(self,q,rows,composites,protected,ascii_only=False):
  self.q=q;self.rows=rows;self.composites=composites;self.protected=protected;self.ascii=ascii_only
  self.wire={};self.resolved={};self.pending=collections.deque(rows);self.alias_pending=collections.deque(composites);self.urgent=collections.deque();self.asked=set();self.dirty=True;self.last=0
  self.rows_set=set(rows)
 def put(self,s,t):
  b=c.wire_text(t,self.ascii)
  if not b or len(b)>16384:return
  for a in c.wire_keys(s):
   if len(self.wire)>=100000:break
   target=a if t==s else b
   if self.wire.get(a)!=target:self.wire[a]=target;self.dirty=True
 def resolve(self,s):
  if s in self.resolved:return True
  if s in self.protected:self.resolved[s]=s;self.put(s,s);return True
  if not c.visible(s):return True
  fs=list(opus.fragments(s))
  if not fs:return True
  if any(self.q.lookup(f) is None for f in fs):
   if all(self.q.lookup(f) is not None or opus.key(f) in self.q.rejected for f in fs):
    self.resolved[s]=s;self.put(s,s);return True
   return False
  t=self.q.complete(s);self.resolved[s]=t;self.put(s,t);return True
 def request(self,s):
  if s in self.resolved or s in self.asked or len(self.asked)>=60000:return
  self.asked.add(s)
  if s in self.protected:self.resolve(s);return
  self.q.add(s,'visible',high=True,urgent=True);self.urgent.append(s)
  # Priority for nearby originally indexed dialogue lines, not a full-game stall.
  if s in self.composites:
   for f in self.composites[s][0]:
    if f not in self.resolved:self.q.add(f,'context',high=True,urgent=True)
 def cycle(self,path,budget=900,force=False):
  for queue,limit in ((self.urgent,min(1500,len(self.urgent))),(self.pending,min(budget,len(self.pending)))):
   for _ in range(limit):
    s=queue.popleft()
    if not self.resolve(s):queue.append(s)
  for _ in range(min(budget,len(self.alias_pending))):
   s=self.alias_pending.popleft();parts,sep=self.composites[s]
   if s in self.resolved:continue
   if all(x in self.resolved for x in parts):
    t=sep.join(self.resolved[x] for x in parts);self.resolved[s]=t;self.put(s,t)
   else:self.alias_pending.append(s)
  if self.dirty and (force or time.monotonic()-self.last>=.65):
   opus.atomic(path,c.map_bytes(self.wire));self.last=time.monotonic();self.dirty=False
def native_state(path):
 try:return json.loads(read(path))
 except (OSError,ValueError,TypeError):return {}
def main():
 if '--self-test' in sys.argv:return 0 if (HERE/'classic-launch.exe').is_file() and (HERE/'classic-native.dll').is_file() else 1
 root,game,side,engine=verify();h=acquire(side);q=None;helper=None
 try:
  ctypes.windll.kernel32.SetDllDirectoryW(None)
  # Shift is always an original-game escape path. No hook or resource changes.
  if ctypes.windll.user32.GetAsyncKeyState(0x10)&0x8000:subprocess.Popen([str(game)],cwd=root);return 0
  # All session files live beside translator only. Unique token prevents stale requests.
  token=secrets.token_hex(16);mp=side/('map-'+token+'.bin');req=side/('requests-'+token+'.bin');ns=side/('native-'+token+'.json')
  for p in side.glob('map-*.bin'):
   if c.regular(p):p.unlink()
  for p in side.glob('requests-*.bin'):
   if c.regular(p):p.unlink()
  for p in side.glob('native-*.json'):
   if c.regular(p):p.unlink()
  first=side/'first-launch-v2.json';first_time=not first.exists()
  start=time.monotonic();rows,composites,protected,stats=c.scan(root)
  if not rows:raise ValueError('IA_CONSTRUCT_CLASSIC_CATALOGO_VACIO')
  q=opus.Work(side,engine)
  for i,s in enumerate(rows):q.add(s,'catalogo',high=i<2500)
  q.start()
  ascii_only=False
  try:ascii_only=json.loads(read(side/'preferences-v2.json',4096)).get('ascii') is True
  except (OSError,ValueError,TypeError,AttributeError):pass
  cache=Cache(q,rows,composites,protected,ascii_only)
  cache.cycle(mp,budget=len(rows)+len(composites),force=True)
  # Deadline measured before catalog scan. No second 15s gate on repeat launches.
  end=start+15 if first_time else time.monotonic()
  while time.monotonic()<end:
   if q.state.startswith('worker-error'):break
   cache.cycle(mp,budget=1500)
   report(side,state='PREPARANDO',remaining=round(max(0,end-time.monotonic()),1),catalog=stats,**q.count());time.sleep(.12)
  cache.cycle(mp,budget=2500,force=True)
  env=os.environ.copy();env.update(IA_CC_SIDE=str(side),IA_CC_TOKEN=token)
  helper=subprocess.Popen([str(HERE/'classic-launch.exe'),str(game),str(HERE/'classic-native.dll')],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAG)
  # The helper waits for the exact child process; game starts once.
  import threading
  launch_info={}
  def recv():
   try:launch_info.update(json.loads(helper.stdout.readline(4096)))
   except (ValueError,OSError,TypeError):pass
  threading.Thread(target=recv,daemon=True).start()
  offset=0;last=0;marked=False
  while helper.poll() is None:
   offset,queries=c.read_requests(req,offset)
   for s in queries:cache.request(s)
   cache.cycle(mp,budget=1100)
   native=native_state(ns)
   if not marked and launch_info.get('pid',0)>0 and launch_info.get('attach')==0:
    if first_time:opus.atomic(first,json.dumps({'schema':2,'time':int(time.time())}).encode())
    marked=True
   if time.monotonic()-last>=.7:
    report(side,state='EN_JUEGO',catalog=stats,launch=launch_info,native=native,ready_native=len(cache.wire),requests=len(cache.asked),prep_first=first_time,**q.count());last=time.monotonic()
   time.sleep(.10)
  report(side,state='CERRADO',catalog=stats,launch=launch_info,native=native_state(ns),ready_native=len(cache.wire),requests=len(cache.asked),exit=helper.returncode,**q.count())
  return 0
 finally:
  if q:
   owned=[]
   try:
    import psutil
    if q.proc:owned=psutil.Process(q.proc.pid).children(recursive=True)
   except Exception:pass
   q.close()
   for p in owned:
    try:p.terminate()
    except Exception:pass
   try:
    _,alive=psutil.wait_procs(owned,timeout=2)
    for p in alive:p.kill()
   except Exception:pass
  ctypes.windll.kernel32.ReleaseMutex(ctypes.c_void_p(h));ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(h))
if __name__=='__main__':
 try:sys.exit(main())
 except Exception as e:
  if os.name=='nt':ctypes.windll.user32.MessageBoxW(None,str(e),'IA Traductora | CONSTRUCT CLASSIC',0x10)
  sys.exit(1)
