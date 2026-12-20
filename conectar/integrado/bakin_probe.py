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
        return dict(name=str(a.Name),version=version(a),refs=refs,types=names,machine=p.FILE_HEADER.Machine)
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

def probe(data,launcher,hashfile):
    """Valida identidad y coherencia de todos los componentes, incluso el PAK si existe."""
    try:
        e=inspect(data/'bakinengine.dll');c=inspect(data/'common.dll');p=inspect(data/'bakinplayer.exe');l=inspect(launcher)
        if [x['name'].lower() for x in (e,c,p,l)]!=['bakinengine','common','bakinplayer','bakinplayer_launcher']:
            return None,'BAKIN_IDENTIDAD_DISTINTA'
        version=p['version']
        if version[0]<1 or e['version']!=version or c['version']!=version or l['version']!=version:
            return None,'BAKIN_VERSION_MEZCLADA'
        if p['refs'].get('bakinengine')!=version or p['refs'].get('common')!=version or e['refs'].get('common')!=version:
            return None,'BAKIN_REFERENCIAS_DISTINTAS'
        if any(x['refs'].get('mscorlib',(0,))[0]!=4 for x in (p,e,c,l)) or any(x['machine']!=0x8664 for x in (p,e,l)):
            return None,'BAKIN_CLR_NO_COMPATIBLE'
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
        return dict(version='.'.join(map(str,version)),lang='auto',files=files,mode='contrato'),''
    except (OSError,ValueError,AttributeError,IndexError,TypeError,zipfile.BadZipFile,ImportError):
        return None,'BAKIN_METADATA_NO_VERIFICADA'
    except Exception:return None,'BAKIN_METADATA_INVALIDA'
