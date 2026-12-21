"""Activación reversible del gestor CLR, sin duplicar ni modificar los binarios del juego."""
import base64,hashlib,json,re
from pathlib import Path
LAUNCHER="3ecd1742f907a803800c3213c8473a25b6996391d9045b6355e701bd550fc2ab"
CONFIG="6c4df659b675664a57d17f0dd0a3d064be1a6ba538daa9efb5c22e2abc8bd727"
# Un reproductor CLR 4 puede distribuirse sin archivo de configuración.
EMPTY_CONFIG=b'<configuration><startup><supportedRuntime version="v4.0" /></startup></configuration>'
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
def recognize(data,launcher,hashfile,launcher_path=None,journal=None,diagnostic=None):
    profile=PROFILES.get(launcher)
    if profile is not None:
        # Conservar el camino rápido para el conjunto conocido. Una variante
        # del mismo lanzador no hereda ese perfil; se verifica por contrato.
        reason=''
        for name,expected in profile["files"].items():
            try:actual=hashfile(data/name)
            except (OSError,ValueError):reason="BAKIN_COMPONENTE_AUSENTE_"+name;break
            if actual!=expected:reason="BAKIN_COMPONENTE_DISTINTO_"+name;break
        if not reason and launcher_path is not None and not (data/'bakinplayer.exe.config').exists():
            # Una distribución conocida sin config se evalúa como variante.
            reason='BAKIN_CONFIG_AUSENTE'
        if not reason:return profile,""
        if launcher_path is None:return None,reason
        if diagnostic is not None:diagnostic['known_profile_mismatch']=reason
    if launcher_path is None:return None,"BAKIN_EDICION_NO_VERIFICADA"
    from bakin_probe import probe,ordinary
    profile,reason=probe(data,launcher_path,hashfile,diagnostic)
    if not profile:return None,reason
    try:
        if diagnostic is not None:diagnostic['phase']='bakinplayer.exe.config'
        cfg=data/'bakinplayer.exe.config'
        raw=None
        if cfg.exists() or cfg.is_symlink():
            if not ordinary(cfg,512<<10):return None,"BAKIN_CONFIG_DISTINTA"
            raw=cfg.read_bytes()
        if journal is not None and (journal.exists() or journal.is_symlink()):
            if not ordinary(journal,2<<20):return None,"BAKIN_RECIBO"
            rec=json.loads(journal.read_text('utf8'));original,base=receipt_original(rec)
            if (sha(raw) if raw is not None else None) not in (base,rec['active']):return None,"BAKIN_RECIBO"
            raw=original
        make_config(raw if raw is not None else EMPTY_CONFIG,"IA.Bakin.Managed, Version=1.0.0.0, Culture=neutral, PublicKeyToken=0000000000000000")
        profile['config']=sha(raw) if raw is not None else None
        profile['config_source']='archivo' if raw is not None else 'temporal'
        if diagnostic is not None:diagnostic.update(phase='verificado',config_source=profile['config_source'])
        return profile,""
    except (OSError,ValueError,KeyError,TypeError) as ex:
        if diagnostic is not None:diagnostic.update(exception=type(ex).__name__,reason='BAKIN_CONFIG_NO_COMPATIBLE')
        return None,"BAKIN_CONFIG_NO_COMPATIBLE"

def runtime_manifest(profile):
    files=profile['files']
    expected={key:files[key] for key in ('bakinengine.dll','common.dll')}
    expected['bakinplayer.exe']=profile.get('player_sha') or files['bakinplayer.exe']
    if not all(re.fullmatch('[0-9a-f]{64}',v) for v in expected.values()):raise ValueError('BAKIN_MANIFIESTO_RUNTIME')
    return ''.join(k+'\t'+v+'\n' for k,v in sorted(expected.items())).encode('ascii')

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
def receipt_original(r):
    original=base64.b64decode(r['original'],validate=True)
    present=r.get('original_present',True)
    if type(present) is not bool or (not present and original):raise ValueError('BAKIN_RECIBO')
    if sha(make_config(original if present else EMPTY_CONFIG,r['assembly']))!=r['active']:raise ValueError('BAKIN_RECIBO')
    return (original,sha(original)) if present else (None,None)

class Activation:
    def __init__(self,home,parent,digest,atom,safe,config_hash=CONFIG):
        self.dir=home/'data';self.config=self.dir/'bakinplayer.exe.config'
        self.dll=self.dir/DLL;self.pointer=self.dir/POINTER
        self.journal=parent/'bakin-activacion-v4.json'
        self.hash=digest;self.atom=atom;self.safe=safe;self.config_hash=config_hash
        if not all(safe(p) for p in (home,self.dir,parent)):raise ValueError('BAKIN_RUTA')
        if self.present(self.config) and not safe(self.config):raise ValueError('BAKIN_RUTA')
    @staticmethod
    def present(path):
        # lstat distingue ausencia real de un enlace roto/reparse point.
        try:path.lstat();return True
        except FileNotFoundError:return False
    def current_config_hash(self):
        return self.hash(self.config) if self.present(self.config) else None
    def read_receipt(self):
        if not self.safe(self.journal):raise ValueError('BAKIN_RECIBO')
        r=json.loads(self.journal.read_text('utf8'))
        original,base=receipt_original(r)
        if base!=self.config_hash:raise ValueError('BAKIN_RECIBO')
        return r,original
    def restore_original(self,original):
        if original is None:self.config.unlink()
        else:self.atom(self.config,original)
    def recover(self):
        if not self.present(self.journal):return
        r,original=self.read_receipt()
        current=self.current_config_hash()
        if current not in (self.config_hash,r['active']):raise ValueError('BAKIN_CONFIG_CAMBIADA')
        # Comprobar todo antes de retirar nada.
        for f,k in ((self.dll,'dll'),(self.pointer,'pointer')):
            if self.present(f) and self.hash(f)!=r[k]:raise ValueError('BAKIN_ARCHIVO_DISTINTO')
        if current!=self.config_hash:self.restore_original(original)
        for f in (self.pointer,self.dll):
            if self.present(f):f.unlink()
        self.journal.unlink()
    def begin(self,exchange):
        self.recover()
        if self.current_config_hash()!=self.config_hash:raise ValueError('BAKIN_CONFIG_ORIGINAL')
        if self.present(self.dll) or self.present(self.pointer):raise ValueError('BAKIN_ADAPTADOR_EXISTENTE')
        source=Path(__file__).with_name(DLL)
        name=source.with_suffix('.name').read_text('ascii').strip()
        original=self.config.read_bytes() if self.config_hash is not None else None
        active=make_config(original if original is not None else EMPTY_CONFIG,name)
        binary=source.read_bytes();pointer=str(exchange.resolve()).encode('utf8')
        rec=dict(original=base64.b64encode(original or b'').decode('ascii'),original_present=original is not None,
                 active=sha(active),assembly=name,dll=sha(binary),pointer=sha(pointer))
        self.atom(self.journal,json.dumps(rec,separators=(',',':')).encode())
        try:
            self.atom(self.dll,binary);self.atom(self.pointer,pointer)
            self.atom(self.config,active)
            if self.current_config_hash()!=rec['active']:raise ValueError('BAKIN_ACTIVACION')
        except BaseException:
            self.recover();raise
        return name
    def restore_config(self):
        if self.present(self.journal):
            r,original=self.read_receipt()
            current=self.current_config_hash()
            if current==r['active']:self.restore_original(original)
            elif current!=self.config_hash:raise ValueError('BAKIN_CONFIG_CAMBIADA')
