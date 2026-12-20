"""Prepara el gestor CLR únicamente en una copia del juego."""
import json,re
from pathlib import Path
LAUNCHER="3ecd1742f907a803800c3213c8473a25b6996391d9045b6355e701bd550fc2ab"
CONFIG="6c4df659b675664a57d17f0dd0a3d064be1a6ba538daa9efb5c22e2abc8bd727"
DLL="IA.Bakin.Managed.dll"
def make_config(raw,asm):
    if not re.fullmatch(r"IA\.Bakin\.Managed, Version=1\.0\.0\.0, Culture=neutral, PublicKeyToken=[0-9a-f]{16}",asm):raise ValueError("BAKIN_ASM")
    if raw.count(b'</runtime>')!=1 or b'appDomainManager' in raw or b'<!DOCTYPE' in raw.upper():raise ValueError("BAKIN_CONFIG")
    line=('    <appDomainManagerAssembly value="'+asm+'" />\r\n    <appDomainManagerType value="IA.Bakin.Inicio" />\r\n  ').encode('ascii')
    return raw.replace(b'</runtime>',line+b'</runtime>')
def setup(home,copy,hashfile,atom,safe):
    original=home/'data/bakinplayer.exe.config'
    if hashfile(original)!=CONFIG:raise ValueError("BAKIN_CONFIG_ORIGINAL")
    directory=copy/'data'
    target=directory/original.name
    src=Path(__file__).with_name(DLL)
    name=src.with_suffix('.name').read_text('ascii').strip()
    # Verificar el nombre firmado. El gestor se carga por entorno privado del proceso.
    make_config(original.read_bytes(),name)
    if not safe(directory) or not safe(target) or hashfile(target)!=CONFIG:raise ValueError('BAKIN_CONFIG_COPIA')
    targets=[copy/DLL,directory/DLL]
    receipt=directory/'.ia-bakin-managed.json'
    if receipt.exists():
        if not safe(receipt):raise ValueError('BAKIN_RECIBO')
        previous=json.loads(receipt.read_text('utf8'))
        if previous.get('config')!=hashfile(target) or any(previous.get('dll')!=hashfile(x) for x in targets):
            raise ValueError('BAKIN_COPIA_MODIFICADA')
    elif any(x.exists() for x in targets):raise ValueError('BAKIN_DLL_EXISTENTE')
    for x in targets:atom(x,src.read_bytes())
    atom(receipt,json.dumps(dict(config=hashfile(target),dll=hashfile(targets[1])),separators=(',',':')).encode())
    return name
