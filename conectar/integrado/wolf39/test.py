"""Neutral WOLF 39 tests. No commercial game resources or dialogue."""
import sys,hashlib,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from test_wolf417 import u,st,common
import wolf_text as wt
import wolf_catalog as wc
from wolf_launch import repair_dbkey39_bytes,repair_dbkey39_copy
from wolf_runtime import scene_names
def digest(b):return hashlib.sha256(b).hexdigest()
# Verified nested reader activates only for exact parsed source.
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp);basic=home/'Data'/'BasicData';basic.mkdir(parents=True)
    raw=common(147);(basic/'CommonEvent.dat').write_bytes(raw)
    assert not wc.verified_evtext_contract(home,'BasicData')
    with patch.object(wc,'NESTED_EVTEXT_CORE',digest(raw)):
        verified=wc.verified_evtext_contract(home,'BasicData')
        assert verified==wc.NESTED_EVTEXT_PROFILE
        for f in ('Evtext/x_01.txt','Evtext/b/x_02.txt','Evtext/d/x_03.txt'):
            assert wc.catalog_kind(Path(f),verified_reader=verified)=='verified_evtext'
        for f in ('Evtext/other/x.txt','Evtext/b/x.bin','Other/x.txt','Evtext/b/../x.txt'):
            assert wc.catalog_kind(Path(f),verified_reader=verified) is None
        assert wc.catalog_kind(Path('Evtext/b/x_02.txt'),verified_reader=True) is None
# Preserve in-band controls, speaker declarations, inline name, line endings.
raw=('/fin\r\n@12\r\n// branch\r\n/evcg,2\r\nNora：\r\nPlease close the window.\r\n\r\nMira：Read the note.\\i[4]\r\n/fin\r\n').encode('cp932')
cat=wc.ExternalCatalog(raw,'verified_evtext',profile=wc.NESTED_EVTEXT_PROFILE)
assert [x[3] for x in cat.slots]==['Please close the window.','Read the note.\\i[4]']
target,n,_=cat.build(lambda r,s:{'Please close the window.':'Cierra la ventana.','Read the note.\\i[4]':'Lee la nota.\\i[4]'}[s])
assert n==2 and cat.same_structure(cat.reopen(target))
assert 'Mira：Lee la nota.\\i[4]'.encode('cp932') in target
assert cat.build(lambda r,s:'/fin')[0]==raw
assert cat.build(lambda r,s:'Nora：') [0]==raw
for s in ('Data/Evtext/b/one.txt','Data/Evtext/d/one.txt','Data/Evtext/one.txt'):
    for enc in ('ascii','utf-16-le'):
        assert scene_names(s.encode(enc),{'one.txt'})=={'one.txt'}
# Native test database with primary identity and independent description.
project=u(1)+st(b'States')+u(2)+st(b'Name')+st(b'Description')+u(1)+st(b'Neutral Key')+st(b'')+u(0)*5
db=b'\0W\0\0OLUFM\0\xc2'+u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(1)+st(b'Neutral Key')+st(b'Open the window.')+b'\xc2'
old=wt.Resource(db,project)
assert len(old.slots)==2
changed,_,_=old.build(lambda r,s:'Clave' if s=='Neutral Key' else 'Abre la ventana.')
assert old.same_structure(old.reopen(changed))
with patch.object(wt,'DBKEY39_PROOF',(digest(db),digest(project))),patch.object(wt,'DBKEY39_COLUMNS',frozenset((0,))):
    doc=wt.Resource(db,project)
    assert doc.counts['protected_db_keys']==1 and len(doc.slots)==1
    assert not doc.same_structure(doc.reopen(changed))
    repaired,restored,preserved=repair_dbkey39_bytes(doc,changed)
    assert (restored,preserved)==(1,1) and doc.same_structure(doc.reopen(repaired))
    assert doc.reopen(repaired).slots[0][3]=='Abre la ventana.'
    assert b'Neutral Key' in repaired and b'Clave' not in repaired
    assert repair_dbkey39_bytes(doc,b'broken')==(db,-1,0)
    assert repair_dbkey39_bytes(doc,repaired)==(repaired,0,1)
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/'source';copy=Path(tmp)/'copy'
        for p in (source,copy):
            folder=p/'Data'/'BasicData';folder.mkdir(parents=True)
            (folder/'DataBase.dat').write_bytes(db if p==source else changed)
            (folder/'DataBase.project').write_bytes(project)
        stats={};repair_dbkey39_copy(source,copy,'BasicData',stats)
        assert stats['dbkey39_restored']==1 and stats['dbkey39_preserved']==1
        assert (source/'Data'/'BasicData'/'DataBase.dat').read_bytes()==db
        assert (copy/'Data'/'BasicData'/'DataBase.dat').read_bytes()==repaired
print('WOLF39_NEUTRAL_PASS')
