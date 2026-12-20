"""Activación reversible del gestor CLR, sin duplicar ni modificar los binarios del juego."""
import base64,hashlib,json,re
from pathlib import Path
LAUNCHER="3ecd1742f907a803800c3213c8473a25b6996391d9045b6355e701bd550fc2ab"
CONFIG="6c4df659b675664a57d17f0dd0a3d064be1a6ba538daa9efb5c22e2abc8bd727"
# Perfiles de reproductores auditados: coincidencia completa, no por nombre de juego,
# idioma, versión declarada o simple presencia de un archivo .rbpack.
PROFILES={
    LAUNCHER:dict(version="2.6.0.4",lang="en",files={
        "bakinplayer.exe":"aae25170fe832b6e5fc467a8cca97861ba7de0b102a4756bd9a352279b552e32",
        "bakinplayer.pak":"6701c41d305dddca80c94e879644b1f5d017d0548b462e497c6cdc6bf0c0b449",
        "bakinengine.dll":"3791fa8bf0628d64c5990fd6c2a7f8468fbb5aeda86da75e7432f4202e26e237",
        "common.dll":"c892f8d47353c5b27b1cb03fd2686a5af013f7dc861d79da3f01a192085265a3"},config=CONFIG),
    "3158f751fa026683e947505d8ca5bc27331ef28fde8eff11ec910aab29e96ddd":dict(version="2.7.0.4",lang="ja",files={
        "bakinplayer.exe":"c7bc693fa4f4a9261aa2ffb7180aa28856f1d9e316bdc112fbf5b28fa7816ae3",
        "bakinplayer.pak":"1725652324844653a1f28f342f04058c7cd2426ab4b65bb6b8e38453e213ff49",
        "bakinengine.dll":"af857e8f4eb907c039a4b188535e2f91ea4a1ae617e209d1c14ff70034ca53ce",
        "common.dll":"09cfe58cfe5fbf833431a2ed52ad651b94895b90ec1bfb8068eade30cdc21e8d"},config=CONFIG),
}
def recognize(data,launcher,hashfile,launcher_path=None,journal=None):
    profile=PROFILES.get(launcher)
    if profile is None:
        if launcher_path is None:return None,"BAKIN_EDICION_NO_VERIFICADA"
        from bakin_probe import probe,ordinary
        profile,reason=probe(data,launcher_path,hashfile)
        if not profile:return None,reason
        try:
            cfg=data/'bakinplayer.exe.config'
            if not ordinary(cfg,512<<10):return None,"BAKIN_CONFIG_DISTINTA"
            raw=cfg.read_bytes()
            if journal is not None and journal.exists():
                if not ordinary(journal,2<<20):return None,"BAKIN_RECIBO"
                rec=json.loads(journal.read_text('utf8'));original=base64.b64decode(rec['original'],validate=True)
                if sha(make_config(original,rec['assembly']))!=rec['active'] or sha(raw) not in (sha(original),rec['active']):return None,"BAKIN_RECIBO"
                raw=original
            make_config(raw,"IA.Bakin.Managed, Version=1.0.0.0, Culture=neutral, PublicKeyToken=0000000000000000")
            profile['config']=sha(raw)
            return profile,""
        except (OSError,ValueError,KeyError,TypeError):return None,"BAKIN_CONFIG_NO_COMPATIBLE"
    for name,expected in profile["files"].items():
        try:actual=hashfile(data/name)
        except (OSError,ValueError):return None,"BAKIN_COMPONENTE_AUSENTE_"+name
        if actual!=expected:return None,"BAKIN_COMPONENTE_DISTINTO_"+name
    # La configuración se comprueba/restaura aparte mediante el recibo transaccional.
    return profile,""
DLL="IA.Bakin.Managed.dll"
POINTER=".ia-bakin-session-v4"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def make_config(raw,asm):
    if not re.fullmatch(r"IA\.Bakin\.Managed, Version=1\.0\.0\.0, Culture=neutral, PublicKeyToken=[0-9a-f]{16}",asm):raise ValueError("BAKIN_ASM")
    if len(raw)>512<<10 or b'appdomainmanager' in raw.lower() or b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError("BAKIN_CONFIG")
    from xml.etree import ElementTree
    try:root=ElementTree.fromstring(raw)
    except ElementTree.ParseError:raise ValueError("BAKIN_CONFIG")
    if root.tag!='configuration' or len(root.findall('runtime'))>1:raise ValueError("BAKIN_CONFIG")
    line=('    <appDomainManagerAssembly value="'+asm+'" />\r\n    <appDomainManagerType value="IA.Bakin.Inicio" />\r\n  ').encode('ascii')
    if raw.count(b'</runtime>')==1:return raw.replace(b'</runtime>',line+b'</runtime>')
    if len(root.findall('runtime'))==0 and raw.count(b'</configuration>')==1:
        return raw.replace(b'</configuration>',b'<runtime>\r\n'+line+b'</runtime>\r\n</configuration>')
    if len(root.findall('runtime'))==1:
        match=re.search(rb'<runtime\s*/>',raw)
        if match:return raw[:match.start()]+b'<runtime>\r\n'+line+b'</runtime>'+raw[match.end():]
    raise ValueError("BAKIN_CONFIG")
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
