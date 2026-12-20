"""Activación reversible del gestor CLR, sin duplicar ni modificar los binarios del juego."""
import base64,hashlib,json,re
from pathlib import Path
LAUNCHER="3ecd1742f907a803800c3213c8473a25b6996391d9045b6355e701bd550fc2ab"
CONFIG="6c4df659b675664a57d17f0dd0a3d064be1a6ba538daa9efb5c22e2abc8bd727"
DLL="IA.Bakin.Managed.dll"
POINTER=".ia-bakin-session-v4"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def make_config(raw,asm):
    if not re.fullmatch(r"IA\.Bakin\.Managed, Version=1\.0\.0\.0, Culture=neutral, PublicKeyToken=[0-9a-f]{16}",asm):raise ValueError("BAKIN_ASM")
    if raw.count(b'</runtime>')!=1 or b'appDomainManager' in raw or b'<!DOCTYPE' in raw.upper():raise ValueError("BAKIN_CONFIG")
    line=('    <appDomainManagerAssembly value="'+asm+'" />\r\n    <appDomainManagerType value="IA.Bakin.Inicio" />\r\n  ').encode('ascii')
    return raw.replace(b'</runtime>',line+b'</runtime>')
class Activation:
    def __init__(self,home,parent,digest,atom,safe,config_hash=CONFIG):
        self.dir=home/'data';self.config=self.dir/'bakinplayer.exe.config'
        self.dll=self.dir/DLL;self.pointer=self.dir/POINTER
        self.journal=parent/'bakin-activacion-v4.json'
        self.hash=digest;self.atom=atom;self.safe=safe;self.config_hash=config_hash
        if not all(safe(p) for p in (home,self.dir,parent,self.config)):raise ValueError('BAKIN_RUTA')
    def recover(self):
        if not self.journal.exists():return
        if not self.safe(self.journal):raise ValueError('BAKIN_RECIBO')
        r=json.loads(self.journal.read_text('utf8'))
        original=base64.b64decode(r['original'],validate=True)
        if sha(original)!=self.config_hash or sha(make_config(original,r['assembly']))!=r['active']:raise ValueError('BAKIN_RECIBO')
        current=self.hash(self.config)
        if current not in (self.config_hash,r['active']):raise ValueError('BAKIN_CONFIG_CAMBIADA')
        # Comprobar todo antes de retirar nada.
        for f,k in ((self.dll,'dll'),(self.pointer,'pointer')):
            if f.exists() and self.hash(f)!=r[k]:raise ValueError('BAKIN_ARCHIVO_DISTINTO')
        if current!=self.config_hash:self.atom(self.config,original)
        for f in (self.pointer,self.dll):
            if f.exists():f.unlink()
        self.journal.unlink()
    def begin(self,exchange):
        self.recover()
        if self.hash(self.config)!=self.config_hash:raise ValueError('BAKIN_CONFIG_ORIGINAL')
        if self.dll.exists() or self.pointer.exists():raise ValueError('BAKIN_ADAPTADOR_EXISTENTE')
        source=Path(__file__).with_name(DLL)
        name=source.with_suffix('.name').read_text('ascii').strip()
        original=self.config.read_bytes();active=make_config(original,name)
        binary=source.read_bytes();pointer=str(exchange.resolve()).encode('utf8')
        rec=dict(original=base64.b64encode(original).decode('ascii'),active=sha(active),assembly=name,dll=sha(binary),pointer=sha(pointer))
        self.atom(self.journal,json.dumps(rec,separators=(',',':')).encode())
        try:
            self.atom(self.dll,binary);self.atom(self.pointer,pointer)
            self.atom(self.config,active)
            if self.hash(self.config)!=rec['active']:raise ValueError('BAKIN_ACTIVACION')
        except BaseException:
            self.recover();raise
        return name
    def restore_config(self):
        if self.journal.exists():
            r=json.loads(self.journal.read_text('utf8'))
            original=base64.b64decode(r['original'],validate=True)
            if sha(original)!=self.config_hash or sha(make_config(original,r['assembly']))!=r['active']:raise ValueError('BAKIN_RECIBO')
            if self.hash(self.config)==r['active']:self.atom(self.config,original)
            elif self.hash(self.config)!=self.config_hash:raise ValueError('BAKIN_CONFIG_CAMBIADA')
