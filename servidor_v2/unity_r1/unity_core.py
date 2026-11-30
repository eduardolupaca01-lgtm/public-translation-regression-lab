"""Independent Unity R1 laboratory. Never writes game files or runs a game."""
from pathlib import Path
import csv, hashlib, json, re, urllib.request
from collections import Counter
from dataclasses import dataclass

ENGINE_SLOT = 5
TOKEN = re.compile(r'<[^<>\r\n]+>|\{[^{}\r\n]+\}|%(?:\d+\$)?[sdif]|\[[A-Za-z0-9_ +.-]+\]')
NUMBER = re.compile(r'(?<!\w)\d+(?:[.,:/]\d+)*(?:%)?')
# Unknown or malformed markup is deliberately not reconstructed in this pilot.
PAIRED = {'b','i','u','s','color','size','font','mark','link','alpha','voffset','cspace','mspace','nobr','style','align','indent','line-height','line-indent','margin','rotate','sub','sup','width','material','font-weight'}
VOID = {'br','sprite','space','page','quad'}

def safe_file(root, path):
    root = Path(root).resolve(strict=True)
    path = Path(path)
    if not path.is_absolute(): path = root / path
    if not path.is_relative_to(root): raise ValueError('outside-root')
    cursor = root
    for item in path.relative_to(root).parts:
        if item in ('..', '.'): raise ValueError('unsafe-path')
        cursor /= item
        if cursor.is_symlink() or getattr(cursor, 'is_junction', lambda: False)(): raise ValueError('linked-path')
    if not cursor.is_file(): raise ValueError('not-file')
    return cursor

def detect(exe):
    exe = Path(exe).absolute()
    root = exe.parent.resolve(strict=True)
    exe = safe_file(root, root / exe.name)
    if exe.suffix.lower() != '.exe': raise ValueError('not-exe')
    with exe.open('rb') as f:
        head = f.read(64)
        if len(head) < 64 or head[:2] != b'MZ': raise ValueError('not-pe')
        offset = int.from_bytes(head[60:64], 'little')
        if offset < 64 or offset > 1048576: raise ValueError('not-pe')
        f.seek(offset); pe = f.read(6)
        if pe[:4] != b'PE\0\0' or len(pe) != 6: raise ValueError('not-pe')
    arch = {0x14c:'x86', 0x8664:'x64', 0xaa64:'arm64'}.get(int.from_bytes(pe[4:6], 'little'), 'unknown')
    data = exe.stem + '_Data/'
    def exists(p):
        try: safe_file(root, p); return True
        except (ValueError, OSError): return False
    marker = exists(data+'globalgamemanagers') or exists(data+'mainData') or exists(data+'data.unity3d')
    mono = exists(data+'Managed/Assembly-CSharp.dll') and not exists('GameAssembly.dll')
    il2cpp = exists('GameAssembly.dll') and exists(data+'il2cpp_data/Metadata/global-metadata.dat')
    mixed = exists(data+'Managed/Assembly-CSharp.dll') and exists('GameAssembly.dll')
    backend = ('ambiguous' if mixed else 'il2cpp' if il2cpp else 'mono' if mono else 'unknown') if marker else 'not-confirmed'
    return {'slot': ENGINE_SLOT, 'backend':backend, 'arch':arch, 'steam_hint':exists('steam_api.dll') or exists('steam_api64.dll'), 'installable':False}

def tokens(text):
    if not isinstance(text,str) or not text.strip(): raise ValueError('empty')
    if '\x00' in text: raise ValueError('nul')
    stack=[]
    for m in TOKEN.finditer(text):
        t=m.group()
        if not t.startswith('<'): continue
        body=t[1:-1].strip(); closing=body.startswith('/')
        name=re.split(r'[=\s/]',body.lstrip('/'),maxsplit=1)[0].lower()
        if name in VOID and not closing: continue
        if name not in PAIRED: raise ValueError('unknown-tag')
        if closing:
            if not stack or stack.pop()!=name: raise ValueError('unbalanced-tag')
        else: stack.append(name)
    stripped=TOKEN.sub('',text)
    if stack or any(x in stripped for x in ('<','>','{','}')): raise ValueError('unbalanced-tag')
    return tuple(TOKEN.findall(text)), Counter(NUMBER.findall(stripped)), text.count('\n')

def acceptable(source, result):
    try: return source != result and tokens(source)==tokens(result) and any(c.isalpha() for c in TOKEN.sub('',result))
    except ValueError: return False

def identity(game, context, language, source, model):
    return hashlib.sha256(json.dumps([game, context, language, 'es', source, model],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def inventory_csv(root, relative, language='en'):
    if language not in ('en','ja'): raise ValueError('language')
    file=safe_file(root,relative)
    with file.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if reader.fieldnames is None or len(set(reader.fieldnames))!=len(reader.fieldnames) or not {'Key',language}.issubset(reader.fieldnames): raise ValueError('schema')
        for row in reader:
            if None in row or row['Key'] is None or row[language] is None: raise ValueError('row')
            if row['Key'].strip() and row[language].strip(): yield row['Key'],row[language]

@dataclass
class Presentation:
    source: str = ''
    revision: int = 0
    alive: bool = True
    def observe(self, source):
        self.source=source; self.revision+=1; self.alive=True
        return self.revision,source
    def destroy(self): self.alive=False; self.revision+=1
    def complete(self, ticket, result):
        if not self.alive or ticket != (self.revision,self.source) or not acceptable(self.source,result): return None
        return result # complete string, never sliced to the original length

def fit(text, measure, width, height, base, minimum):
    """measure(text, size) -> actual renderer dimensions (fake only in unit tests)."""
    if not (0 < minimum <= base <= 256 and width > 0 and height > 0): raise ValueError('bounds')
    for size in range(base,minimum-1,-1):
        w,h=measure(text,size)
        if 0 <= w <= width and 0 <= h <= height: return {'text':text,'size':size,'status':'fit'}
    return {'text':text,'size':minimum,'status':'requires-native-reflow'}

def translate(port, token, source, text):
    """Client for the documented local Servidor worker; no worker bootstrap here."""
    if type(port) is not int or not 1024 <= port <= 65535 or not token or source not in ('en','ja'): raise ValueError('session')
    body=json.dumps({'source':source,'target':'es','text':text},ensure_ascii=False).encode()
    if len(body)>8192: raise ValueError('request-size')
    req=urllib.request.Request('http://127.0.0.1:%d/translate'%port,data=body,headers={'Content-Type':'application/json','X-IA-Token':token})
    # Do not use environment proxies or follow redirects with the session token.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): return None
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=3) as r:
        raw=r.read(65537)
    if len(raw)>65536: raise ValueError('response-size')
    result=json.loads(raw)
    if result.get('source')!=source or result.get('target')!='es' or not acceptable(text,result.get('translated')): raise ValueError('invalid-response')
    return result['translated']
