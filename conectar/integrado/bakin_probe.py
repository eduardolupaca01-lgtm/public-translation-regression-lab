"""Preflight local PE/CLR: lectura de metadata, nunca carga ni ejecuta ensamblados."""
import hashlib,stat,zipfile,struct
from pathlib import Path

def ordinary(path,limit):
    s=path.lstat()
    return stat.S_ISREG(s.st_mode) and not getattr(s,'st_file_attributes',0)&0x400 and 0<s.st_size<=limit

def inspect(path=None,*,image=None,types=None):
    # types=False: identidad/referencias solamente. Para el contrato se
    # leen únicamente los tipos que usa el puente (no toda la metadata
    # de un lanzador ofuscado ni los tipos no relacionados del motor).
    import dnfile
    if image is not None:
        if not 0<len(image)<=64<<20:raise ValueError('ARCHIVO')
        p=dnfile.dnPE(data=image,clr_lazy_load=True)
    else:
        if not ordinary(path,64<<20):raise ValueError('ARCHIVO')
        p=dnfile.dnPE(str(path),clr_lazy_load=True)
    try:
        if not p.net or not p.net.mdtables or not p.net.mdtables.Assembly:raise ValueError('CLR')
        t=p.net.mdtables;a=t.Assembly.rows[0]
        if len(t.Assembly.rows)!=1:raise ValueError('ENSAMBLADO')
        version=lambda r:(r.MajorVersion,r.MinorVersion,r.BuildNumber,r.RevisionNumber)
        names={}
        if types is not False:
            parent={id(n.NestedClass.row):n.EnclosingClass.row for n in getattr(t,'NestedClass',None).rows} if getattr(t,'NestedClass',None) else {}
            def fullname(row):
                par=parent.get(id(row))
                return fullname(par)+'+'+str(row.TypeName) if par is not None else (str(row.TypeNamespace)+'.'+str(row.TypeName)).lstrip('.')
            for row in t.TypeDef.rows:
                name=fullname(row)
                if types is not None and name not in types:continue
                fields={str(f.row.Name):(f.row.Signature.value.hex(),bool(f.row.Flags.fdPublic),bool(f.row.Flags.fdStatic)) for f in row.FieldList}
                methods=[(str(m.row.Name),m.row.Signature.value.hex(),sum(x.row.Sequence>0 for x in m.row.ParamList),bool(m.row.Flags.mdPublic),bool(m.row.Flags.mdStatic)) for m in row.MethodList]
                names[name]=(fields,methods)
        refs={str(r.Name):version(r) for r in t.AssemblyRef.rows} if t.AssemblyRef else {}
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
    if any(x['refs'].get('mscorlib',(0,))[0]!=4 for x in (player,engine,common)):
        return None,'BAKIN_CLR_NO_COMPATIBLE'
    launch=launcher.get('launcher_arch') or managed_arch(launcher,True)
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

# El contrato relevante reside en los DLL del reproductor, no en el
# lanzador. Este último puede ser un PE nativo, un wrapper CLR o una
# edición independiente: su EXE se ejecuta normalmente, sin cargar el
# puente en él. La huella del reproductor real se verifica otra vez
# desde el gestor CLR antes de acceder a su catálogo.
ENGINE_CONTRACT={'Yukar.Engine.GameMain','Yukar.Engine.TaskManager'}
COMMON_CONTRACT={'Yukar.Common.Catalog','Yukar.Common.Rom.Script',
    'Yukar.Common.Rom.Script+Command','Yukar.Common.Rom.Script+StringAttr','Yukar.Common.Rom.Script+IntAttr'}

def launcher_info(path):
    if not ordinary(path,512<<20):raise ValueError('ARCHIVO')
    with path.open('rb') as f:
        dos=f.read(64)
        if len(dos)!=64 or dos[:2]!=b'MZ':raise ValueError('PE')
        off=struct.unpack_from('<I',dos,60)[0]
        if off<64 or off>path.stat().st_size-26:raise ValueError('PE')
        f.seek(off);head=f.read(26)
        if len(head)!=26 or head[:4]!=b'PE\x00\x00':raise ValueError('PE')
        machine,characteristics,magic=struct.unpack_from('<H',head,4)[0],struct.unpack_from('<H',head,22)[0],struct.unpack_from('<H',head,24)[0]
        if not characteristics&0x2 or characteristics&0x2000:raise ValueError('PE_EXE')
        arch={(0x14c,0x10b):'x86',(0x8664,0x20b):'x64'}.get((machine,magic))
        if not arch:raise ValueError('PE_ARCH')
    info=dict(launcher_arch=arch,launcher_kind='pe')
    if path.stat().st_size<=64<<20:
        try:
            meta=inspect(path,types=False)
            info.update(launcher_arch=managed_arch(meta,True) or arch,
                         launcher_kind='bakin_clr' if meta['name'].lower()=='bakinplayer_launcher' else 'wrapper_clr',
                         launcher_version='.'.join(map(str,meta['version'])))
        except (OSError,ValueError,AttributeError,IndexError,TypeError,ImportError):
            # No es un ensamblado CLR legible; no es causa para rechazar
            # un reproductor separado cuyo contrato sí está acreditado.
            info['launcher_kind']='pe_sin_clr_verificado'
        except Exception:info['launcher_kind']='pe_sin_clr_verificado'
    return info

