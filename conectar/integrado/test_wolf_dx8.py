"""Original neutral DX8 test fixtures, independent of any game archive."""
from pathlib import Path
import struct
from unittest.mock import patch
from hashlib import sha256
from wolf_dx8 import OpenDX8, verify_open_core


def fixture(items, *, flags=3, cp=65001):
    """Generate clear, stored, flat v8 fixture from neutral byte strings.

    Deliberately use independent literal layouts instead of reader constants.
    """
    all_ones = 0xffffffffffffffff
    payload = bytearray()
    names = bytearray(b'\0\0\0\0')
    records = [struct.pack('<9Q',0,16,0,0,0,0,0,all_ones,all_ones)]
    for name, data in items:
        codec = {65001:'utf8',932:'cp932',1252:'cp1252'}[cp]
        upper, actual = name.upper().encode(codec),name.encode(codec)
        width = (max(len(upper),len(actual))+4)//4*4
        p = len(names)
        names.extend(struct.pack('<HH',width//4,sum(upper)&65535))
        names.extend(upper.ljust(width,b'\0'))
        names.extend(actual.ljust(width,b'\0'))
        records.append(struct.pack('<9Q',p,32,0,0,0,len(payload),len(data),all_ones,all_ones))
        payload.extend(data)
    record_bytes = b''.join(records)
    directory = struct.pack('<QQQQ',0,all_ones,len(items),72)
    index = bytes(names)+record_bytes+directory
    head = struct.pack('<4sI4QIIB15s',b'DX\x08\0',len(index),64,64+len(payload),
                       len(names),len(names)+len(record_bytes),cp,flags,0,bytes(15))
    return head+payload+index


def fails(fn, reason):
    try:
        fn()
    except ValueError as exc:
        assert str(exc) == 'DX8_'+reason, str(exc)
    else:
        raise AssertionError('DX8 accepted '+reason)


def mutate(raw, offset, fmt, value):
    b = bytearray(raw)
    struct.pack_into(fmt,b,offset,value)
    return bytes(b)


def make_preview_fixture(home, common, database, u, st):
    root=Path(home)/'Data'
    root.mkdir(parents=True)
    raw_db, schema=database()
    raw_map=bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0'
    (root/'BasicData.data').write_bytes(fixture([('CommonEvent.dat',common(144)),('DataBase.dat',raw_db),('DataBase.project',schema),('Unused.png',b'NEUTRAL-NOT-READ')]))
    (root/'MapData.data').write_bytes(fixture([('Map001.mps',raw_map)]))


def regression437(tmp, common, database, u, st):
    home=Path(tmp).resolve()/'dx8-neutral-open'
    root=home/'Data'
    root.mkdir(parents=True)
    basic=root/'BasicData.data'
    maps=root/'MapData.data'
    raw_db, schema=database()
    raw_common=common(144)
    raw_map=bytes(10)+b'WOLFM\0'+u(0)+u(100)+bytes([101])+st(b'Neutral')+u(0)+u(1)+u(1)+u(0)+b'\xa0'
    basic_raw=fixture([('CommonEvent.dat',raw_common),('DataBase.dat',raw_db),('DataBase.project',schema),
                       ('Unused.png',b'NEUTRAL-NOT-READ')])
    maps_raw=fixture([('Map001.mps',raw_map)])
    basic.write_bytes(basic_raw);maps.write_bytes(maps_raw)
    expected=[sha256(p.read_bytes()).hexdigest() for p in (basic,maps)]
    # The preview only reads verified resource payloads, not unrelated media.
    seen=[]
    actual_read=OpenDX8.read
    def observe(self,key):
        seen.append(key)
        return actual_read(self,key)
    with patch.object(OpenDX8,'read',observe):
        result=verify_open_core(root)
    assert set(seen)=={'CommonEvent.dat','DataBase.dat','DataBase.project','Map001.mps'}
    assert result.report['verified_resources']==3 and result.report['candidate_slots']==6, result.report
    assert result.report['indexed_files']==5 and not result.report['presentation_verified']
    assert not result.report['source_modified'] and set(result.documents)=={'BasicData/CommonEvent.dat','BasicData/DataBase.dat','MapData/Map001.mps'}
    # Hand off to the existing WOLF text parser. No installation, disk write,
    # model download or game executable is needed to verify the round trip.
    doc=result.documents['BasicData/CommonEvent.dat']
    translated,n,c=doc.build(lambda role,text:'Abre la puerta.' if text=='Please open the door.' else text)
    assert n==1 and c==0 and b'Abre la puerta.' in translated and doc.same_structure(doc.reopen(translated))
    assert [sha256(p.read_bytes()).hexdigest() for p in (basic,maps)]==expected
    assert sorted(p.name for p in root.iterdir())==['BasicData.data','MapData.data']
    from wolf_archive import preview_open_dx8,open_dx8_report
    import json
    aggregate=open_dx8_report(home)
    assert aggregate['schema']=='ia-wolf-dx8-preview-v1' and aggregate['dx8_preview']==result.report
    assert 'Please open the door' not in json.dumps(aggregate) and 'Map001.mps' not in json.dumps(aggregate)
    worker={}
    assert preview_open_dx8(home,worker).report==result.report
    assert worker['dx8_preview_state']=='resources_verified' and not worker['presentation_verified']
    assert sorted(p.name for p in home.iterdir())==['Data']

    sample=root/'test.data'
    def inspect(payload):
        sample.write_bytes(payload)
        with OpenDX8(sample) as archive:
            return archive.entries.copy()

    # Verify that index bytes are not read for non-open profiles: only the
    # fixed public header is actually read in all these cases.
    for flags in (0,1,2,4,7,0x80000003):
        reads=[]
        exact=OpenDX8._exact
        def spy(self,offset,count):
            reads.append((offset,count))
            return exact(self,offset,count)
        with patch.object(OpenDX8,'_exact',spy):
            fails(lambda:inspect(fixture([('Neutral.txt',b'abc')],flags=flags)),'PERFIL_NO_ABIERTO')
        assert reads==[(0,64)],reads

    for name in ('../escape.dat','..','C:escape.dat','a\\b.dat','NUL.txt','bad.','bad ','bad\x1f'):
        fails(lambda:inspect(fixture([(name,b'abc')])),'NOMBRE')
    fails(lambda:inspect(fixture([('Menu.txt',b'a'),('menu.TXT',b'b')])),'DUPLICADO')
    assert '日本語.txt' in inspect(fixture([('日本語.txt',b'neutral')],cp=932))
    assert 'Español.txt' in inspect(fixture([('Español.txt',b'neutral')],cp=65001))
    one=fixture([('Neutral.txt',b'abc')])
    table=struct.unpack_from('<Q',one,16)[0]
    filetable=table+struct.unpack_from('<Q',one,24)[0]
    directory=table+struct.unpack_from('<Q',one,32)[0]
    child=filetable+72
    fails(lambda:inspect(one[:-1]),'RANGOS')
    fails(lambda:inspect(mutate(one,child+48,'<Q',999999)),'RANGOS')
    fails(lambda:inspect(mutate(one,child+56,'<Q',1)),'COMPRESION_NO_COMPATIBLE')
    fails(lambda:inspect(mutate(one,child+64,'<Q',1)),'COMPRESION_NO_COMPATIBLE')
    fails(lambda:inspect(mutate(one,child+8,'<Q',0x400)),'ATRIBUTOS')
    cycle=mutate(mutate(mutate(one,child+8,'<Q',16),child+40,'<Q',0),child+48,'<Q',0)
    fails(lambda:inspect(cycle),'DIRECTORIO')
    fails(lambda:inspect(mutate(one,directory+16,'<Q',99999)),'RANGOS')
    # Build a second, independent layout with one real directory record,
    # nested neutral file, and a root pseudo-record.
    names=b'\0'*4+struct.pack('<HH',2,sum(b'FOLDER'))+b'FOLDER\0\0'+b'Folder\0\0'
    pos=len(names);names+=struct.pack('<HH',3,sum(b'NOTE.TXT'))+b'NOTE.TXT'+bytes(4)+b'Note.txt'+bytes(4)
    q=(1<<64)-1
    records=b''.join(struct.pack('<9Q',*x) for x in (
        (0,16,0,0,0,0,0,q,q),(4,16,0,0,0,32,0,q,q),(pos,32,0,0,0,0,3,q,q)))
    directories=struct.pack('<4Q',0,q,1,72)+struct.pack('<4Q',72,0,1,144)
    index=names+records+directories
    nested=struct.pack('<4sI4QIIB15s',b'DX\x08\0',len(index),64,67,len(names),
                       len(names)+len(records),65001,3,0,bytes(15))+b'abc'+index
    assert set(inspect(nested))=={'Folder/Note.txt'}
    with OpenDX8(sample) as archive:
        assert archive.read('Folder/Note.txt')==b'abc'
    two=fixture([('First.txt',b'ab'),('Second.txt',b'cd')])
    ft=struct.unpack_from('<Q',two,16)[0]+struct.unpack_from('<Q',two,24)[0]
    fails(lambda:inspect(mutate(two,ft+144+40,'<Q',0)),'SOLAPAMIENTO')
    sample.write_bytes(one)
    with OpenDX8(sample) as archive:
        assert archive.read('Neutral.txt')==b'abc'
        # Change only our own fixture; detect mutation before more reads.
        with sample.open('ab') as handle:
            handle.write(b'x')
        fails(lambda:archive.read('Neutral.txt'),'CAMBIO_ORIGEN')
    # Integrity/format mismatch in the selected pack must abort completely.
    maps.write_bytes(fixture([('Map001.mps',raw_common)]))
    fails(lambda:verify_open_core(root),'RECURSO_NO_COMPATIBLE')
    maps.write_bytes(fixture([('Other.txt',b'neutral')]))
    fails(lambda:verify_open_core(root),'SIN_MAPAS')
    maps.write_bytes(fixture([('Map001.mps',raw_map)],flags=0))
    with patch.object(OpenDX8,'read',side_effect=AssertionError('payload touched')):
        fails(lambda:verify_open_core(root),'PERFIL_NO_ABIERTO')
        assert preview_open_dx8(home,worker) is None and worker['dx8_preview_reason']=='DX8_PERFIL_NO_ABIERTO'
        assert 'dx8_preview' not in worker
        assert not worker['presentation_verified']
    maps.write_bytes(maps_raw)
    basic.write_bytes(fixture([('CommonEvent.dat',raw_common),('DataBase.dat',raw_db)]))
    fails(lambda:verify_open_core(root),'ESQUEMA')
    basic.write_bytes(basic_raw)
    assert [sha256(p.read_bytes()).hexdigest() for p in (basic,maps)]==expected
    print('WOLF437_OPEN_DX8_NEUTRAL_READ_ROUNDTRIP_AND_REJECTIONS_OK',flush=True)


if __name__=='__main__':
    # Only for the Windows regression that invokes the actual embedded EXE.
    import sys
    from test_wolf417 import common,database,u,st
    if len(sys.argv)!=3 or sys.argv[1]!='--fixture':
        raise SystemExit(2)
    make_preview_fixture(Path(sys.argv[2]),common,database,u,st)
