"""Preflight local PE/CLR: lectura de metadata, nunca carga ni ejecuta ensamblados."""
import hashlib,stat,zipfile
from pathlib import Path

def ordinary(path,limit):
    s=path.lstat()
    return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400 and 0<s.st_size<=limit

def inspect(path):
    import dnfile
    if not ordinary(path,64<<20):raise ValueError('ARCHIVO')
    p=dnfile.dnPE(str(path),clr_lazy_load=True)
    try:
        if not p.net or not p.net.mdtables or not p.net.mdtables.Assembly:raise ValueError('CLR')
        t=p.net.mdtables;a=t.Assembly.rows[0]
        if len(t.Assembly.rows)!=1:raise ValueError('ENSAMBLADO')
        version=lambda r:(r.MajorVersion,r.MinorVersion,r.BuildNumber,r.RevisionNumber)
        names={}
        parent={id(n.NestedClass.row):n.EnclosingClass.row for n in getattr(t,'NestedClass',None).rows} if getattr(t,'NestedClass',None) else {}
        def fullname(row):
            par=parent.get(id(row))
            return fullname(par)+'+'+str(row.TypeName) if par is not None else (str(row.TypeNamespace)+'.'+str(row.TypeName)).lstrip('.')
        for row in t.TypeDef.rows:
            fields={str(f.row.Name):(f.row.Signature.value.hex(),bool(f.row.Flags.fdPublic),bool(f.row.Flags.fdStatic)) for f in row.FieldList}
            methods=[(str(m.row.Name),m.row.Signature.value.hex(),sum(x.row.Sequence>0 for x in m.row.ParamList),bool(m.row.Flags.mdPublic),bool(m.row.Flags.mdStatic)) for m in row.MethodList]
            names[fullname(row)]=(fields,methods)
        refs={str(r.Name):version(r) for r in t.AssemblyRef.rows}
        return dict(name=str(a.Name),version=version(a),refs=refs,types=names,
                    machine=p.FILE_HEADER.Machine,pe_magic=p.OPTIONAL_HEADER.Magic,
                    clr_flags=p.net.struct.Flags)
    finally:p.close()

def contract(engine,common):
    """Acredita el núcleo que el adaptador utiliza; las rutas extra se negocian en vivo."""
    e,c=engine['types'],common['types']
    def field(db,ty,n,sig,public=True):
        x=db.get(ty,({},[]))[0].get(n)
        return bool(x and x[0].startswith(sig) and (not public or x[1]) and not x[2])
    def method(db,ty,n,count,prefix='20',public=True,static=False):
        return any(name==n and argc==count and sig.startswith(prefix) and (not public or pub) and stat==static for name,sig,argc,pub,stat in db.get(ty,({},[]))[1])
    E='Yukar.Engine.';C='Yukar.Common.';S=C+'Rom.Script'
    req=[
      field(e,E+'GameMain','catalog','0612'),field(e,E+'GameMain','taskManager','0612'),
      method(e,E+'GameMain','get_instance',0,'0000',static=True),
      method(e,E+'GameMain','pushTask',2,'2002010e15'),
      field(e,E+'TaskManager','taskListLock','061c'),method(e,E+'TaskManager','HasTask',1,'20010215'),
      field(c,S,'commands','0615'),field(c,S+'+Command','attrList','0615'),
      field(c,S+'+Command','type','0611'),field(c,S+'+StringAttr','value','060e'),field(c,S+'+IntAttr','value','0608'),
      method(c,C+'Catalog','getFilteredItemList',0,'300100'),
    ]
    if not all(req):return False
    return True

def managed_arch(info,executable=False):
    """Arquitectura del ensamblado IL, no la del proceso que lo inició.

    Un PE32 con ILONLY puede ser AnyCPU. 32BITPREFERRED en un EXE significa
    que puede arrancar un proceso x86, incluso si Windows es x64. Un lanzador
    x86 puede iniciar un reproductor x64; sus arquitecturas no se comparan.
    """
    machine,magic,flags=info['machine'],info['pe_magic'],info['clr_flags']
    if not flags&0x1 or flags&0x10:return None # ILONLY; no entrada nativa
    if machine==0x8664 and magic==0x20b and not flags&0x20002:return 'x64'
    if machine!=0x14c or magic!=0x10b:return None
    if flags&0x20000:return 'x86' if executable else None
    if flags&0x2:return 'x86'
    return 'anycpu'

def runtime_architecture(player,engine,common,launcher):
    """Devuelve (arquitecturas, motivo) sin ejecutar el juego."""
    if any(x['refs'].get('mscorlib',(0,))[0]!=4 for x in (player,engine,common,launcher)):
        return None,'BAKIN_CLR_NO_COMPATIBLE'
    launch=managed_arch(launcher,True)
    if not launch:return None,'BAKIN_LANZADOR_ARQUITECTURA'
    play=managed_arch(player,True)
    if not play:return None,'BAKIN_REPRODUCTOR_ARQUITECTURA'
    # La distribución de IA es Windows x64. Un EXE AnyCPU no prefer32
    # se ejecuta en x64; las bibliotecas deben ser AnyCPU o coincidir.
    process='x64' if play=='anycpu' else play
    eng=managed_arch(engine);com=managed_arch(common)
    if eng not in (process,'anycpu') or com not in (process,'anycpu'):
        return None,'BAKIN_BIBLIOTECA_ARQUITECTURA'
    return dict(launcher_arch=launch,player_arch=process,engine_arch=eng,common_arch=com),''

def probe(data,launcher,hashfile):
    """Valida identidad y coherencia de todos los componentes, incluso el PAK si existe."""
    try:
        e=inspect(data/'bakinengine.dll');c=inspect(data/'common.dll');p=inspect(data/'bakinplayer.exe');l=inspect(launcher)
        if [x['name'].lower() for x in (e,c,p,l)]!=['bakinengine','common','bakinplayer','bakinplayer_launcher']:
            return None,'BAKIN_IDENTIDAD_DISTINTA'
        version=p['version']
        if e['version']!=version or c['version']!=version or l['version']!=version:
            return None,'BAKIN_VERSION_MEZCLADA'
        if p['refs'].get('bakinengine')!=version or p['refs'].get('common')!=version or e['refs'].get('common')!=version:
            return None,'BAKIN_REFERENCIAS_DISTINTAS'
        arch,reason=runtime_architecture(p,e,c,l)
        if not arch:return None,reason
        if not contract(e,c):return None,'BAKIN_CONTRATO_NO_COMPATIBLE'
        files={n:hashfile(data/n) for n in ('bakinplayer.exe','bakinengine.dll','common.dll')}
        pak=data/'bakinplayer.pak'
        if pak.exists():
            if not ordinary(pak,64<<20):return None,'BAKIN_PAK_INVALIDO'
            with zipfile.ZipFile(pak) as z:
                rows=z.infolist()
                if len(rows)!=1 or rows[0].filename!='bakinplayer.exe' or not 0<rows[0].file_size<=64<<20:
                    return None,'BAKIN_PAK_NO_COMPATIBLE'
                with z.open(rows[0]) as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=files['bakinplayer.exe']:return None,'BAKIN_PAK_REPRODUCTOR_DISTINTO'
            files[pak.name]=hashfile(pak)
        return dict(version='.'.join(map(str,version)),lang='auto',files=files,mode='contrato',**arch),''
    except (OSError,ValueError,AttributeError,IndexError,TypeError,zipfile.BadZipFile,ImportError):
        return None,'BAKIN_METADATA_NO_VERIFICADA'
    except Exception:return None,'BAKIN_METADATA_INVALIDA'
