"""Generate local-only entry points outside game directories. Never replace a file."""
from pathlib import Path
import os,json,hashlib,re,sys
from core import ordinary,digest,small,require,sha
NAMES={0:'RenPy IA.exe',1:'RPG IA.exe',3:'Godot IA.exe',4:'Unity IA.exe'}

def proof(i,exe):
    exe=ordinary(exe)
    require(exe.suffix.lower()=='.exe' and not exe.name.lower().endswith('ia.exe') and
            exe.name.lower() not in ('iatraductora.exe','servidor.exe','config.exe','unins000.exe'),'ELIGE_EL_JUEGO')
    with exe.open('rb') as f:require(f.read(2)==b'MZ')
    root=exe.parent
    pins={exe:digest(exe)}
    def pin(f,want):
        require(digest(f)==want,'ARCHIVO_CAMBIADO')
        pins[f]=want
    def receipt(path,tag):
        b=small(path,1<<20)
        data=json.loads(b)
        require(data.get('schema',data.get('Schema'))==tag,'RECIBO_NO_COMPATIBLE')
        pins[path]=sha(b)
        return data
    def check_engine(side,owner):
        for n in ('IATraductora.exe','models/opus_en_es/model.bin','models/opus_ja_es/model.bin'):
            pin(side/'engine'/n,owner['engine_sha256'][n])
    if i==0:
        side=root/'IA Traductora RenPy'
        m=receipt(side/'owner-v1.json','ia-servidor-renpy-v1')
        require(m.get('profile')=='modern' and m.get('game_rel')=='game','PERFIL_RENPY_NO_ADMITIDO')
        ordinary(root/'renpy',True)
        pin(root/'game'/'ia_servidor_renpy'/'boot.rpy',m['boot_sha256'])
        pin(side/'client.py',m['client_sha256']);check_engine(side,m)
    elif i==1:
        side=root/'IA Traductora'
        m=receipt(side/'install'/'receipt.json','ia-traductora-install-v1')
        require(m['status']=='INSTALLED','INSTALACION_INCOMPLETA')
        js=[x for x in [root/'js',root/'www/js'] if (x/'plugins.js').is_file()]
        require(len(js)==1 and sum((js[0]/x).is_file() for x in ('rpg_core.js','rmmz_core.js'))==1,'SOLO_MV_MZ')
        pin(js[0]/'plugins.js',m['after_sha256'])
        pin(js[0]/'plugins/IATraductora.js',m['plugin_sha256'])
        for name in ('IATraductora.exe','models/opus_en_es/model.bin','models/opus_ja_es/model.bin'):
            f=side/'.local/Rpg/engine'/name;pins[f]=digest(f)
    elif i==3:
        side=root/'IA Traductora Godot'
        m=receipt(side/'owner-v1.json','ia-servidor-godot-r1');t=m['target']
        require(t['launcher']==exe.name and t['launcher_sha256']==pins[exe],'EXE_NO_COINCIDE')
        require(t['pack']==exe.name and t['pack_sha256']==pins[exe],'SOLO_PCK_INTEGRADO')
        with exe.open('rb') as f:f.seek(-4,2);require(f.read()==b'GDPC')
        pin(root/'override.cfg',m['override_sha256'])
        pin(root/'ia_godot_bridge/bridge.gd',m['bridge_sha256']);check_engine(side,m)
    elif i==4:
        stage=root/'UnityRA'
        m=receipt(stage/'deployment.json','unity-ra-deployment-v1')
        require(m['EXE']==exe.name and m['GameSHA256']==pins[exe] and m['Profile'] in ('ra08-mono-x86','ra08-mono-x64'),'SOLO_UNITY_MONO')
        require(1<=len(m['Files'])<=128)
        for j,item in enumerate(m['Files']):
            name=item['Name']
            require(all(n not in ('','.','..') and re.fullmatch(r'[A-Za-z0-9 _.()-]+',n) for n in name.split('/')))
            dest=root/name
            source=stage/'payload'/('%04d.bin'%j)
            for f in (source,dest):
                ordinary(f.parent,True)
                require(f.is_file() and not f.is_symlink() and f.stat().st_nlink==2)
            require(os.path.samefile(source,dest),'INSTALACION_UNITY_DISTINTA')
            with dest.open('rb') as stream:require(hashlib.file_digest(stream,'sha256').hexdigest()==item['SHA256'])
            pins[dest]=item['SHA256']
    else:raise ValueError('USA_LANZADOR_EXISTENTE')
    return pins

def create(i,exe,local):
    import win32crypt
    pins=proof(i,exe)
    parent=local/'entradas';parent.mkdir(exist_ok=True);ordinary(parent,True)
    sub=parent/sha(os.path.normcase(str(exe)).encode())[:24]
    target=sub/NAMES[i]
    rec=parent/(sub.name+'.cnr')
    require(not sub.exists() and not rec.exists(),'ENTRADA_YA_REGISTRADA')
    raw=small(Path(__file__).with_name('Entry.exe'),1<<20)
    records=['CONECTAR-ENTRY-1']+[str(p)+'\t'+h for p,h in [(target,sha(raw)),*pins.items()]]
    sealed=win32crypt.CryptProtectData(('\n'.join(records)).encode(),'Entrada local',None,None,None,1)
    sub.mkdir()
    with rec.open('xb') as f:f.write(sealed)
    with target.open('xb') as f:f.write(raw)
    return target
