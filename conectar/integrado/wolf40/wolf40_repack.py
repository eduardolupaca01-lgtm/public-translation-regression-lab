"""Recompile selected Python modules against an identical Python 3.11 PyInstaller
onefile base. All other compressed entries, DLLs, bootloader and resources are
preserved. The separately embedded original reader remains in use by Bakin/JS.
"""
import importlib.util,marshal,struct,zlib
from pathlib import Path
from collections import OrderedDict
COOKIE=struct.Struct('!8sIIII64s')
ENTRY=struct.Struct('!IIIIBB')
MAGIC=b'MEI\014\013\012\013\016'
MODULES=('adaptadores','wolf_text','wolf_launch','wolf_export_runtime','wolf_fast_start')
SOURCE_MODULES={'adaptadores','memoria','regiones','calidad_ja','pantalla','bakin_dic','bakin_espacio','bakin_inicio','bakin_probe','bakin_texto','java_probe','java_text'}
def project_modules(root):
    return SOURCE_MODULES|{p.stem for p in root.glob('wolf_*.py')}
def compile_source(root,name):
    return marshal.dumps(compile((root/(name+'.py')).read_bytes(),name+'.py','exec',dont_inherit=True,optimize=0))
def patch_pyz(raw,root):
    assert raw[:4]==b'PYZ\0' and raw[4:8]==importlib.util.MAGIC_NUMBER,'PYZ_PYTHON_VERSION'
    off=struct.unpack_from('!I',raw,8)[0]
    original=marshal.loads(raw[off:]);is_dict=isinstance(original,dict)
    items=list(original.items()) if is_dict else list(original)
    header_len=min(pos for _,(_,pos,length) in items if length and pos>=12)
    out=bytearray(raw[:header_len]);new=[];seen=set();wanted=project_modules(root)
    for name,(typecode,pos,length) in items:
        if name in wanted:
            assert typecode==0 and name not in seen
            data=zlib.compress(compile_source(root,name),9);seen.add(name)
        else:data=raw[pos:pos+length]
        new.append((name,(typecode,len(out),len(data))));out.extend(data)
    for name in sorted(wanted-seen):
        data=zlib.compress(compile_source(root,name),9);new.append((name,(0,len(out),len(data))));out.extend(data)
    assert {n for n,_ in new}>=set(MODULES)
    struct.pack_into('!I',out,8,len(out))
    out.extend(marshal.dumps(dict(new) if is_dict else new))
    return bytes(out)
def patch(raw,root):
    end=raw.rfind(MAGIC);assert end>=0
    magic,pkg,tocpos,toclen,pyver,dll=COOKIE.unpack_from(raw,end)
    assert magic==MAGIC and pyver==311 and end+COOKIE.size==len(raw),'CARCHIVE_PYTHON_VERSION'
    start=end+COOKIE.size-pkg;assert raw[:2]==b'MZ' and start>0
    data=bytearray();toc=bytearray();i=start+tocpos;limit=i+toclen;patched=set()
    while i<limit:
        size,pos,compressed,uncompressed,flag,typ=ENTRY.unpack_from(raw,i)
        assert size>=ENTRY.size and i+size<=limit and flag in (0,1)
        nameblock=raw[i+ENTRY.size:i+size];name=nameblock.split(b'\0',1)[0].decode('utf8')
        blob=raw[start+pos:start+pos+compressed];assert len(blob)==compressed
        if typ==ord('z'):
            assert 'pyz' not in patched
            decoded=zlib.decompress(blob) if flag else blob;assert len(decoded)==uncompressed
            decoded=patch_pyz(decoded,root);uncompressed=len(decoded);blob=zlib.compress(decoded,9) if flag else decoded;patched.add('pyz')
        elif typ==ord('s') and name in ('lectura','lectura.py'):
            assert 'lectura' not in patched
            previous=zlib.decompress(blob) if flag else blob
            assert len(previous)==uncompressed
            decoded=compile_source(root,'lectura');uncompressed=len(decoded);blob=zlib.compress(decoded,9) if flag else decoded;patched.add('lectura')
        toc.extend(ENTRY.pack(size,len(data),len(blob),uncompressed,flag,typ));toc.extend(nameblock);data.extend(blob);i+=size
    assert i==limit and patched=={'pyz','lectura'},patched
    cookie=COOKIE.pack(MAGIC,len(data)+len(toc)+COOKIE.size,len(data),len(toc),pyver,dll)
    return raw[:start]+data+toc+cookie

def route(ui):
    p=ui/'conectar_windows.go'
    s=p.read_text('utf8')
    assert s.count('var lecturaIA []byte')==1
    s=s.replace('var lecturaIA []byte','var lecturaIA []byte\n//go:embed wolf36.bin\nvar wolf36LecturaIA []byte\nfunc cnLectura(i int) []byte {if i==17 {return wolf36LecturaIA};return lecturaIA}')
    assert s.count('hash(lecturaIA)')==4
    s=s.replace('hash(lecturaIA)','hash(cnLectura(i))')
    assert s.count('cnEscribe(worker,lecturaIA)')==1
    s=s.replace('cnEscribe(worker,lecturaIA)','cnEscribe(worker,cnLectura(17))')
    assert s.count('ensure(worker,lecturaIA)')==1
    s=s.replace('ensure(worker,lecturaIA)','ensure(worker,cnLectura(i))')
    assert s.count('filepath.Join(work,"IATraductora.exe"),lecturaIA')==1
    s=s.replace('filepath.Join(work,"IATraductora.exe"),lecturaIA','filepath.Join(work,"IATraductora.exe"),cnLectura(i)')
    p.write_text(s,'utf8')