def probe(data,launcher,hashfile,diagnostic=None):
    """Inspección estricta del reproductor. El PAK se lee sin extraerlo."""
    d=diagnostic if diagnostic is not None else {}
    section='data';files={};player=data/'bakinplayer.exe';pak=data/'bakinplayer.pak'
    def fail(reason,exc=None):
        d['phase']=section;d['reason']=reason
        if exc is not None:d['exception']=type(exc).__name__
        return None,reason
    try:
        d['player_file']=player.exists();d['pak_file']=pak.exists()
        if player.is_symlink() or pak.is_symlink():return fail('BAKIN_RUTA_COMPONENTE')
        section='bakinengine.dll'
        if not (data/section).is_file():return fail('BAKIN_COMPONENTE_AUSENTE_bakinengine.dll')
        e=inspect(data/section,types=ENGINE_CONTRACT);files[section]=hashfile(data/section)
        d['engine_version']='.'.join(map(str,e['version']))
        section='common.dll'
        if not (data/section).is_file():return fail('BAKIN_COMPONENTE_AUSENTE_common.dll')
        c=inspect(data/section,types=COMMON_CONTRACT);files[section]=hashfile(data/section)
        d['common_version']='.'.join(map(str,c['version']))
        section='bakinplayer.pak';packed=None
        if pak.exists():
            if not ordinary(pak,64<<20):return fail('BAKIN_PAK_INVALIDO')
            files[pak.name]=hashfile(pak)
            try:
                with zipfile.ZipFile(pak) as z:
                    # Un único miembro con el nombre del ejecutable, sin
                    # extraer archivos ni confiar en nombres de directorios.
                    rows=[x for x in z.infolist() if x.filename.casefold()=='bakinplayer.exe']
                    if len(rows)!=1 or not 0<rows[0].file_size<=64<<20:return fail('BAKIN_PAK_NO_COMPATIBLE')
                    with z.open(rows[0]) as stream:packed=stream.read((64<<20)+1)
                    if len(packed)!=rows[0].file_size:return fail('BAKIN_PAK_INVALIDO')
                d['pak_kind']='zip_player'
            except (zipfile.BadZipFile,RuntimeError,NotImplementedError) as ex:
                # PAK opaco: solo queda permitido si existe un reproductor
                # acreditable. Su huella se valida dentro de CLR al arrancar.
                if not player.is_file():return fail('BAKIN_PAK_REPRODUCTOR_NO_LEGIBLE',ex)
                packed=None;d['pak_kind']='opaco'
        section='bakinplayer.exe'
        if player.is_file():
            if not ordinary(player,64<<20):return fail('BAKIN_REPRODUCTOR_ARCHIVO')
            player_sha=hashfile(player);files[player.name]=player_sha
            if packed is not None and hashlib.sha256(packed).hexdigest()!=player_sha:return fail('BAKIN_PAK_REPRODUCTOR_DISTINTO')
            p=inspect(player,types=False);source='archivo'
        elif packed is not None:
            p=inspect(image=packed,types=False);player_sha=hashlib.sha256(packed).hexdigest();source='pak'
        else:return fail('BAKIN_COMPONENTE_AUSENTE_bakinplayer.exe')
        d['player_version']='.'.join(map(str,p['version']));d['player_source']=source
        section='identidad'
        if [x['name'].lower() for x in (e,c,p)]!=['bakinengine','common','bakinplayer']:
            return fail('BAKIN_IDENTIDAD_DISTINTA')
        version=p['version']
        if e['version']!=version or c['version']!=version:return fail('BAKIN_VERSION_MEZCLADA')
        if p['refs'].get('bakinengine')!=version or p['refs'].get('common')!=version or e['refs'].get('common')!=version:
            return fail('BAKIN_REFERENCIAS_DISTINTAS')
        section='lanzador';l=launcher_info(launcher);d.update(l)
        section='arquitectura';arch,reason=runtime_architecture(p,e,c,l)
        if not arch:return fail(reason)
        section='contrato'
        if not contract(e,c):return fail('BAKIN_CONTRATO_NO_COMPATIBLE')
        d['phase']='verificado';d['reason']=''
        return dict(version='.'.join(map(str,version)),lang='auto',files=files,mode='contrato',
                    player_sha=player_sha,player_source=source,**arch,launcher_kind=l['launcher_kind'],
                    launcher_version=l.get('launcher_version',''),pak_kind=d.get('pak_kind','ausente')),''
    except (OSError,ValueError,AttributeError,IndexError,TypeError,zipfile.BadZipFile,ImportError) as ex:
        return fail('BAKIN_METADATA_NO_VERIFICADA',ex)
    except Exception as ex:return fail('BAKIN_METADATA_INVALIDA',ex)
